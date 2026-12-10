"""The stored frame image, served to the pages that render it (the P4-20 finding).

The result-detail and review pages render `frame.image_url` in an `<img>`, but the real payload never
carried the field and no route served the stored bytes: the mock fixtures supplied the picture, the
server did not, so every real frame was a placeholder. These tests state the read path end to end - a
frame stored by the real capture route comes back as exactly the bytes on disk, the address in the
payload is this route, and neither an unknown frame nor a path outside the data root leaks a file.
"""

from __future__ import annotations

import base64
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pytest
from app.config import get_settings
from app.db import Base, engine_from_dsn
from app.envelope import NOT_FOUND, UNAUTHENTICATED
from app.models import MediaAsset, SysUser
from app.security import hash_password
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parent.parent.parent


@pytest.fixture
def client(tmp_path, monkeypatch):
    """An app over a throwaway database, built the way `tests/api/test_frames_filters.py` builds it."""
    dsn = f"sqlite:///{(tmp_path / 'frame-image.db').as_posix()}"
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

    # The capture routes accept only the local machine (FR-M1-02, P3-20), so this client says where
    # it is instead of relying on the test runner's default address.
    with TestClient(app, client=("127.0.0.1", 50000)) as test_client:
        yield test_client
    get_settings.cache_clear()


def sign_in(client: TestClient) -> str:
    body = client.post(
        "/api/auth/login", json={"username": "admin", "password": "password123"}
    ).json()
    assert body["code"] == 0, body
    return body["data"]["token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def a_jpeg(seed: int = 0) -> str:
    """A small textured JPEG, base64 encoded; a flat frame would fail the quality gate instead."""
    image = np.random.default_rng(seed).integers(0, 255, (48, 64, 3), dtype=np.uint8)
    ok, buffer = cv2.imencode(".jpg", image)
    assert ok
    return base64.b64encode(buffer.tobytes()).decode("ascii")


def capture_frame(client: TestClient, token: str, seed: int = 0) -> dict:
    """Store one frame through the real capture route and return its payload."""
    session = client.post("/api/capture/sessions", headers=auth(token)).json()["data"]
    body = client.post(
        f"/api/capture/sessions/{session['session_id']}/frames",
        json={"point_code": "A3", "image_b64": a_jpeg(seed)},
        headers=auth(token),
    ).json()
    assert body["code"] == 0, body
    return body["data"]


def stored_path(client: TestClient, frame_id: str) -> Path:
    """The file the capture route wrote for `frame_id`, under the configured data root."""
    with client.app.state.session_factory() as session:
        asset = session.scalar(select(MediaAsset).where(MediaAsset.frame_id == frame_id))
        assert asset is not None
        return Path(get_settings().data_dir) / asset.file_path


def test_the_payload_points_at_the_route(client):
    token = sign_in(client)
    frame = capture_frame(client, token)
    assert frame["image_url"] == f"/api/frames/{frame['frame_id']}/image"


def test_the_stored_jpeg_is_served_back_byte_for_byte(client):
    token = sign_in(client)
    frame = capture_frame(client, token)
    stored = stored_path(client, frame["frame_id"])
    assert stored.is_file()

    response = client.get(frame["image_url"], headers=auth(token))
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == stored.read_bytes()


def test_the_list_and_the_detail_both_carry_the_url(client):
    token = sign_in(client)
    frame = capture_frame(client, token)
    expected = f"/api/frames/{frame['frame_id']}/image"

    detail = client.get(f"/api/frames/{frame['frame_id']}", headers=auth(token)).json()
    assert detail["code"] == 0, detail
    assert detail["data"]["image_url"] == expected

    page = client.get("/api/frames", headers=auth(token)).json()
    assert page["code"] == 0, page
    [item] = [row for row in page["data"]["items"] if row["frame_id"] == frame["frame_id"]]
    assert item["image_url"] == expected
    # The address the payload gives is the one that serves the picture.
    response = client.get(item["image_url"], headers=auth(token))
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


def test_an_unknown_frame_answers_the_contracts_not_found(client):
    token = sign_in(client)
    response = client.get("/api/frames/no-such-frame/image", headers=auth(token))
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == NOT_FOUND
    assert body["data"] is None
    assert "帧" in body["message"]


def test_a_missing_file_is_an_actionable_error_not_a_traceback(client):
    token = sign_in(client)
    frame = capture_frame(client, token)
    stored_path(client, frame["frame_id"]).unlink()

    response = client.get(frame["image_url"], headers=auth(token))
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == NOT_FOUND
    assert body["data"] is None
    assert "丢失" in body["message"]
    assert "AV_DATA_DIR" in body["message"]
    assert "Traceback" not in response.text


def test_a_stored_path_outside_the_data_root_is_refused(client, tmp_path):
    """A row whose path leaves the data root must not serve whatever it points at."""
    token = sign_in(client)
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(b"\xff\xd8 not a frame the data root holds")
    frame_id = "20261201T120000-0001"
    with client.app.state.session_factory() as session:
        session.add(
            MediaAsset(
                frame_id=frame_id,
                session_id="s-outside",
                point_code="A3",
                file_path="../outside.jpg",
                file_size=len(outside.read_bytes()),
                file_hash="0" * 64,
                captured_at=datetime(2026, 12, 1, 4, 0),
                width=64,
                height=48,
            )
        )
        session.commit()

    response = client.get(f"/api/frames/{frame_id}/image", headers=auth(token))
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == NOT_FOUND
    assert "数据目录" in body["message"]
    assert response.content != outside.read_bytes()


def test_the_image_route_needs_a_token(client):
    response = client.get("/api/frames/missing/image")
    assert response.status_code == 401
    assert response.json()["code"] == UNAUTHENTICATED


def test_the_route_is_in_the_contract_and_the_permission_matrix():
    """The cascade a new route owes: its contract row, its payload field and its role-matrix row."""
    contract = (ROOT / "docs" / "spec" / "api-contract-en.md").read_text(encoding="utf-8")
    matrix = (ROOT / "tests" / "api" / "test_permission_matrix.py").read_text(encoding="utf-8")
    assert "| GET | `/api/frames/{frame_id}/image` |" in contract
    assert '"image_url": "/api/frames/20261103T193012-0042/image",' in contract
    assert '("GET", "/api/frames/{frame_id}/image", ALL_ROLES)' in matrix


def test_login_sets_a_cookie_that_safe_gets_accept_and_writes_do_not(client):
    """A page's <img> cannot send the header; the cookie carries the token for GET only."""
    login = client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
    assert login.json()["code"] == 0
    cookie = login.headers["set-cookie"]
    assert "av_token=" in cookie
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower().replace(" ", "")
    token = login.json()["data"]["token"]
    frame = capture_frame(client, token)

    # No Authorization header: the browser's cookie alone serves the picture.
    response = client.get(frame["image_url"], headers={})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/jpeg"

    # A state-changing request must not be satisfiable by the cookie alone.
    write = client.post("/api/capture/sessions", headers={}, json={})
    assert write.status_code == 401
