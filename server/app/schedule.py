"""Scheduled capture: one batch every M minutes, N times, surviving a restart (P3-13).

FR-M2-02 asks the system to capture on a fixed interval, register batch by batch, stop at the count
and resume after a restart (AC-06). The batch is the capture module's own `CaptureSession` - the
same files, scores and manifest the command line writes - so a scheduled capture and a manual one
cannot drift; this module is only the clock and the bookkeeping around it.

**No table.** The plan needs a progress counter, the last firing and a completion flag. `sys_param` is
already a mutable key/value store that the parameters page deliberately ignores for keys it does not
know (`_current` in `app/routers/system.py` skips them), so the schedule owns one row under
`capture_schedule`. A table would move "fourteen tables" through the data model, the health text,
`EXPECTED_COLUMNS` and the contract, and none of that is this task.

The clock and the sleep are injected. `tick()` is the whole behaviour: it says how long to wait
before the next firing, or None when the schedule is finished. A test drives `tick()` with a fake
clock and asserts the interval without sleeping in real time; the thread exists only to call the same
`tick()` in the running process, and the stop event is what wakes it.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app import timebase
from app.config import Settings, get_settings
from app.models import SysLog, SysParam
from app.notify import LEVEL_WARN, notify
from app.params import effective
from app.vision.capture import (
    CameraSource,
    CaptureSession,
    FrameRecord,
    camera_from_settings,
    default_session_id,
)

log = logging.getLogger("aquavision.schedule")

#: The `sys_param` key that carries the plan. One schedule exists per deployment, so one row.
STATE_KEY = "capture_schedule"

#: `ScheduleState.state` values. A schedule that finished stays finished across a restart: a restart
#: must not extend a plan past its count.
RUNNING = "running"
DONE = "done"

#: Wait used after an unexpected error, so a broken tick cannot spin the thread.
ERROR_PAUSE_SECONDS = 1.0


@dataclass(frozen=True)
class ScheduleState:
    """What has to survive a restart: which plan this is, how far it got, when it last fired."""

    signature: str
    index: int
    last_fired_at: str | None
    state: str

    def as_dict(self) -> dict[str, object]:
        return {
            "signature": self.signature,
            "index": self.index,
            "last_fired_at": self.last_fired_at,
            "state": self.state,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScheduleState:
        signature = str(data["signature"])
        index = int(data["index"])
        state = str(data.get("state", RUNNING))
        last = data.get("last_fired_at")
        if index < 0 or state not in (RUNNING, DONE):
            raise ValueError(f"not a capture schedule row: {data!r}")
        return cls(signature, index, None if last is None else str(last), state)


def plan_signature(site: str, count: int, interval_minutes: int, frames: int) -> str:
    """Name the plan this deployment describes, so a changed plan is not resumed as the old one.

    A restart must continue the plan that was running. A *different* count, interval, site or frame
    count is a different plan (FR-M2-02's input), so it starts from zero instead of pretending the
    old progress belongs to it.
    """
    return f"{site}/{count}/{interval_minutes}/{frames}"


def read_state(session_factory: sessionmaker) -> ScheduleState | None:
    """The stored plan, or None when there is none. A corrupt row is reported and treated as absent."""
    with session_factory() as session:
        row = session.scalar(select(SysParam).where(SysParam.param_key == STATE_KEY))
    if row is None:
        return None
    try:
        return ScheduleState.from_dict(json.loads(row.param_value))
    except (TypeError, ValueError):
        log.warning("%s is not a readable schedule row; starting a new plan", STATE_KEY)
        return None


def write_state(session_factory: sessionmaker, state: ScheduleState) -> None:
    """Store the progress in place. The row is written after every firing, before the next wait."""
    payload = json.dumps(state.as_dict(), ensure_ascii=False, sort_keys=True)
    with session_factory() as session:
        row = session.scalar(select(SysParam).where(SysParam.param_key == STATE_KEY))
        if row is None:
            session.add(
                SysParam(
                    param_key=STATE_KEY,
                    param_value=payload,
                    value_type="str",
                    remark="scheduled capture progress (P3-13)",
                )
            )
        else:
            row.param_value = payload
            row.value_type = "str"
            row.updated_at = datetime.now(UTC).replace(tzinfo=None)
        session.commit()


class Scheduler:
    """The capture schedule: a thread that calls `tick()` and waits for the interval it names.

    Every firing creates one batch through `CaptureSession` and one `sys_log` row; a device that
    cannot open marks that batch failed with its own reason, sends the operator a `capture_failed`
    message through `notify`, and the next firing still happens. A failed batch counts as one of the
    N, because the plan is a number of firings, not a number of successes (AC-06).
    """

    def __init__(
        self,
        session_factory: sessionmaker,
        settings: Settings | None = None,
        source_factory: Callable[[], Any] | None = None,
        clock: Callable[[], datetime] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings or get_settings()
        self._site = self._settings.schedule_site
        self._count = int(self._settings.schedule_count)
        self._interval_minutes = int(self._settings.schedule_interval_minutes)
        self._frames = int(self._settings.schedule_frames)
        self._signature = plan_signature(
            self._site, self._count, self._interval_minutes, self._frames
        )
        self._source_factory = source_factory or self._camera_source
        self._clock = clock or (lambda: datetime.now(UTC))
        self._sleep = sleep
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # --- process surface -------------------------------------------------------------------------

    def start(self) -> None:
        """Start the ticking thread. A finished schedule exits on its first tick, writing nothing."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="capture-schedule", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Wake the thread and wait for it, so a shutdown does not leave a capture half-written."""
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=5)

    @property
    def alive(self) -> bool:
        """Whether the thread is still running; false before `start` and after `stop`."""
        return self._thread is not None and self._thread.is_alive()

    # --- the behaviour tests drive ---------------------------------------------------------------

    def tick(self) -> float | None:
        """Fire the batch that is due now and return the wait until the next one.

        None means the schedule is finished, stopped, or was never due to start. The method is the
        whole state machine, so a test can advance an injected clock by exactly the interval and
        assert the spacing without a real sleep.
        """
        if self._stop.is_set():
            return None

        state = read_state(self._session_factory)
        if state is None or state.signature != self._signature:
            state = ScheduleState(self._signature, 0, None, RUNNING)

        if state.state == DONE:
            return None
        if state.index >= self._count:
            self._finish(state)
            return None

        now = self._clock()
        due = self._due_at(state)
        if due is not None and now < due:
            return (due - now).total_seconds()

        state = self._fire(state, now)
        if state.state == DONE:
            return None
        due = self._due_at(state)
        return None if due is None else max(0.0, (due - now).total_seconds())

    # --- internals -------------------------------------------------------------------------------

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                wait = self.tick()
            except Exception:  # noqa: BLE001 - one bad firing must not kill the schedule
                log.exception("capture schedule tick failed")
                wait = ERROR_PAUSE_SECONDS
            if wait is None:
                return
            self._wait(wait)

    def _wait(self, seconds: float) -> None:
        seconds = max(0.0, seconds)
        if self._sleep is not None:
            self._sleep(seconds)
        elif seconds:
            self._stop.wait(seconds)

    def _due_at(self, state: ScheduleState) -> datetime | None:
        """When the next batch is due; None means "now", which is the plan's start time."""
        if state.last_fired_at is None:
            return None
        last = datetime.fromisoformat(state.last_fired_at)
        if last.tzinfo is None:
            last = last.replace(tzinfo=UTC)
        return last + timedelta(minutes=self._interval_minutes)

    def _fire(self, state: ScheduleState, now: datetime) -> ScheduleState:
        """One firing: one capture batch, one progress write, and the state the next tick reads."""
        index = state.index + 1
        try:
            session, records = self._capture(index)
        except Exception as exc:  # noqa: BLE001 - the reason belongs on the batch record
            self._record_failure(index, str(exc) or type(exc).__name__)
        else:
            self._record_batch(index, session, records)
            log.info("scheduled batch %d/%d stored: %s", index, self._count, session.session_id)

        finished = index >= self._count
        next_state = ScheduleState(
            signature=self._signature,
            index=index,
            last_fired_at=now.isoformat(),
            state=DONE if finished else RUNNING,
        )
        write_state(self._session_factory, next_state)
        if finished:
            self._log("schedule_done", self._signature, {"count": index, "state": DONE})
        return next_state

    def _capture(self, index: int) -> tuple[CaptureSession, list[FrameRecord]]:
        """Run the capture module's own pipeline once: open, lock, grab, score, write the manifest."""
        source = self._source_factory()
        source.open()
        try:
            source.lock_exposure()
            session = CaptureSession(
                source,
                root=Path(self._settings.data_dir) / "frames",
                site=self._site,
                # One session per batch, named for the plan and the batch ordinal: `default_session_id`
                # alone is second-precision, so two firings landing in the same second - a restart, or
                # a new plan with a smaller count - would write into the same directory.
                session_id=(
                    f"{default_session_id(self._site, timebase.now())}-{self._count}-{index:04d}"
                ),
                # The same deployment quality the live feed and the rig verdict use (P0).
                jpeg_quality=self._settings.frame_jpeg_quality,
            )
            return session, [session.grab() for _ in range(self._frames)]
        finally:
            source.close()

    def _camera_source(self) -> CameraSource:
        """The device index in force, read per firing like every other operator parameter (ADR 0015).

        The geometry and exposure are the deployment's, through the one helper every path shares.
        """
        return camera_from_settings(
            self._settings,
            effective(self._session_factory, "camera_index", self._settings),
        )

    def _record_batch(
        self, index: int, session: CaptureSession, records: list[FrameRecord]
    ) -> None:
        after: dict[str, object] = {
            "batch": index,
            "frames": len(records),
            "scores": [record.quality.score for record in records],
            "path": f"frames/{session.directory.relative_to(session.root).as_posix()}",
        }
        self._log("batch", session.session_id, after)

    def _record_failure(self, index: int, reason: str) -> None:
        """Mark the batch failed where the operator already looks: the audit trail and the messages."""
        log.warning("scheduled batch %d/%d failed: %s", index, self._count, reason)
        self._log("batch_failed", self._signature, {"batch": index, "error": reason})
        notify(
            self._session_factory,
            msg_type="capture_failed",
            level=LEVEL_WARN,
            title=f"定时采集第 {index} 批失败",
            content=reason,
            ref_type="capture_schedule",
            ref_id=self._signature,
        )

    def _log(self, action: str, target_id: str, after: dict[str, object]) -> None:
        with self._session_factory() as session:
            session.add(
                SysLog(
                    user_id=None,
                    module="capture",
                    action=action,
                    target_type="capture_session" if action == "batch" else "capture_schedule",
                    target_id=target_id,
                    after_value=json.dumps(after, ensure_ascii=False),
                )
            )
            session.commit()

    def _finish(self, state: ScheduleState) -> None:
        """A row from an interrupted write that is already at the count: record completion once."""
        if state.state != DONE:
            write_state(
                self._session_factory,
                ScheduleState(self._signature, self._count, state.last_fired_at, DONE),
            )
            self._log("schedule_done", self._signature, {"count": self._count, "state": DONE})
