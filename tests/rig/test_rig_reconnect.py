"""The rig link across a device that disappears and comes back (P3-24).

`tests/rig/test_rig_link.py` proves the §9 matrix on a link that stays open. This file is the other case:
the board is unplugged, the read or write fails, and the link reopens the *same port* without a server
restart - saying it is in a gap while it does, then starting a fresh conversation when the port returns.

Nothing here needs the bench. A connection is a stand-in, the factory hands out a new one per open
attempt, and the reconnect interval is injected so a test asserts it instead of waiting it out. The
fake clock is the one public seam `RigLink(retry_wait=...)`; everything else is the real thread and the
real state machine.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from app.rig import protocol
from app.rig.link import LinkState, RigLink

#: The interval handed to every test: far longer than any test run, so a link that really waited would
#: hang the suite rather than pass it. The assertion is on the value, never on elapsed time.
RETRY = 30.0


class FakePort:
    """One connection's stand-in: scripted reads, a write log, and the input flush.

    `reads` holds the next answers - a `bytes` line, or an exception to raise - in order. When the script
    is empty, `readline` behaves like a serial port with nothing to say: it waits briefly and answers
    `b""`. `reset_input_buffer` clears whatever the script still holds, which is what a real reopen does
    to the bytes the previous session left behind.
    """

    def __init__(self, reads: list[bytes | BaseException] | None = None) -> None:
        self.reads: list[bytes | BaseException] = list(reads or [])
        self.written: list[str] = []
        self.closed = False
        self.fail_writes = False
        self.flushes = 0

    def readline(self) -> bytes:
        if not self.reads:
            time.sleep(0.01)
            return b""
        item = self.reads.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def write(self, data: bytes) -> int:
        if self.fail_writes or self.closed:
            raise OSError("the port is gone")
        self.written.append(data.decode("ascii"))
        return len(data)

    def close(self) -> None:
        self.closed = True

    def reset_input_buffer(self) -> None:
        self.flushes += 1
        self.reads.clear()


class Factory:
    """`open_transport`, handing out the next scripted connection on every attempt.

    An item that is an exception is raised instead: that is the "port is not there" attempt, and it is
    how a test keeps the retry loop from opening a port that was never plugged in.
    """

    def __init__(self, items: list[FakePort | BaseException] | None = None) -> None:
        self.items: list[FakePort | BaseException] = list(items or [])
        self.attempts = 0

    def __call__(self) -> FakePort:
        self.attempts += 1
        if not self.items:
            raise OSError("no such device")
        item = self.items.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


class Recorder:
    """The `on_event` callback, thread-safe because the reader thread calls it."""

    def __init__(self) -> None:
        self.names: list[str] = []
        self._lock = threading.Lock()

    def __call__(self, event: protocol.RigEvent) -> None:
        with self._lock:
            self.names.append(event.name)

    def seen(self) -> list[str]:
        with self._lock:
            return list(self.names)


def wait_until(predicate, timeout: float = 2.0) -> bool:
    """Wait for a thread's effect, not for a call: the link does its work off the test's thread."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def recording_wait(waits: list[float], *, release: threading.Event | None = None):
    """A retry clock that records the interval and never sleeps it.

    It answers False - carry on - either at once or after `release` is set, so a test can observe the
    gap while the loop is parked between attempts.
    """

    def wait(seconds: float) -> bool:
        waits.append(seconds)
        if release is not None:
            release.wait(2.0)
        return False

    return wait


# Read and write failures -----------------------------------------------------------------------------


def test_a_failed_read_reopens_a_new_port_without_a_restart() -> None:
    """The task's own check: the first connection raises, the second is a fresh handle."""
    first = FakePort([OSError("device disconnected")])
    second = FakePort()
    factory = Factory([first, second])
    link = RigLink(
        factory,
        lambda _event: None,
        keepalive_seconds=5.0,
        retry_seconds=RETRY,
        retry_wait=recording_wait([]),
    )
    link.start()
    try:
        assert wait_until(lambda: link.counters.opened == 2)
        assert link.connected
        assert not link.gap
        assert factory.attempts == 2
        assert first.closed, "the handle of the failed connection was closed"
    finally:
        link.stop()


def test_a_failed_write_closes_the_handle_and_the_link_reopens() -> None:
    first = FakePort()
    second = FakePort()
    link = RigLink(
        Factory([first, second]),
        lambda _event: None,
        keepalive_seconds=0.02,
        retry_seconds=RETRY,
        retry_wait=recording_wait([]),
    )
    link.start()
    try:
        assert wait_until(lambda: link.connected)
        first.fail_writes = True
        assert wait_until(lambda: link.counters.opened == 2)
        assert first.closed
        assert link.connected
    finally:
        link.stop()


