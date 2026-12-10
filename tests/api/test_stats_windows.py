"""Every statistics route counts over one window (ADR 0014), not a rolling one.

The P3-02 audit found species, quality and corrections counting a rolling `now - days * 24h` while
trend counted the last local calendar days. Two cards labelled "近 7 日" then disagreed: a frame on
the seventh previous local day was in quality but not in trend. This test freezes the clock and puts
frames on both sides of the window, so a route still using the rolling window answers differently.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from app import timebase
from app.config import get_settings
from app.db import Base, engine_from_dsn
from app.models import DetectObject, DetectTask, MediaAsset, SpeciesDict, SysUser
from app.security import hash_password
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

SHANGHAI = ZoneInfo("Asia/Shanghai")
#: 10:00 on 21 November local. `recent_days(7)` is 15-21 November; the old rolling window started
#: seven times 24 hours earlier, at 10:00 on 14 November local.
NOW_LOCAL = datetime(2026, 11, 21, 10, 0, 0, tzinfo=SHANGHAI)
#: The window's first local day and the day after its last one, both at local midnight.
WINDOW_START = datetime(2026, 11, 15, 0, 0, 0, tzinfo=SHANGHAI)
AFTER_WINDOW = datetime(2026, 11, 22, 0, 0, 0, tzinfo=SHANGHAI)
#: Noon on the seventh previous local day: the old rolling window counted it, the local window not.
BEFORE_WINDOW = datetime(2026, 11, 14, 12, 0, 0, tzinfo=SHANGHAI)
#: Two frames inside the window, one at noon and one an hour later.
INSIDE = datetime(2026, 11, 16, 12, 0, 0, tzinfo=SHANGHAI)


def utc(moment: datetime) -> datetime:
    """The naive UTC a `captured_at` or `created_at` column stores."""
    return moment.astimezone(UTC).replace(tzinfo=None)


@contextmanager
def _client(tmp_path, monkeypatch):
    """The app on a temporary SQLite database, with the clock frozen at NOW_LOCAL."""
    dsn = f"sqlite:///{(tmp_path / 'stats-window.db').as_posix()}"
    monkeypatch.setenv("DB_DSN", dsn)
    monkeypatch.setenv("AV_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AV_WORKER_ENABLED", "0")
    monkeypatch.setenv("AV_TIMEZONE", "Asia/Shanghai")
    get_settings.cache_clear()
    monkeypatch.setattr(timebase, "now", lambda: NOW_LOCAL)
    monkeypatch.setattr(timebase, "now_utc", lambda: utc(NOW_LOCAL))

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
        session.add(SpeciesDict(class_code="holothurian", cn_name="海参", category=1))
        session.commit()

    # The capture routes accept only the local machine (FR-M1-02, P3-20), so this client says
    # where it is instead of relying on the test runner's default address.
    with TestClient(app, client=("127.0.0.1", 50000)) as test_client:
        yield test_client
    get_settings.cache_clear()


@pytest.fixture
def client(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as test_client:
        yield test_client


def sign_in(client: TestClient) -> str:
    body = client.post(
        "/api/auth/login", json={"username": "admin", "password": "password123"}
    ).json()
    assert body["code"] == 0, body
    return body["data"]["token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def seed_rows(client: TestClient) -> None:
    """Five frames around the window, one box each.

    BEFORE_WINDOW sits at noon on the seventh previous local day - inside the old rolling window,
    outside the local one. AFTER_WINDOW is the start of the day after tomorrow, inside the old
    window's missing upper bound, outside both. WINDOW_START is the window's own first instant and
    must be included; the two INSIDE frames are the rest of the window. Only those three frames and
    their three boxes may be counted by the repaired routes.
    """
    with client.app.state.session_factory() as session:
        task = DetectTask(task_code="DT261121-0001", task_type=2, asset_count=5)
        session.add(task)
        session.flush()
        rows = [
            (BEFORE_WINDOW, 3, 1),  # rejected box, rejected frame: outside the window
            (WINDOW_START, 0, 0),  # pending box, passed frame: the inclusive first instant
            (INSIDE, 2, 0),  # modified box, passed frame: inside
            (INSIDE + timedelta(hours=1), 3, 0),  # rejected box, passed frame: inside
            (AFTER_WINDOW, 2, 1),  # modified box, rejected frame: outside
        ]
        for index, (moment, review_status, quality_flag) in enumerate(rows):
            frame_id = f"{moment:%Y%m%dT%H%M%S}-{index:04d}"
            asset = MediaAsset(
                frame_id=frame_id,
                session_id="s-window",
                point_code="A3",
                file_path=f"frames/A3/{frame_id}.jpg",
                file_size=1024,
                file_hash=f"{index:064d}",
                captured_at=utc(moment),
                width=640,
                height=480,
                quality_score=80,
                quality_flag=quality_flag,
                is_retake=quality_flag,
            )
            session.add(asset)
            session.flush()
            session.add(
                DetectObject(
                    task_id=task.task_id,
                    asset_id=asset.asset_id,
                    frame_id=frame_id,
                    class_code="holothurian",
                    confidence=0.9,
                    x=0.1,
                    y=0.1,
                    w=0.2,
                    h=0.2,
                    is_manual=0,
                    review_status=review_status,
                    created_at=utc(moment),
                )
            )
        session.commit()


def get_data(client: TestClient, token: str, path: str) -> dict:
    body = client.get(path, headers=auth(token)).json()
    assert body["code"] == 0, body
    return body["data"]


def test_all_four_stats_routes_count_the_same_local_day_window(client):
    """Only the three INSIDE frames are in the window; every route must see exactly those."""
    seed_rows(client)
    token = sign_in(client)

    trend = get_data(client, token, "/api/stats/trend?days=7")
    quality = get_data(client, token, "/api/stats/quality?days=7")
    raw = get_data(client, token, "/api/stats/species?basis=raw&days=7")
    reviewed = get_data(client, token, "/api/stats/species?basis=reviewed&days=7")
    corrections = get_data(client, token, "/api/stats/corrections?days=7")

    trend_frames = sum(item["frames"] for item in trend["items"])
    assert trend_frames == 3, f"trend counted {trend['items']}"
    # The old rolling window counted the 7th-previous-day frame and the frame at tomorrow's local
    # midnight, so quality answered 5 here while trend answered 3. The cards must agree.
    assert quality["total"] == trend_frames, quality
    assert quality["rejected"] == 0, "both rejected frames are outside the window"
    # species joins boxes to frames, so the three in-window frames carry three in-window boxes.
    assert raw["total"] == 3, raw
    assert reviewed["total"] == 2, "the rejected in-window box is not on the reviewed basis"
    # corrections counts boxes by created_at over the same bounds: one rejected, one modified.
    assert corrections["rejected"] == 1, corrections
    assert corrections["modified"] == 1, corrections
    assert corrections["added"] == 0, corrections
    assert corrections["total"] == 2, corrections
    for route in (trend, quality, raw, reviewed, corrections):
        assert route["days"] == 7, "every route echoes the days it counted"


ROOT = Path(__file__).resolve().parent.parent.parent


def seed_site_rows(client: TestClient) -> None:
    """Two sites across the window, one box each, plus a rejected box and an out-of-window frame.

    A3: two boxes on 16 November and one on 20 November, plus a rejected box on 18 November that
    only the raw basis sees. B1: one box on 16 November, and one frame before the window that no
    basis may count. The sites route must report exactly this and nothing else.
    """
    day_18 = WINDOW_START + timedelta(days=3)
    day_20 = WINDOW_START + timedelta(days=5)
    rows = [
        ("A3", INSIDE, 0),
        ("A3", INSIDE + timedelta(minutes=5), 0),
        ("A3", day_20 + timedelta(hours=9), 0),
        ("A3", day_18 + timedelta(hours=9), 3),
        ("B1", INSIDE, 0),
        ("B1", BEFORE_WINDOW, 0),
    ]
    with client.app.state.session_factory() as session:
        task = DetectTask(task_code="DT261121-0002", task_type=2, asset_count=len(rows))
        session.add(task)
        session.flush()
        for index, (site, moment, review_status) in enumerate(rows):
            frame_id = f"{moment:%Y%m%dT%H%M%S}-{index:04d}"
            asset = MediaAsset(
                frame_id=frame_id,
                session_id="s-sites",
                point_code=site,
                file_path=f"frames/{site}/{frame_id}.jpg",
                file_size=1024,
                file_hash=f"{index + 100:064d}",
                captured_at=utc(moment),
                width=640,
                height=480,
                quality_score=80,
                quality_flag=0,
                is_retake=0,
            )
            session.add(asset)
            session.flush()
            session.add(
                DetectObject(
                    task_id=task.task_id,
                    asset_id=asset.asset_id,
                    frame_id=frame_id,
                    class_code="holothurian",
                    confidence=0.9,
                    x=0.1,
                    y=0.1,
                    w=0.2,
                    h=0.2,
                    is_manual=0,
                    review_status=review_status,
                    created_at=utc(moment),
                )
            )
        session.commit()


def site_cells(payload: dict) -> dict[tuple[str, str], int]:
    return {(cell["point_code"], cell["date"]): cell["count"] for cell in payload["matrix"]}


def test_site_distribution_is_one_matrix_and_one_ranking(client):
    """AC-20: the ranking is the row sum of the heat map, over the dashboard's window and basis."""
    seed_site_rows(client)
    token = sign_in(client)
    reviewed = get_data(client, token, "/api/stats/sites?basis=reviewed&days=7")
    raw = get_data(client, token, "/api/stats/sites?basis=raw&days=7")

    assert reviewed["basis"] == "reviewed" and reviewed["days"] == 7
    assert reviewed["dates"] == [f"2026-11-{day:02d}" for day in range(15, 22)]
    # The ranking is dense-first, and the number beside a site is its total.
    assert [(row["point_code"], row["count"]) for row in reviewed["sites"]] == [
        ("A3", 3),
        ("B1", 1),
    ]
    assert [(row["point_code"], row["count"]) for row in raw["sites"]] == [
        ("A3", 4),
        ("B1", 1),
    ]
    assert reviewed["total"] == 4
    assert raw["total"] == 5, "the rejected box belongs to the raw basis only"

    # The hand-built fixture, cell by cell. The 18 November cell exists only on the raw basis; the
    # frame before the window and the frame after it appear in no cell on either basis.
    assert site_cells(reviewed) == {
        ("A3", "2026-11-16"): 2,
        ("A3", "2026-11-20"): 1,
        ("B1", "2026-11-16"): 1,
    }
    assert site_cells(raw) == {
        ("A3", "2026-11-16"): 2,
        ("A3", "2026-11-18"): 1,
        ("A3", "2026-11-20"): 1,
        ("B1", "2026-11-16"): 1,
    }

    for payload in (reviewed, raw):
        for rank, row in enumerate(payload["sites"]):
            cells = [
                cell["count"]
                for cell in payload["matrix"]
                if cell["point_code"] == row["point_code"]
            ]
            assert sum(cells) == row["count"], f"{row['point_code']}: heat map {cells} != ranking"
            if rank:
                assert payload["sites"][rank - 1]["count"] >= row["count"], (
                    "the ranking is not dense-first"
                )
    assert sum(row["share"] for row in raw["sites"]) == pytest.approx(1.0)


def test_a_window_with_no_frames_answers_an_empty_payload(client):
    """FR-M5-02's business rule: no data is an empty payload, not a chart with nothing in it."""
    token = sign_in(client)
    empty = get_data(client, token, "/api/stats/sites?days=1")
    assert empty["total"] == 0
    assert empty["sites"] == []
    assert empty["matrix"] == []
    assert empty["dates"] == ["2026-11-21"]


def test_the_sites_route_is_in_the_contract_and_the_role_matrix():
    """The cascade a new route owes: its contract row and its row in the permission matrix."""
    contract = (ROOT / "docs" / "spec" / "api-contract-en.md").read_text(encoding="utf-8")
    matrix = (ROOT / "tests" / "api" / "test_permission_matrix.py").read_text(encoding="utf-8")
    assert "| GET | `/api/stats/sites` |" in contract
    assert '("GET", "/api/stats/sites", ALL_ROLES)' in matrix
