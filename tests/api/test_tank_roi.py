"""The tank region of interest (P0/P1).

Most of this is the parser and the one rule that decides a box's side of the line: a box is kept
when its **centre** is inside, which is what lets a near-wall urchin keep a box that hangs over the
edge. The last tests run the filter where it is applied - the detection queue, which every stored
box passes through, and the statistics that count those rows.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from app.config import Settings
from app.db import Base, engine_from_dsn
from app.models import DetectObject, MediaAsset
from app.routers.stats import species_counts
from app.routers.tasks import BatchBody, create_batch
from app.seed import seed_species
from app.vision.roi import FULL_FRAME, Roi
from app.worker import process_task
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

#: The left half of the picture: a box in the left half is in the "tank", one on the right is not.
LEFT_HALF = "0,0 0.5,0 0.5,1 0,1"

INSIDE = {"class_code": "holothurian", "confidence": 0.9, "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2}
OUTSIDE = {"class_code": "holothurian", "confidence": 0.9, "x": 0.8, "y": 0.1, "w": 0.1, "h": 0.1}
#: The centre is at 0.45, inside; the right edge at 0.6 reaches outside the polygon.
STRADDLING = {
    "class_code": "holothurian",
    "confidence": 0.8,
    "x": 0.3,
    "y": 0.35,
    "w": 0.3,
    "h": 0.3,
}
#: The centre is at 0.55, outside; the left edge starts inside the polygon.
STRADDLING_OUT = {
    "class_code": "holothurian",
    "confidence": 0.7,
    "x": 0.45,
    "y": 0.45,
    "w": 0.2,
    "h": 0.2,
}


def test_no_value_is_the_whole_frame() -> None:
    """Off unless a deployment names the tank, which is what keeps every existing install unchanged."""
    roi = Roi.parse("")
    assert roi.full_frame and FULL_FRAME.full_frame
    assert roi.keeps(INSIDE) and roi.keeps(OUTSIDE)


def test_the_configured_polygon_is_parsed_and_the_edges_are_checked() -> None:
    roi = Roi.parse(LEFT_HALF)
    assert not roi.full_frame
    assert roi.points[0] == (0.0, 0.0) and len(roi.points) == 4


@pytest.mark.parametrize(
    "value",
    [
        "0,0 1,1",  # two points are a line
        "0,0 1,0 2,0",  # outside 0-1
        "0,0 1,0 a,1",  # not a number
        "0,0 1,0 1",  # not an x,y pair
        "0,0 0.5,0.5 1,1",  # collinear: zero area
    ],
)
def test_a_polygon_that_cannot_filter_is_refused(value: str) -> None:
    with pytest.raises(ValueError):
        Roi.parse(value)


def test_settings_refuse_a_bad_roi_at_start_up() -> None:
    """A typo must stop the app, not silently stream unfiltered boxes under a filtered setting."""
    with pytest.raises(ValidationError):
        Settings(tank_roi="0,0 1,1")
    settings = Settings(tank_roi=LEFT_HALF)
    assert not settings.tank_roi_polygon.full_frame
    assert Settings(tank_roi="").tank_roi_polygon.full_frame


def test_a_box_is_kept_by_its_centre_not_its_corners() -> None:
    roi = Roi.parse(LEFT_HALF)
    assert roi.keeps(INSIDE) and not roi.keeps(OUTSIDE)
    # The near-wall case: the box hangs over the polygon's edge but the animal is in the tank.
    assert roi.keeps(STRADDLING) and not roi.keeps(STRADDLING_OUT)
    boxes = [dict(INSIDE), dict(OUTSIDE), dict(STRADDLING)]
    kept = roi.filter(boxes)
    assert kept == [INSIDE, STRADDLING], "order is kept and no box is copied or renumbered"
    assert kept[0] is boxes[0]


@pytest.fixture
def session_factory(tmp_path):
    engine = engine_from_dsn(f"sqlite:///{(tmp_path / 'roi.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_species(session)
        session.commit()
    yield factory
    engine.dispose()


def _one_frame(factory: sessionmaker) -> str:
    now = datetime.now(UTC).replace(tzinfo=None)
    with factory() as session:
        session.add(
            MediaAsset(
                frame_id="20261210T120000-0001",
                session_id="s-roi",
                point_code="A3",
                file_path="frames/roi.jpg",
                file_size=1024,
                file_hash="a" * 64,
                captured_at=now,
                width=1920,
                height=1080,
                quality_score=80,
                quality_flag=0,
                is_retake=0,
            )
        )
        session.commit()
    return "20261210T120000-0001"


def test_the_queue_stores_only_boxes_inside_the_tank(session_factory) -> None:
    """The rig button and the batch page both arrive here, so this is where the filter has to be.

    The statistics count `detect_object` rows, so they are covered by the same test: the door box
    never becomes a row, and the species count says so.
    """
    frame_id = _one_frame(session_factory)
    with session_factory() as session:
        task_id = create_batch(session, BatchBody(frame_ids=[frame_id])).task_id

    def detector(asset):
        return [dict(INSIDE), dict(OUTSIDE), dict(STRADDLING)]

    process_task(
        session_factory,
        task_id,
        detector=detector,
        roi=Roi.parse(LEFT_HALF),
    )

    with session_factory() as session:
        rows = session.scalars(select(DetectObject).order_by(DetectObject.object_id)).all()
        assert [float(row.x) for row in rows] == [0.1, 0.3]
        assert session.scalar(select(func.count(DetectObject.object_id))) == 2

        now = datetime.now(UTC).replace(tzinfo=None)
        counts = species_counts(
            session,
            datetime(2026, 12, 10, tzinfo=UTC).replace(tzinfo=None),
            now,
            "raw",
        )
    assert counts == {"holothurian": 2}
