"""Scheduled capture: N batches, a failed batch, and a restart that resumes (P3-13, FR-M2-02, AC-06).

The schedule is exercised without a camera or a real clock: a fake source stands in for the device and
a fake clock records every wait the loop asks for, so the interval is asserted rather than slept. The
failure case is the same fake, refusing to open - the sentence a missing USB camera really produces.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from app.config import Settings, get_settings
from app.db import Base, engine_from_dsn
from app.models import SysLog, SysMessage, SysParam
from app.schedule import DONE, STATE_KEY, Scheduler, read_state
from app.vision.capture import CaptureError, ExposureLock
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

#: The SRS minimum interval (FR-M2-02). The tests use it so the number under test is a legal plan.
INTERVAL = 10
DATE = datetime(2026, 11, 29, 9, 0, 0, tzinfo=UTC)


@pytest.fixture
def session_factory(tmp_path):
    engine = engine_from_dsn(f"sqlite:///{(tmp_path / 'schedule.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


def sharp_image(seed: int = 7) -> np.ndarray:
    """High-frequency noise: a sharp frame, so the quality gate is not what a test measures."""
    rng = np.random.default_rng(seed)
    return rng.integers(60, 200, size=(120, 160, 3), dtype=np.uint8)


class FakeSource:
    """A device that either returns one frame or refuses to open, like an unplugged USB camera."""

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.opened = False
        self.closed = False

    def open(self) -> None:
        if self.fail:
            raise CaptureError(
                "摄像头 9 不可用（已尝试 dshow, msmf, default）。请检查 USB 连接后重试"
            )
        self.opened = True

    def lock_exposure(self) -> ExposureLock:
        return ExposureLock(locked=True, exposure_raw=-6.0, gain_raw=0.0, brightness_spread=0.0)

    def read(self) -> np.ndarray:
        return sharp_image()

    def close(self) -> None:
        self.closed = True


class FakeClock:
    """An injected wall clock: `sleep` moves it forward instead of blocking."""

    def __init__(self, start: datetime):
        self.moment = start
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self.moment

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(float(round(seconds, 3)))
        self.moment += timedelta(seconds=seconds)


def plan(tmp_path: Path, **overrides) -> Settings:
    values = {
        "data_dir": str(tmp_path / "data"),
        "schedule_enabled": True,
        "schedule_interval_minutes": INTERVAL,
        "schedule_count": 6,
        "schedule_frames": 1,
        "schedule_site": "A3",
    }
    values.update(overrides)
    return Settings(**values)


def build(session_factory, settings, clock, fails_at: int | None = None):
    """A scheduler whose n-th firing (1-based) meets a device that cannot open."""
    calls = {"n": 0}

    def source_factory():
        calls["n"] += 1
        return FakeSource(fail=calls["n"] == fails_at)

    return Scheduler(
        session_factory,
        settings=settings,
        source_factory=source_factory,
        clock=clock.now,
        sleep=clock.sleep,
    )


def run_to_completion(scheduler: Scheduler, clock: FakeClock, guard: int = 100) -> None:
    """Drive `tick()` as the thread would, but with the clock advanced by the wait it asked for."""
    for _ in range(guard):
        wait = scheduler.tick()
        if wait is None:
            return
        clock.sleep(wait)
    raise AssertionError("the schedule did not finish")


def manifests(tmp_path: Path) -> list[Path]:
    return sorted((tmp_path / "data").glob("frames/A3/*/*/manifest.json"))


def log_count(factory, action: str) -> int:
    with factory() as session:
        return session.scalar(select(func.count(SysLog.log_id)).where(SysLog.action == action)) or 0


def failure_reason(factory) -> str:
    with factory() as session:
        row = session.scalar(
            select(SysLog).where(SysLog.action == "batch_failed").order_by(SysLog.log_id.desc())
        )
    return "" if row is None else row.after_value or ""


def test_six_firings_produce_six_batches_at_the_interval(session_factory, tmp_path):
    """AC-06's first sentence: a plan of N captures produces exactly N batches, M minutes apart."""
    clock = FakeClock(DATE)
    scheduler = build(session_factory, plan(tmp_path), clock)

    run_to_completion(scheduler, clock)

    batches = manifests(tmp_path)
    assert len(batches) == 6, "one batch per firing"
    for manifest in batches:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        assert payload["frame_count"] == 1
        assert payload["site"] == "A3"

    # The first firing is the plan's start; the five after it wait exactly the interval, and the
    # clock was advanced by the loop itself, so this asserts the spacing rather than a sleep.
    assert clock.sleeps == [INTERVAL * 60.0] * 5
    state = read_state(session_factory)
    assert state is not None
    with session_factory() as session:
        carrier = session.scalar(select(SysParam).where(SysParam.param_key == STATE_KEY))
    assert carrier is not None, "progress lives in sys_param, not a table of its own"
    assert (state.index, state.state) == (6, DONE)
    assert state.last_fired_at == (DATE + timedelta(minutes=50)).isoformat()

    assert log_count(session_factory, "batch") == 6
    assert log_count(session_factory, "schedule_done") == 1
    assert scheduler.tick() is None
    assert len(manifests(tmp_path)) == 6, "a finished schedule fires nothing more"


