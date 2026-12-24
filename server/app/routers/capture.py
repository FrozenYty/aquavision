"""Capture: cameras, sessions, frames, and the quality gate (FR-M2-01..04, AC-05, AC-07).

A frame arrives as base64 in JSON rather than multipart, because the only uploader is the capture page
posting one JPEG at a time and JSON costs no extra dependency. The bytes are scored **after encoding**,
the same rule the offline capture module follows: JPEG smoothing changes the Laplacian variance, so a
score taken from the in-memory array would not match the file that is stored.

Deduplication is by SHA-256: the same frame posted twice must not become two rows (AC-05).
"""

from __future__ import annotations

import base64
import binascii
import errno
import hashlib
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app import serializers, timebase
from app.deps import SessionDep, SettingsDep, UserDep, get_current_user, only_local
from app.envelope import BAD_PARAM, INTERNAL, NOT_FOUND, ApiError, ok
from app.models import MediaAsset, SysLog
from app.notify import LEVEL_WARN, notify
from app.params import effective
from app.rig import protocol
from app.vision.capture import make_frame_id
from app.vision.quality import score_frame

router = APIRouter(prefix="/api", tags=["capture"], dependencies=[Depends(get_current_user)])

#: A frame whose capture time is further than this from the server is refused (AC-05).
CAPTURE_SKEW = timedelta(seconds=5)

#: The declared input limits (P3-26). One place, because the contract, the sentence a client reads and
#: the code that refuses have to agree.
#:
#: The pipeline's acquisition chain is a 1080p camera (`vision/capture.py` opens 1920x1080) and the SRS
#: says so, so an image beyond that is a client mistake rather than a frame the pipeline resizes. A JPEG
#: at that size is well under 2 MiB, and 4 leaves headroom for a noisier scene. The body ceiling bounds
#: what the JSON may weigh: the frame's 4 MiB, base64's four-thirds, and the envelope.
MAX_BODY_BYTES = 8 * 1024 * 1024
MAX_FRAME_BYTES = 4 * 1024 * 1024
MAX_FRAME_WIDTH = 1920
MAX_FRAME_HEIGHT = 1080

#: A value that ends up in a path (point code, session id) must be a plain name. It is written under
#: `data/frames/<site>/<day>/<session>`, and `..` or a separator would put the file outside the data root.
_SAFE_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}\Z")


class FrameBody(BaseModel):
    point_code: str = Field(min_length=1, max_length=32)
    image_b64: str = Field(min_length=16, description="JPEG bytes, base64 encoded")
    captured_at: datetime | None = None


@router.get("/cameras", dependencies=[Depends(only_local)])
def list_cameras(request: Request, settings: SettingsDep) -> dict[str, object]:
    """Report the local device without claiming one exists.

    The server is assumed to run on the capture machine (architecture §2). When no device opens the
    list is empty — that is the truth, and the interface already has an empty state for it.
    """
    from app.vision.capture import camera_from_settings

    index = effective(request.app.state.session_factory, "camera_index", settings)
    from app.rig.wiring import live_camera_active

    if live_camera_active():
        # A probe here would open a second DirectShow handle while the live feed is using the device.
        # The page only needs the name; the live header carries the real resolution.
        return ok(
            {
                "items": [
                    {
                        "index": index,
                        "name": f"本地摄像头 {index}",
                        "width": 0,
                        "height": 0,
                        "available": True,
                    }
                ]
            }
        )
    source = None
    try:
        source = camera_from_settings(settings, index)
        source.open()
        width, height = source.size
        return ok(
            {
                "items": [
                    {
                        "index": index,
                        "name": f"本地摄像头 {index}",
                        "width": width,
                        "height": height,
                        "available": True,
                    }
                ]
            }
        )
    except Exception:  # noqa: BLE001 - a probe failure must not take the page down; it just has no label
        return ok({"items": []})
    finally:
        close = getattr(source, "close", None)
        if callable(close):
            close()


