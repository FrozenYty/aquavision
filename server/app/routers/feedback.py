"""False-positive feedback: a box the operator says is not an animal (P1).

The capture page shows a `误报` control beside every detected box. What it sends is the operator's
judgement about one box, and the server has to do three things with it: record who said it, take the
box out of the counts, and keep the pixels so the next fine-tune can learn from the mistake without
re-deriving the rectangle.

The box is not deleted. `review_status` becomes 3 - the same "rejected, not removed" state a review
rejection writes (AC-15) - so the audit trail and the automatic result stay queryable, the reviewed
basis of the statistics stops counting it, and the hard-example pool drops it (FR-M4-03). The crop is
written under `data/negatives/false-positive/` beside a small JSON sidecar: those are training data,
never committed (`data/` is ignored), read by a person or a training script, not by the API. The
audit row is `sys_log`, like every other state change.

**The crop carries a margin.** A detector's box is tight around what it thought it saw; a negative
crop that is equally tight teaches the next model only that rectangle. Ten percent of the box's
longer side is added on each side, clipped to the frame, so the candidate keeps some of its
surroundings - and a box at the frame edge is clipped, not refused.

**Repeating the request is not an error.** The control can be clicked twice, or a page can resend
after a timeout; the second call answers `already: true` with the same crop path instead of writing a
second candidate. Feedback on a box that a review already rejected is treated the same way: the
judgement is already recorded, and the operator is told so.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import timebase
from app.deps import SessionDep, SettingsDep, UserDep, get_current_user
from app.envelope import BAD_PARAM, INTERNAL, NOT_FOUND, ApiError, ok
from app.models import DetectObject, MediaAsset, SysLog

router = APIRouter(
    prefix="/api/feedback", tags=["feedback"], dependencies=[Depends(get_current_user)]
)

#: Rejected, not deleted: the same code `review` writes when it removes a box (AC-15). Defining it
#: here as a name rather than a bare 3 keeps the two paths visibly the same decision.
REJECTED = 3

#: The share of the box's longer side added on every side of the crop.
CROP_MARGIN = 0.10

#: Where a candidate lives, relative to the data root. A folder per frame keeps a page's several
#: boxes together; the file name is the object id, which is unique in the table.
CANDIDATE_DIR = Path("negatives") / "false-positive"


class FalsePositiveBody(BaseModel):
    frame_id: str = Field(min_length=1, max_length=32)
    object_id: int = Field(ge=1)
    class_code: str = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=1, max_length=200)


@router.post("/false-positive")
def report_false_positive(
    body: FalsePositiveBody,
    db: SessionDep,
    user: UserDep,
    settings: SettingsDep,
) -> dict[str, object]:
    """Reject one box and cut it out as a negative candidate."""
    reason = body.reason.strip()
    if not reason:
        raise ApiError(BAD_PARAM, "误报原因不能为空")

    asset = db.scalar(select(MediaAsset).where(MediaAsset.frame_id == body.frame_id))
    if asset is None:
        raise ApiError(NOT_FOUND, "帧不存在")
    row = db.scalar(select(DetectObject).where(DetectObject.object_id == body.object_id))
    if row is None:
        raise ApiError(NOT_FOUND, "检测框不存在")
    # A box that belongs to another frame is a client mistake, not a missing resource: the id the
    # page sent and the frame it says it came from disagree, and only the caller can fix that.
    if row.frame_id != body.frame_id:
        raise ApiError(BAD_PARAM, "检测框不属于该帧")
    if row.class_code != body.class_code:
        raise ApiError(BAD_PARAM, "类别与检测框不符")

    relative = _candidate_relative(body.frame_id, body.object_id)
    if row.review_status == REJECTED:
        return ok(
            {
                "frame_id": body.frame_id,
                "object_id": body.object_id,
                "class_code": row.class_code,
                "review_status": REJECTED,
                "candidate": relative,
                "already": True,
            },
            message="该检测框已标记为误报",
        )

    crop = _crop(_frame_image(asset, settings), row)
    _write_candidate(
        settings,
        relative,
        crop,
        {
            "frame_id": body.frame_id,
            "object_id": body.object_id,
            "class_code": row.class_code,
            "reason": reason,
            "box": {
                "x": float(row.x),
                "y": float(row.y),
                "w": float(row.w),
                "h": float(row.h),
            },
            "source_image": asset.file_path,
            "candidate": relative,
            "user_id": user.user_id,
            "created_at": timebase.iso(timebase.now(), timespec="seconds"),
        },
    )

    row.review_status = REJECTED
    db.add(
        SysLog(
            user_id=user.user_id,
            module="feedback",
            action="false_positive",
            target_type="detect_object",
            target_id=str(body.object_id),
            after_value=json.dumps(
                {"frame_id": body.frame_id, "class_code": row.class_code, "reason": reason},
                ensure_ascii=False,
            ),
        )
    )
    db.commit()

    return ok(
        {
            "frame_id": body.frame_id,
            "object_id": body.object_id,
            "class_code": row.class_code,
            "review_status": REJECTED,
            "candidate": relative,
            "already": False,
        },
        message="已加入负样本候选",
    )


def _candidate_relative(frame_id: str, object_id: int) -> str:
    return (CANDIDATE_DIR / frame_id / f"{object_id}.jpg").as_posix()


def _frame_image(asset: MediaAsset, settings: SettingsDep) -> np.ndarray:
    """The stored frame, refused unless its path stays inside the data root.

    The path comes from the database and a path is data that can be wrong; this is the same
    containment `capture.get_frame_image` applies, because both read a file the row names.
    """
    root = Path(settings.data_dir).resolve()
    path = (root / asset.file_path).resolve()
    if not path.is_relative_to(root):
        raise ApiError(NOT_FOUND, "帧图像路径不在数据目录内，拒绝读取")
    if not path.is_file():
        raise ApiError(
            NOT_FOUND,
            f"帧图像文件已丢失（{asset.file_path}），无法裁出负样本。请确认 AV_DATA_DIR 指向的目录完整，"
            "或重新采集这一帧。",
        )
    stored = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if stored is None:
        raise ApiError(NOT_FOUND, "帧图像无法解码，无法裁出负样本")
    return stored


def _crop(stored: np.ndarray, row: DetectObject) -> np.ndarray:
    """The box plus a margin, clipped to the frame.

    Coordinates are the contract's normalised top-left convention, so the box is scaled by the
    image's own size rather than trusting a stored width and height that a resize could have made
    stale.
    """
    height, width = stored.shape[:2]
    left = int(round(float(row.x) * width))
    top = int(round(float(row.y) * height))
    right = int(round((float(row.x) + float(row.w)) * width))
    bottom = int(round((float(row.y) + float(row.h)) * height))
    if right <= left or bottom <= top:
        raise ApiError(BAD_PARAM, "检测框面积为 0，无法裁出负样本")
    pad = max(2, int(round(CROP_MARGIN * max(right - left, bottom - top))))
    top, bottom = max(0, top - pad), min(height, bottom + pad)
    left, right = max(0, left - pad), min(width, right + pad)
    crop = stored[top:bottom, left:right]
    if crop.size == 0:
        raise ApiError(BAD_PARAM, "检测框位于图像之外，无法裁出负样本")
    return crop


def _write_candidate(
    settings: SettingsDep, relative: str, crop: np.ndarray, metadata: dict[str, object]
) -> None:
    """Write the crop and its sidecar; a write that fails is the operator's next step, not a 500."""
    root = Path(settings.data_dir)
    path = root / relative
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(path), crop):
            raise OSError("OpenCV could not write the candidate crop")
        (path.with_suffix(".json")).write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as err:
        raise ApiError(
            INTERNAL,
            f"负样本候选未能保存（{err}），这一条反馈没有入库。请检查 AV_DATA_DIR 是否存在、"
            "磁盘是否已满，然后重新提交。",
        ) from err
