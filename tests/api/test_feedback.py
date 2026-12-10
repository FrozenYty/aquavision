"""False-positive feedback (P1): one box rejected, one negative candidate on disk.

The route exists because the capture page already offers a `误报` control per box; what these tests
hold is the promise that control makes to the operator and to the next training run: the box leaves
the reviewed counts but stays in the table, the crop is written with a margin and a sidecar that
names the reason and the author, a repeat submission adds nothing, and a caller who names the wrong
frame or class is told which of the two is wrong.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest
from app.config import get_settings
from app.db import Base, engine_from_dsn
from app.models import DetectObject, DetectTask, MediaAsset, SysLog, SysUser
from app.security import hash_password
from app.seed import seed_species
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

CAPTURED_AT = datetime(2026, 12, 10, 12, 0, 0)
FRAME_ID = "20261210T120000-0001"
IMAGE_WIDTH = 640
IMAGE_HEIGHT = 480


@pytest.fixture
def client(tmp_path, monkeypatch):
    """An app over a throwaway database, with the species rows and one signed-in user."""
    dsn = f"sqlite:///{(tmp_path / 'feedback.db').as_posix()}"
    monkeypatch.setenv("DB_DSN", dsn)
    monkeypatch.setenv("AV_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AV_WORKER_ENABLED", "0")
    get_settings.cache_clear()

    from app.main import create_app

    app = create_app()
    engine = engine_from_dsn(dsn)
    app.state.engine = engine
    app.state.session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    with app.state.session_factory() as session:
        seed_species(session)
        hashed, salt = hash_password("password123")
        session.add(
            SysUser(
                username="admin",
                password_hash=hashed,
                salt=salt,
                role_code="admin",
                real_name="admin",
                status=1,
                fail_count=0,
            )
        )
        session.commit()

    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def sign_in(client: TestClient) -> dict[str, str]:
    body = client.post(
        "/api/auth/login", json={"username": "admin", "password": "password123"}
    ).json()
    assert body["code"] == 0, body
    return {"Authorization": f"Bearer {body['data']['token']}"}


def seed_frame(client: TestClient, *, image: bool = True, review_status: int = 0) -> int:
    """One stored frame with a real JPEG on disk and one detected box; returns the object id."""
    data_dir = Path(get_settings().data_dir)
    relative = f"frames/A3/{FRAME_ID}.jpg"
    path = data_dir / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if image:
        picture = np.zeros((IMAGE_HEIGHT, IMAGE_WIDTH, 3), dtype=np.uint8)
        picture[100:260, 150:340] = (40, 120, 200)
        assert cv2.imwrite(str(path), picture)

    factory = client.app.state.session_factory
    with factory() as session:
        asset = MediaAsset(
            frame_id=FRAME_ID,
            session_id="s-feedback",
            point_code="A3",
            file_path=relative,
            file_size=path.stat().st_size if path.is_file() else 0,
            file_hash="a" * 64,
            captured_at=CAPTURED_AT,
            width=IMAGE_WIDTH,
            height=IMAGE_HEIGHT,
            quality_score=80,
            quality_flag=0,
            is_retake=0,
        )
        session.add(asset)
        session.flush()
        task = DetectTask(
            task_code="DT-FEEDBACK",
            task_type=2,
            asset_count=1,
            status=2,
            progress=100,
            obj_count=1,
        )
        session.add(task)
        session.flush()
        row = DetectObject(
            task_id=task.task_id,
            asset_id=asset.asset_id,
            frame_id=FRAME_ID,
            class_code="strongylocentrotus",
            confidence=0.91,
            x=0.25,
            y=0.25,
            w=0.25,
            h=0.25,
            is_manual=0,
            review_status=review_status,
        )
        session.add(row)
        session.commit()
        return row.object_id


def body(object_id: int, **overrides) -> dict:
    payload = {
        "frame_id": FRAME_ID,
        "object_id": object_id,
        "class_code": "strongylocentrotus",
        "reason": "缸门合页，不是海胆",
    }
    payload.update(overrides)
    return payload


def test_one_feedback_rejects_the_box_and_writes_the_candidate(client):
    object_id = seed_frame(client)
    headers = sign_in(client)

    response = client.post("/api/feedback/false-positive", json=body(object_id), headers=headers)
    payload = response.json()
    assert payload["code"] == 0, payload
    data = payload["data"]
    assert data["review_status"] == 3
    assert data["already"] is False
    assert data["candidate"] == f"negatives/false-positive/{FRAME_ID}/{object_id}.jpg"

    data_dir = Path(get_settings().data_dir)
    crop_path = data_dir / data["candidate"]
    assert crop_path.is_file()
    crop = cv2.imread(str(crop_path))
    # The box is 160x120 pixels; the crop adds 16 pixels on every side and is not clipped here.
    assert crop.shape[:2] == (152, 192)

    sidecar = json.loads(crop_path.with_suffix(".json").read_text(encoding="utf-8"))
    assert sidecar["reason"] == "缸门合页，不是海胆"
    assert sidecar["object_id"] == object_id
    assert sidecar["class_code"] == "strongylocentrotus"
    assert sidecar["source_image"] == f"frames/A3/{FRAME_ID}.jpg"
    assert sidecar["candidate"] == data["candidate"]

    with client.app.state.session_factory() as session:
        row = session.get(DetectObject, object_id)
        assert row is not None and row.review_status == 3
        log = session.scalar(select(SysLog).where(SysLog.module == "feedback"))
        assert log is not None
        assert log.action == "false_positive"
        assert log.target_id == str(object_id)
        assert json.loads(log.after_value)["reason"] == "缸门合页，不是海胆"


def test_the_reviewed_counts_drop_the_box_while_the_raw_ones_keep_it(client):
    from app.routers.stats import species_counts

    object_id = seed_frame(client)
    headers = sign_in(client)
    assert (
        client.post("/api/feedback/false-positive", json=body(object_id), headers=headers).json()[
            "code"
        ]
        == 0
    )

    start, until = CAPTURED_AT - timedelta(days=1), CAPTURED_AT + timedelta(days=1)
    with client.app.state.session_factory() as session:
        reviewed = species_counts(session, start, until, "reviewed")
        raw = species_counts(session, start, until, "raw")
    assert reviewed.get("strongylocentrotus", 0) == 0
    assert raw.get("strongylocentrotus", 0) == 1


def test_a_repeat_submission_writes_nothing_new(client):
    object_id = seed_frame(client)
    headers = sign_in(client)
    client.post("/api/feedback/false-positive", json=body(object_id), headers=headers)
    crop = Path(get_settings().data_dir) / f"negatives/false-positive/{FRAME_ID}/{object_id}.jpg"
    first = crop.read_bytes()

    again = client.post(
        "/api/feedback/false-positive",
        json=body(object_id, reason="第二次点击"),
        headers=headers,
    ).json()
    assert again["code"] == 0
    assert again["data"]["already"] is True
    assert again["message"] == "该检测框已标记为误报"
    assert crop.read_bytes() == first


def test_a_box_a_review_already_rejected_is_reported_as_already(client):
    object_id = seed_frame(client, review_status=3)
    headers = sign_in(client)
    payload = client.post(
        "/api/feedback/false-positive", json=body(object_id), headers=headers
    ).json()
    assert payload["code"] == 0
    assert payload["data"]["already"] is True
    assert not (Path(get_settings().data_dir) / payload["data"]["candidate"]).exists()


def test_errors_name_what_is_wrong(client):
    object_id = seed_frame(client)
    headers = sign_in(client)

    unknown_frame = client.post(
        "/api/feedback/false-positive",
        json=body(object_id, frame_id="20260101T000000-0001"),
        headers=headers,
    ).json()
    assert unknown_frame["code"] == 40401

    unknown_box = client.post(
        "/api/feedback/false-positive", json=body(object_id + 999), headers=headers
    ).json()
    assert unknown_box["code"] == 40401

    wrong_class = client.post(
        "/api/feedback/false-positive", json=body(object_id, class_code="chlamys"), headers=headers
    ).json()
    assert wrong_class["code"] == 40002
    assert "类别" in wrong_class["message"]

    blank_reason = client.post(
        "/api/feedback/false-positive", json=body(object_id, reason="   "), headers=headers
    ).json()
    assert blank_reason["code"] == 40002
    assert "原因" in blank_reason["message"]

    unauthenticated = client.post("/api/feedback/false-positive", json=body(object_id)).json()
    assert unauthenticated["code"] == 40102


def test_a_box_from_another_frame_is_refused(client):
    seed_frame(client)
    other = seed_second_frame(client)
    headers = sign_in(client)
    payload = client.post("/api/feedback/false-positive", json=body(other), headers=headers).json()
    assert payload["code"] == 40002
    assert "不属于该帧" in payload["message"]


def seed_second_frame(client: TestClient) -> int:
    """A second stored frame, so a box can be named with the wrong frame on purpose."""
    frame_id = "20261210T120000-0002"
    factory = client.app.state.session_factory
    with factory() as session:
        asset = MediaAsset(
            frame_id=frame_id,
            session_id="s-feedback",
            point_code="A3",
            file_path=f"frames/A3/{frame_id}.jpg",
            file_size=0,
            file_hash="b" * 64,
            captured_at=CAPTURED_AT,
            width=IMAGE_WIDTH,
            height=IMAGE_HEIGHT,
            quality_score=80,
            quality_flag=0,
            is_retake=0,
        )
        session.add(asset)
        session.flush()
        task = DetectTask(
            task_code="DT-FEEDBACK-2",
            task_type=2,
            asset_count=1,
            status=2,
            progress=100,
            obj_count=1,
        )
        session.add(task)
        session.flush()
        row = DetectObject(
            task_id=task.task_id,
            asset_id=asset.asset_id,
            frame_id=frame_id,
            class_code="strongylocentrotus",
            confidence=0.8,
            x=0.1,
            y=0.1,
            w=0.1,
            h=0.1,
            is_manual=0,
            review_status=0,
        )
        session.add(row)
        session.commit()
        return row.object_id


def test_a_missing_image_is_a_named_error_not_a_500(client):
    object_id = seed_frame(client, image=False)
    headers = sign_in(client)
    payload = client.post(
        "/api/feedback/false-positive", json=body(object_id), headers=headers
    ).json()
    assert payload["code"] == 40401
    assert "帧图像文件已丢失" in payload["message"]