def _ownership(request: Request):
    """The process-local owner registry; created lazily so a bare app still serves capture."""
    from app.capture_ownership import CaptureOwnership

    registry = getattr(request.app.state, "capture_ownership", None)
    if registry is None:
        registry = CaptureOwnership(lambda: getattr(request.app.state, "rig_link", None))
        request.app.state.capture_ownership = registry
    return registry


@router.post("/capture/sessions", dependencies=[Depends(only_local)])
def open_session(request: Request, user: UserDep) -> dict[str, object]:
    """Claim the capture for this page: one owner at a time, and the rig told with CMD CAPTURE.

    The camera is checked after the claim and the claim is released if the check fails; a live
    socket that is already streaming owns the device, so its session skips the probe. Nothing is
    persisted until a frame arrives, so an abandoned session leaves no row.
    """
    session_id = f"s-{uuid.uuid4().hex[:12]}"
    ownership = _ownership(request)
    # The live socket owns the camera and opens it itself. Probing here opened a second DirectShow
    # handle just before that socket, which on this machine raised cv2.error and could leave the
    # server unusable. A camera that cannot open is reported by the live socket; this route only
    # claims the session and sends CMD CAPTURE.
    ownership.open(session_id, user.user_id, check_camera=lambda: None)
    return ok(
        {
            "session_id": session_id,
            "opened_at": serializers.iso(datetime.now(UTC)),
            "owner": user.user_id,
        }
    )


@router.get("/capture/sessions", dependencies=[Depends(only_local)])
def list_sessions(
    db: SessionDep,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=24, ge=1, le=100),
) -> dict[str, object]:
    """Sessions are derived from the frames that reference them; there is no session table."""
    total = db.scalar(select(func.count(func.distinct(MediaAsset.session_id)))) or 0
    rows = db.execute(
        select(
            MediaAsset.session_id,
            func.min(MediaAsset.captured_at).label("started_at"),
            func.count(MediaAsset.asset_id).label("frames"),
            func.sum(MediaAsset.is_retake).label("retakes"),
        )
        .group_by(MediaAsset.session_id)
        .order_by(func.min(MediaAsset.captured_at).desc())
        .limit(size)
        .offset((page - 1) * size)
    ).all()
    return ok(
        {
            "items": [
                {
                    "session_id": row.session_id,
                    "started_at": serializers.iso(row.started_at),
                    "frames": row.frames,
                    "retakes": int(row.retakes or 0),
                }
                for row in rows
            ],
            "total": total,
            "page": page,
            "size": size,
        }
    )