def test_a_batch_of_several_frames_is_one_batch(session_factory, tmp_path):
    """Each firing is one batch whatever its frame count; the count is the planned one."""
    clock = FakeClock(DATE)
    scheduler = build(session_factory, plan(tmp_path, schedule_count=2, schedule_frames=3), clock)

    run_to_completion(scheduler, clock)

    batches = manifests(tmp_path)
    assert len(batches) == 2
    counts = [
        json.loads(manifest.read_text(encoding="utf-8"))["frame_count"] for manifest in batches
    ]
    assert counts == [3, 3]


def test_an_unavailable_device_fails_that_batch_with_its_reason_and_the_schedule_goes_on(
    session_factory, tmp_path
):
    """AC-06's second sentence: the failed run is marked with a reason and the plan continues."""
    clock = FakeClock(DATE)
    scheduler = build(session_factory, plan(tmp_path, schedule_count=3), clock, fails_at=2)

    run_to_completion(scheduler, clock)

    assert len(manifests(tmp_path)) == 2, "the two batches before the device was gone are kept"
    state = read_state(session_factory)
    assert state is not None
    assert (state.index, state.state) == (3, DONE), "the failed firing consumes its own slot"

    assert log_count(session_factory, "batch") == 2
    assert log_count(session_factory, "batch_failed") == 1
    reason = failure_reason(session_factory)
    assert "不可用" in reason
    assert json.loads(reason)["batch"] == 2

    with session_factory() as session:
        message = session.scalar(select(SysMessage).where(SysMessage.msg_type == "capture_failed"))
    assert message is not None, "the operator is told through the channel that already exists"
    assert "不可用" in (message.content or "")
    assert message.ref_type == "capture_schedule"


def test_a_restart_resumes_at_the_next_firing_and_never_exceeds_the_count(
    session_factory, tmp_path
):
    """A restart mid-plan continues the counter and the clock; it neither restarts nor overshoots."""
    clock = FakeClock(DATE)
    settings = plan(tmp_path)
    first = build(session_factory, settings, clock)

    assert first.tick() == INTERVAL * 60.0
    clock.sleep(INTERVAL * 60.0)
    assert first.tick() == INTERVAL * 60.0
    assert read_state(session_factory).index == 2
    assert len(manifests(tmp_path)) == 2

    # The process dies five minutes after the second firing and comes back with the same plan.
    clock.sleep(5 * 60)
    second = build(session_factory, settings, clock)
    run_to_completion(second, clock)

    assert len(manifests(tmp_path)) == 6, (
        "the resumed plan produced the remaining four, not six more"
    )
    # The first wait after the restart is the rest of the interval (five of ten minutes), then the
    # full ones: the plan's due time survived, so it did not wait a full interval or start over.
    assert clock.sleeps[2:] == [300.0, 600.0, 600.0, 600.0]
    state = read_state(session_factory)
    assert state is not None
    assert (state.index, state.state) == (6, DONE)
    assert log_count(session_factory, "batch") == 6
    assert log_count(session_factory, "schedule_done") == 1