# The reconnect interval ------------------------------------------------------------------------------


def test_the_retry_interval_is_asserted_instead_of_slept() -> None:
    """The first open fails; the loop must wait one named interval before the second attempt."""
    waits: list[float] = []
    factory = Factory([OSError("no such device"), FakePort()])
    link = RigLink(
        factory,
        lambda _event: None,
        keepalive_seconds=5.0,
        retry_seconds=RETRY,
        retry_wait=recording_wait(waits),
    )
    link.start()
    try:
        assert wait_until(lambda: link.connected)
        assert waits == [RETRY]
        assert factory.attempts == 2
    finally:
        link.stop()


def test_the_interval_is_waited_after_a_link_is_lost_too() -> None:
    waits: list[float] = []
    first = FakePort([OSError("device disconnected")])
    link = RigLink(
        Factory([first, FakePort()]),
        lambda _event: None,
        keepalive_seconds=5.0,
        retry_seconds=RETRY,
        retry_wait=recording_wait(waits),
    )
    link.start()
    try:
        assert wait_until(lambda: link.counters.opened == 2)
        assert waits == [RETRY]
    finally:
        link.stop()


# The fresh conversation, the gap, and shutdown -------------------------------------------------------


def test_a_reopened_port_starts_a_fresh_conversation() -> None:
    """§11 rule 8: the old session's half-line is dropped, not completed into an event nobody sent."""
    first = FakePort([b"EVT TRIG", OSError("device disconnected")])
    second = FakePort([b"EVT STA"])
    recorder = Recorder()
    link = RigLink(
        Factory([first, second]),
        recorder,
        keepalive_seconds=5.0,
        retry_seconds=0.01,
    )
    link.start()
    try:
        assert wait_until(lambda: link.counters.opened == 2)
        assert second.flushes == 1
        assert "STA" not in recorder.seen(), "a half-line from the dead session became an event"
        second.reads.append(b"EVT PONG\n")
        assert wait_until(lambda: "PONG" in recorder.seen())
    finally:
        link.stop()


def test_the_gap_is_named_in_the_state_and_the_log(caplog) -> None:
    caplog.set_level(logging.INFO, logger="app.rig.link")
    release = threading.Event()
    waits: list[float] = []
    link = RigLink(
        Factory([FakePort([OSError("device disconnected")]), FakePort()]),
        lambda _event: None,
        keepalive_seconds=5.0,
        retry_seconds=RETRY,
        retry_wait=recording_wait(waits, release=release),
    )
    link.start()
    try:
        assert wait_until(lambda: link.gap)
        assert not link.connected
        # The gap flag is set in `_fail` before the loop records and parks on the retry clock, so this
        # is a second thread effect: wait for it rather than reading the list the instant gap turns true.
        assert wait_until(lambda: waits == [RETRY]), waits
        assert "gap" in caplog.text
        release.set()
        assert wait_until(lambda: link.connected)
        assert not link.gap
    finally:
        release.set()
        link.stop()


def test_stop_ends_the_retry_loop_without_waiting_out_the_interval() -> None:
    factory = Factory()
    link = RigLink(factory, lambda _event: None, keepalive_seconds=0.05, retry_seconds=RETRY)
    link.start()
    try:
        assert wait_until(lambda: factory.attempts >= 1)
        assert link.state is LinkState.OPENING
        started = time.monotonic()
        link.stop(timeout=2.0)
        assert time.monotonic() - started < 2.0
        assert link.state in (LinkState.STOPPING, LinkState.DOWN)
    finally:
        link.stop()


def test_a_port_that_stays_absent_does_not_raise_out_of_the_thread() -> None:
    errors: list[BaseException] = []
    previous = threading.excepthook
    threading.excepthook = lambda args: errors.append(args.exc_value)
    factory = Factory()
    link = RigLink(factory, lambda _event: None, keepalive_seconds=0.05, retry_seconds=0.01)
    link.start()
    try:
        assert wait_until(lambda: factory.attempts >= 3)
        assert link.state is LinkState.OPENING
        assert not link.connected
        assert errors == []
    finally:
        link.stop()
        threading.excepthook = previous


def test_the_capture_page_shows_which_rig_state_it_is_in() -> None:
    """The page must say it, not only the log: a bench mid-replug should not look dead."""
    page = Path(__file__).resolve().parent.parent.parent / "web" / "templates" / "capture.html"
    html = page.read_text(encoding="utf-8")
    assert 'id="rig-state"' in html
    assert '"/api/health"' in html
    assert "正在重连" in html and "已连接" in html