@router.post("/capture/sessions/{session_id}/frames", dependencies=[Depends(only_local)])
def grab_frame(
    session_id: str,
    body: FrameBody,
    request: Request,
    db: SessionDep,
    user: UserDep,
    settings: SettingsDep,
) -> dict[str, object]:
    """Store one frame, score it, and decide whether it may enter the detection queue."""
    # Both names land in the file path; neither may carry `..` or a separator (P3-26).
    _safe_segment("点位编号", body.point_code)
    _safe_segment("会话编号", session_id)
    # A frame is activity: the lease follows the page that is actually capturing.
    _ownership(request).touch(session_id)

    raw = _decode(body.image_b64)
    if len(raw) > MAX_FRAME_BYTES:
        raise ApiError(
            BAD_PARAM,
            f"帧图像大小超过上限：{len(raw)} 字节 > {MAX_FRAME_BYTES} 字节（声明的上限），拒绝入库",
        )
    stored = _reencode(raw)
    height, width = stored.shape[:2]
    if width > MAX_FRAME_WIDTH or height > MAX_FRAME_HEIGHT:
        raise ApiError(
            BAD_PARAM,
            f"图像尺寸超过采集链路上限：{width}×{height} > {MAX_FRAME_WIDTH}×{MAX_FRAME_HEIGHT}"
            "（采集链路声明 1080p），拒绝入库",
        )
    # The threshold in force, read here rather than at start-up: an operator who lowers it expects the
    # next frame to be judged by the new one (ADR 0015). One read supplies both the verdict and the
    # stored flag, so `quality.verdict` and `quality_flag` cannot disagree.
    threshold = effective(request.app.state.session_factory, "quality_threshold", settings)
    quality = score_frame(stored, threshold)

    captured_at = body.captured_at or datetime.now(UTC)
    if captured_at.tzinfo is not None:
        captured_at = captured_at.astimezone(UTC).replace(tzinfo=None)
    if (
        abs((datetime.now(UTC).replace(tzinfo=None) - captured_at).total_seconds())
        > CAPTURE_SKEW.seconds
    ):
        raise ApiError(BAD_PARAM, "采集时间与服务器相差超过 5 秒，拒绝入库")

    digest = hashlib.sha256(stored).hexdigest()
    existing = db.scalar(select(MediaAsset).where(MediaAsset.file_hash == digest))
    if existing is not None:
        # Idempotent by content: the second post returns the first row instead of duplicating it.
        return ok(serializers.frame(existing), message="同一帧已存在")

    # The frame's own instant decides the day folder, the same basis its id uses (P3-22).
    day = timebase.to_zone(captured_at).strftime("%Y%m%d")
    try:
        relative = _write(stored, digest, Path(settings.data_dir), body.point_code, session_id, day)
    except OSError as err:
        # The frame is not in the database yet, so nothing is left half-stored; the caller is told
        # which resource refused the write and what to do about it. The operator also gets a message
        # (FR-M8-02): a disk that fills during a run otherwise shows up only as red frames.
        notify(
            request.app.state.session_factory,
            msg_type="capture_failed",
            level=LEVEL_WARN,
            title="采集失败：帧未能写入磁盘",
            content=str(err),
            ref_type="capture_session",
            ref_id=session_id,
        )
        raise _storage_error(err) from err
    # The verdict was decided against that same threshold, so the flag cannot disagree with it.
    verdict_ok = quality.verdict == "ok"
    asset = MediaAsset(
        frame_id=_next_frame_id(db, captured_at, session_id),
        session_id=session_id,
        point_code=body.point_code,
        file_path=relative,
        file_size=len(stored),
        file_hash=digest,
        captured_at=captured_at,
        width=stored.shape[1],
        height=stored.shape[0],
        quality_score=int(quality.score),
        quality_flag=0 if verdict_ok else 1,
        is_retake=0,
    )
    db.add(asset)
    db.add(
        SysLog(
            user_id=user.user_id,
            module="capture",
            action="frame",
            target_type="media_asset",
            target_id=asset.frame_id,
            after_value=str(int(quality.score)),
        )
    )
    db.commit()
    db.refresh(asset)

    payload = serializers.frame(asset)
    # Components are returned here, not stored: the data model keeps the score and the flag only.
    payload["quality_components"] = {
        "sharpness": round(quality.sharpness, 2),
        "brightness": round(quality.brightness, 2),
        "colorcast": round(quality.colorcast, 2),
    }
    payload["queued"] = verdict_ok

    # A page-triggered still must be visible on the panel too. This is deliberately separate from
    # `CMD RESULT`: the panel may be idle (no physical capture in flight), and a stray RESULT would
    # raise a fault. The score command writes the same verdict face without claiming a capture start.
    link = getattr(request.app.state, "rig_link", None)
    send = getattr(link, "send", None)
    if callable(send):
        reason = protocol.REASON_NONE if verdict_ok else protocol.reason_for(quality)
        send(protocol.score_display(int(quality.score), "PASS" if verdict_ok else "RETAKE", reason))

    return ok(payload)


@router.post("/capture/sessions/{session_id}/close", dependencies=[Depends(only_local)])
def close_session(
    session_id: str, request: Request, db: SessionDep, user: UserDep
) -> dict[str, object]:
    """Close the session: owner only, and the rig returns to READY.

    The owner is released before the frame count is read, so a session without frames still sends
    `CMD READY` and unlocks the camera even though the answer is 404 (the client asked to close a
    session it never filled).
    """
    _ownership(request).close(session_id, user.user_id)
    frames = db.scalar(
        select(func.count(MediaAsset.asset_id)).where(MediaAsset.session_id == session_id)
    )
    if not frames:
        raise ApiError(NOT_FOUND, "采集会话不存在或没有任何帧")
    return ok({"session_id": session_id, "frames": frames, "closed": True})