def test_a_changed_plan_is_not_resumed_as_the_old_one(session_factory, tmp_path):
    """A new count or interval is a new plan (FR-M2-02's input), so its own count starts at zero."""
    clock = FakeClock(DATE)
    first = build(session_factory, plan(tmp_path, schedule_count=3), clock)
    run_to_completion(first, clock)
    assert len(manifests(tmp_path)) == 3

    clock.moment += timedelta(hours=1)
    second = build(session_factory, plan(tmp_path, schedule_count=2), clock)
    run_to_completion(second, clock)

    assert len(manifests(tmp_path)) == 5
    state = read_state(session_factory)
    assert state is not None
    assert (state.index, state.state) == (2, DONE)


def test_settings_off_means_no_thread_and_no_rows(tmp_path, monkeypatch):
    """The default is off: a fresh clone and the whole suite start no timer and write nothing."""
    monkeypatch.setenv("DB_DSN", f"sqlite:///{(tmp_path / 'app.db').as_posix()}")
    monkeypatch.setenv("AV_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AV_WORKER_ENABLED", "0")
    monkeypatch.setenv("AV_SCHEDULE_ENABLED", "0")
    get_settings.cache_clear()
    try:
        from app.main import create_app
        from fastapi.testclient import TestClient

        app = create_app()
        Base.metadata.create_all(app.state.engine)
        assert app.state.schedule_enabled is False
        with TestClient(app) as client:
            assert client.get("/api/health").json()["code"] == 0
            assert getattr(app.state, "scheduler", None) is None

        with app.state.session_factory() as session:
            assert session.scalar(select(func.count(SysParam.param_id))) == 0
            assert session.scalar(select(func.count(SysLog.log_id))) == 0
    finally:
        get_settings.cache_clear()


def test_the_lifespan_starts_and_stops_the_scheduler_when_enabled(tmp_path, monkeypatch):
    """The deployment's switch is what the lifespan reads, and shutdown stops the thread."""
    monkeypatch.setenv("DB_DSN", f"sqlite:///{(tmp_path / 'app.db').as_posix()}")
    monkeypatch.setenv("AV_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AV_WORKER_ENABLED", "0")
    monkeypatch.setenv("AV_SCHEDULE_ENABLED", "1")
    get_settings.cache_clear()

    from app import main as main_module
    from app.main import create_app
    from fastapi.testclient import TestClient

    started: list[str] = []

    class StubScheduler:
        def __init__(self, _session_factory):
            started.append("init")

        def start(self) -> None:
            started.append("start")

        def stop(self) -> None:
            started.append("stop")

    # No camera is opened here: the wiring, not a capture, is what this asserts.
    monkeypatch.setattr(main_module, "Scheduler", StubScheduler)
    try:
        app = create_app()
        Base.metadata.create_all(app.state.engine)
        assert app.state.schedule_enabled is True
        with TestClient(app) as client:
            assert client.get("/api/health").json()["code"] == 0
            assert isinstance(getattr(app.state, "scheduler", None), StubScheduler)
        assert started == ["init", "start", "stop"]
    finally:
        get_settings.cache_clear()


def test_stop_ends_the_thread_promptly(session_factory, tmp_path):
    """`stop()` wakes the wait, so shutdown is not delayed by the interval (ten minutes here)."""
    settings = plan(tmp_path, schedule_count=100)
    scheduler = Scheduler(
        session_factory,
        settings=settings,
        source_factory=lambda: FakeSource(),
    )
    scheduler.start()
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            state = read_state(session_factory)
            if state is not None and state.index == 1:
                break
            time.sleep(0.01)
        else:
            raise AssertionError("the schedule never fired its first batch")

        started = time.monotonic()
        scheduler.stop()
        assert time.monotonic() - started < 2, "stop blocked for the interval instead of waking"
    finally:
        scheduler.stop()
    assert scheduler.alive is False
