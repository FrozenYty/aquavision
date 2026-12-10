"""Persist a frame captured by the physical rig button and queue it for detection.

The regular capture route owns the same jobs for browser-submitted frames. The rig path differs in
two ways: it already has JPEG bytes from the verdict camera, and it has no browser session. It therefore
uses one fixed session (`s-rig`) and the A3 site, writes the file under the data root, and feeds the
existing detection queue with a one-frame task. The board still gets its verdict from `RigService`;
this module runs after that verdict, so a slow disk or model cannot delay the panel's answer.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app import timebase
from app.config import Settings
from app.models import MediaAsset
from app.routers.tasks import BatchBody, create_batch
from app.vision.capture import make_frame_id
from app.vision.quality import Quality

log = logging.getLogger("aquavision.rig.ingest")

#: One session and one site: a button press is not a browser session, and the data model still needs
#: both values on every frame. The page reads this session to show the last device capture.
RIG_SESSION = "s-rig"
RIG_SITE = "A3"


def ingest_trigger(
    session_factory: sessionmaker,
    settings: Settings,
    quality: Quality,
    jpeg: bytes | None,
) -> str | None:
    """Store one rig frame and queue it when it passed the quality gate.

    Returns the stored frame id, or None when there was no image or the image could not be written.
    A failure is logged and swallowed: the rig's verdict has already been sent, and the operator's
    next press is a better recovery than a raised exception in the BLE reader thread.
    """
    if not jpeg:
        return None
    stored = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
    if stored is None:
        log.warning("rig ingest: captured JPEG could not be decoded")
        return None

    digest = hashlib.sha256(jpeg).hexdigest()
    captured_at = datetime.now(UTC).replace(tzinfo=None)
    day = timebase.to_zone(captured_at).strftime("%Y%m%d")
    root = Path(settings.data_dir)

    with session_factory() as session:
        existing = session.scalar(select(MediaAsset).where(MediaAsset.file_hash == digest))
        if existing is not None:
            return existing.frame_id

        count = (
            session.scalar(
                select(func.count(MediaAsset.asset_id)).where(MediaAsset.session_id == RIG_SESSION)
            )
            or 0
        )
        # The count is only a starting point; a previous process may have used the same second.
        frame_id = make_frame_id(timebase.now(), count + 1)
        while session.scalar(select(MediaAsset.asset_id).where(MediaAsset.frame_id == frame_id)):
            count += 1
            frame_id = make_frame_id(timebase.now(), count + 1)

        relative = f"frames/{RIG_SITE}/{day}/{RIG_SESSION}/{frame_id}.jpg"
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(jpeg)

        asset = MediaAsset(
            frame_id=frame_id,
            session_id=RIG_SESSION,
            point_code=RIG_SITE,
            file_path=relative,
            file_size=len(jpeg),
            file_hash=digest,
            captured_at=captured_at,
            width=int(stored.shape[1]),
            height=int(stored.shape[0]),
            quality_score=int(quality.score),
            quality_flag=0 if quality.verdict == "ok" else 1,
            is_retake=0,
        )
        session.add(asset)
        session.commit()
        session.refresh(asset)

        if quality.verdict != "ok":
            log.info("rig ingest: %s stored as retake (%d)", frame_id, quality.score)
            return frame_id

        try:
            create_batch(session, BatchBody(frame_ids=[frame_id]))
        except Exception:  # noqa: BLE001 - the frame is still useful; the page can retry detection
            log.exception("rig ingest: frame %s stored but could not be queued", frame_id)
            return frame_id
        log.info("rig ingest: %s stored and queued", frame_id)
        return frame_id