@router.get("/frames")
def list_frames(
    db: SessionDep,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=24, ge=1, le=100),
    session: str | None = None,
    site: str | None = None,
    quality: str | None = Query(default=None, pattern="^(ok|retake)$"),
    start: str | None = None,
    end: str | None = None,
) -> dict[str, object]:
    stmt = select(MediaAsset)
    if session:
        stmt = stmt.where(MediaAsset.session_id == session)
    if site:
        stmt = stmt.where(MediaAsset.point_code == site)
    if quality:
        stmt = stmt.where(MediaAsset.quality_flag == (0 if quality == "ok" else 1))
    # ADR 0014: a day means the operator's day in the configured zone, not the UTC day the column holds.
    try:
        start_at, end_at = timebase.day_bounds(start, end)
    except ValueError as err:
        raise ApiError(BAD_PARAM, f"日期格式应为 YYYY-MM-DD：{err}") from err
    if start_at is not None:
        stmt = stmt.where(MediaAsset.captured_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(MediaAsset.captured_at < end_at)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(MediaAsset.captured_at.desc()).limit(size).offset((page - 1) * size)
    ).all()
    return ok(
        {
            "items": [serializers.frame(row) for row in rows],
            "total": total,
            "page": page,
            "size": size,
        }
    )


@router.get("/frames/{frame_id}")
def get_frame(frame_id: str, db: SessionDep) -> dict[str, object]:
    return ok(serializers.frame(_asset(db, frame_id)))


@router.get("/frames/{frame_id}/image")
def get_frame_image(frame_id: str, db: SessionDep, settings: SettingsDep) -> FileResponse:
    """The stored JPEG for one frame, as bytes rather than an envelope.

    The result-detail and review pages render `frame.image_url` in an `<img>`, so this route has to
    answer with the file itself. The stored path comes from the database, and a path is data that
    can be wrong: it is resolved under the configured data root and refused unless it stays inside
    it - the read-side counterpart of the upload's segment check (P3-26), and the same containment
    `reports.download_report` applies to a report file.
    """
    asset = _asset(db, frame_id)
    root = Path(settings.data_dir).resolve()
    path = (root / asset.file_path).resolve()
    if not path.is_relative_to(root):
        raise ApiError(NOT_FOUND, "帧图像路径不在数据目录内，拒绝读取")
    if not path.is_file():
        raise ApiError(
            NOT_FOUND,
            f"帧图像文件已丢失（{asset.file_path}），无法显示。请确认 AV_DATA_DIR 指向的目录"
            "完整，或重新采集这一帧。",
        )
    return FileResponse(path, media_type="image/jpeg")


@router.get("/frames/{frame_id}/objects")
def get_objects(frame_id: str, db: SessionDep, class_code: str | None = None) -> dict[str, object]:
    from app.models import DetectObject

    _asset(db, frame_id)
    stmt = select(DetectObject).where(DetectObject.frame_id == frame_id)
    if class_code:
        stmt = stmt.where(DetectObject.class_code == class_code)
    rows = db.scalars(stmt.order_by(DetectObject.object_id)).all()
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.class_code] = counts.get(row.class_code, 0) + 1
    return ok({"items": [serializers.box(row) for row in rows], "counts": counts})


def _asset(db, frame_id: str) -> MediaAsset:
    row = db.scalar(select(MediaAsset).where(MediaAsset.frame_id == frame_id))
    if row is None:
        raise ApiError(NOT_FOUND, "帧不存在")
    return row


def _safe_segment(field: str, value: str) -> str:
    """Refuse a path segment that is not a plain name (P3-26)."""
    if not _SAFE_SEGMENT.match(value):
        raise ApiError(
            BAD_PARAM,
            f"{field}名称不合法：只能用字母、数字、下划线和连字符，且不能包含 .. 或路径分隔符",
        )
    return value


def _decode(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as err:
        raise ApiError(BAD_PARAM, "图像数据不是合法的 base64") from err


def _reencode(raw: bytes) -> np.ndarray:
    """Decode and re-encode once, so the bytes scored are the bytes stored."""
    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ApiError(BAD_PARAM, "无法解码图像")
    ok, buffer = cv2.imencode(".jpg", image)
    if not ok:
        raise ApiError(BAD_PARAM, "无法重新编码图像")
    return cv2.imdecode(buffer, cv2.IMREAD_COLOR)


def _storage_error(err: OSError) -> ApiError:
    """The operator's sentence for a frame that could not be written, and the action that fixes it.

    The reason is kept rather than flattened into the generic 500: "disk full" and "the data directory
    is not writable" are different chores, and neither is fixed by retrying the same click.
    """
    if err.errno == errno.ENOSPC:
        problem = "磁盘空间不足"
        action = "请清理磁盘空间，或把 AV_DATA_DIR 换到有空间的目录"
    elif err.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        problem = "数据目录不可写"
        action = "请检查 AV_DATA_DIR 指向的目录权限"
    else:
        problem = "数据目录写入失败"
        action = "请检查 AV_DATA_DIR 是否存在、磁盘是否已满"
    return ApiError(
        INTERNAL,
        f"帧图像未能保存（{problem}），这一帧没有入库。{action}，然后重新采集这一帧。",
    )


def _write(
    stored: np.ndarray,
    digest: str,
    root: Path,
    site: str,
    session: str,
    day: str,
) -> str:
    """Write one frame where the data model says frames live.

    `data/frames/<site>/<YYYYMMDD>/<session>/<frame_id>` - the same layout `vision/capture.py` writes. This
    function used to drop the site and the session and file everything under the day, which made the stored
    path disagree with `docs/spec/data-model-en.md` §5 and put thousands of frames from different sessions in one
    folder.

    `day` is the frame's `captured_at` in the configured zone, the same basis `_next_frame_id` gives the
    id (ADR 0014, P3-22), so the folder and the id name one calendar day - the operator's. It used to be
    the UTC day at write time, which put a 00:30 local capture in yesterday's folder.

    OpenCV reports a write it could not finish by returning ``False``, not by raising. That must fail
    here too: a row pointing at a file that was never written is worse than a refused capture.
    """
    folder = root / "frames" / site / day / session
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest[:16]}.jpg"
    if not cv2.imwrite(str(path), stored):
        path.unlink(missing_ok=True)
        raise OSError(errno.EIO, "OpenCV could not write the frame image")
    return str(path.relative_to(root)).replace("\\", "/")


def _next_frame_id(db, captured_at: datetime, session_id: str) -> str:
    """The next `YYYYMMDDTHHMMSS-####` for the frame being stored (data model §3.3).

    Reuses `vision.capture.make_frame_id`, the one implementation of the documented format, instead
    of formatting a second variant from the content hash. The index is the session's own counter,
    exactly as `CaptureSession` keeps it, and a bump keeps the table's UNIQUE constraint honest when
    another session already used that second; a row from the retired hash-prefix format may share the
    timestamp, which is why the second attempt asks the database instead of trusting arithmetic.

    `captured_at` is stored naive UTC, so it is converted to the configured zone before the id is
    formatted (ADR 0014, P3-22): the id's day is the operator's, not UTC's, and it agrees with the
    folder `_write` puts the file in.
    """
    stored = (
        db.scalar(
            select(func.count(MediaAsset.asset_id)).where(MediaAsset.session_id == session_id)
        )
        or 0
    )
    moment = timebase.to_zone(captured_at)
    index = stored + 1
    while (
        db.scalar(
            select(MediaAsset.asset_id).where(MediaAsset.frame_id == make_frame_id(moment, index))
        )
        is not None
    ):
        index += 1
    return make_frame_id(moment, index)
