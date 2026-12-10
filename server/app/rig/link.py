"""The PC end of the rig link: a small state machine around one serial port (P2-17).

The rig has its own state machine - four screens, two link states, documented in
`docs/spec/rig-state-machine-en.md` - and this is the other half of the same conversation. Its job is narrow:
hold the port open, send `CMD PING` every two seconds because the rig's liveness rule requires it, hand
every received event to a callback, and get out of the way.

The states are written out as a matrix in §9 of the same document, because the pairs nobody writes down
are exactly where a serial link misbehaves: a write attempted on a closed port, a keepalive thread
outliving its transport, two reconnect attempts racing each other. The matrix is not repeated here; §9 is
the authority for the cells, where a failure moves the link back to `OPENING`, an `OPEN` tick sends
`CMD PING`, and a parsed line is dispatched.

Two invariants follow, and the code checks both:

1. **A transport exists if and only if the state is OPEN.** A write on a closed port is an exception in
   another thread, which is how a keepalive thread kills a process.
2. **Only OPEN emits keepalives.** A retry loop that also pings is two writers on one port.

**A port that disappears is a gap, not an ending (P3-24).** A failed read or write closes the handle,
the state moves back to `OPENING` and `_run` reopens the same port after `RETRY_SECONDS`; the loop ends
only when `stop()` is called, because an absent board on a machine that is still serving pages is a
normal state. A reopened port starts a fresh conversation: its input is flushed before the first read
(§11 rule 8), so a half-line the old session left behind cannot become an event nobody sent.
`connected` and `gap` are the two facts a page or the health check needs; `state` stays the
four-value machine of §9 and its cells did not move.
"""

from __future__ import annotations

import contextlib
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol, runtime_checkable

from app.rig import protocol

log = logging.getLogger(__name__)

#: Seconds between `CMD PING` writes. The rig declares itself OFFLINE after ten seconds of silence, so
#: the contract is "at least every two", which leaves four missed beats before the panel changes.
KEEPALIVE_SECONDS = 2.0

#: Seconds to wait before trying the port again after a failure. Long enough not to spin on a cable that
#: is out, short enough that plugging it back in feels immediate. The loop never gives up while the
#: process runs: a board that stays absent is a normal state, and the retry ends only at `stop()`.
RETRY_SECONDS = 2.0


@runtime_checkable
class Transport(Protocol):
    """The part of `serial.Serial` this module uses, so a test can stand in for it."""

    def readline(self) -> bytes: ...

    def write(self, data: bytes) -> int: ...

    def close(self) -> None: ...


def _flush_input(transport: Transport) -> None:
    """Drop what the previous session left in a port that has just been reopened (P3-24, §11 rule 8).

    A new connection is a new conversation. A partial line from the last one must not be completed by
    this one's data into an event nobody sent. `serial.Serial` has `reset_input_buffer` for this; the BLE
    transport does not, because its client drains the queue when the new subscription starts - so the
    flush is an optional part of the transport rather than a fourth method every stand-in has to write.
    """
    reset = getattr(transport, "reset_input_buffer", None)
    if not callable(reset):
        return
    try:
        reset()
    except Exception:  # noqa: BLE001 - a port that cannot flush is about to fail its first read anyway
        log.warning("rig: could not flush the reopened port's input", exc_info=True)


class LinkState(Enum):
    DOWN = auto()  # no port; either not opened yet or closed after a failure
    OPENING = auto()  # trying to open, or waiting to retry
    OPEN = auto()  # port held, reader and keepalive running
    STOPPING = auto()  # shutdown was requested; threads are winding down


@dataclass
class LinkCounters:
    """What the link has done, for the log and the tests. No metrics endpoint yet."""

    opened: int = 0
    failures: int = 0
    lines_in: int = 0
    pings: int = 0


class RigLink:
    """One serial port, held open, kept alive, reported."""

    def __init__(
        self,
        open_transport: Callable[[], Transport],
        on_event: Callable[[protocol.RigEvent], None],
        *,
        keepalive_seconds: float = KEEPALIVE_SECONDS,
        retry_seconds: float = RETRY_SECONDS,
        retry_wait: Callable[[float], bool] | None = None,
    ) -> None:
        self._open = open_transport
        self._on_event = on_event
        self._keepalive_seconds = keepalive_seconds
        self._retry_seconds = retry_seconds
        #: Injected by a test so the reconnect interval is asserted rather than spent; `None` waits on
        #: the stop event, which is also what lets `stop()` end an absent port's retry at once.
        self._retry_wait = retry_wait
        self._state = LinkState.DOWN
        self._transport: Transport | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._connection_stop: threading.Event | None = None
        self.counters = LinkCounters()

    @property
    def state(self) -> LinkState:
        return self._state

    @property
    def connected(self) -> bool:
        """True while the port is held - the `connected` half of what a page or health check shows."""
        return self._state is LinkState.OPEN

    @property
    def gap(self) -> bool:
        """True between a link that worked and its next successful reopen.

        A link still `OPENING` for the first time is waiting, not in a gap: nothing was lost yet. This is
        the other half of what a page or health check shows, and it stays true for as long as the port is
        away.
        """
        return self._state is LinkState.OPENING and self.counters.opened > 0

    def start(self) -> None:
        """Start the reader; opening, retrying and reconnecting all happen inside it."""
        with self._lock:
            if self._state is not LinkState.DOWN:
                return
            self._state = LinkState.OPENING
        self._stop.clear()
        reader = threading.Thread(target=self._run, name="rig-link", daemon=True)
        reader.start()
        self._threads.append(reader)

    def stop(self, timeout: float = 5.0) -> None:
        with self._lock:
            if self._state is LinkState.STOPPING:
                return
            self._state = LinkState.STOPPING
        self._stop.set()
        # Closing unblocks a readline that is waiting on a port that will never speak again.
        self._close_transport()
        for thread in self._threads:
            thread.join(timeout=timeout)
        self._threads.clear()
        # A manual disconnect must be able to restart the same object: DOWN is the only state
        # `start()` accepts. A caller that is shutting the process down does not restart it, so
        # leaving STOPPING here would make the page's Disconnect button permanent.
        with self._lock:
            if self._state is LinkState.STOPPING:
                self._state = LinkState.DOWN

    def send(self, line: str) -> bool:
        """Write one command. False when there is no open port - never an exception in a caller."""
        with self._lock:
            if self._state is not LinkState.OPEN or self._transport is None:
                return False
            transport = self._transport
        try:
            transport.write(line.encode("ascii"))
            return True
        except Exception:  # noqa: BLE001 - any transport failure means the same thing: the link is gone
            log.warning("rig: write failed, dropping the port", exc_info=True)
            self._fail()
            return False

    # Internal ---------------------------------------------------------------------------------------

    def _fail(self) -> None:
        """A port that stopped working. Back to OPENING so the retry loop takes over."""
        with self._lock:
            if self._state in (LinkState.STOPPING, LinkState.DOWN):
                return
            was_open = self._state is LinkState.OPEN
            self._state = LinkState.OPENING
            self.counters.failures += 1
            connection_stop = self._connection_stop
        if connection_stop is not None:
            connection_stop.set()
        if was_open:
            # One line per episode, not one per thread: a write failure and the read failure it causes
            # both arrive here, and only the first one sees OPEN. This is the gap the state reports.
            log.warning("rig: link gap - reopening in %.1fs", self._retry_seconds)
        self._close_transport()

    def _close_transport(self) -> None:
        with self._lock:
            transport, self._transport = self._transport, None
        if transport is not None:
            with contextlib.suppress(Exception):
                transport.close()

    def _wait_before_retry(self) -> bool:
        """Wait one reconnect interval; True when shutdown cut it short.

        The clock is a public seam only so a test can assert the interval without spending it. In the
        process the wait is the stop event's own, which is what lets `stop()` end an absent port's retry
        at once instead of after the full interval.
        """
        if self._retry_wait is not None:
            return self._retry_wait(self._retry_seconds)
        return self._stop.wait(self._retry_seconds)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                transport = self._open()
            except Exception:  # noqa: BLE001 - a missing cable is the normal case, not a crash
                with self._lock:
                    if self._state is not LinkState.STOPPING:
                        self._state = LinkState.OPENING
                log.info("rig: no port yet, retrying in %.1fs", self._retry_seconds)
                if self._wait_before_retry():
                    break
                continue

            # A reopened port continues a new conversation, not the old one (P3-24, §11 rule 8).
            reopened = self.counters.opened > 0
            if reopened:
                _flush_input(transport)

            with self._lock:
                if self._state is LinkState.STOPPING:
                    self._state = LinkState.DOWN
                self._transport = transport
                if self._state is not LinkState.STOPPING:
                    self._state = LinkState.OPEN
                    self.counters.opened += 1
                self._connection_stop = threading.Event()
                connection_stop = self._connection_stop
            log.info("rig: port reopened after a gap" if reopened else "rig: port open")

            keepalive = threading.Thread(
                target=self._keepalive, args=(connection_stop,), name="rig-keepalive", daemon=True
            )
            keepalive.start()
            self._threads.append(keepalive)

            try:
                self._read_loop(transport, connection_stop)
            finally:
                # The connection is over, whatever ended it: close the port, wait for the keepalive of
                # *this* connection, and go back to the retry loop. The global stop event is only for
                # shutdown - using it here ended the reader for good the first time a write failed.
                connection_stop.set()
                keepalive.join(timeout=self._keepalive_seconds + 1)
                self._close_transport()

            if self._stop.is_set():
                break
            if self._wait_before_retry():
                break

        with self._lock:
            if self._state is not LinkState.STOPPING:
                self._state = LinkState.DOWN

    def _read_loop(self, transport: Transport, connection_stop: threading.Event) -> None:
        while not self._stop.is_set() and not connection_stop.is_set():
            if self._state is not LinkState.OPEN:
                # A write failure moved the state; this connection is finished and must not linger.
                return
            try:
                raw = transport.readline()
            except Exception:  # noqa: BLE001 - unplugged while reading is an event, not a fault
                log.warning("rig: read failed, dropping the port", exc_info=True)
                self._fail()
                return
            if not raw:
                continue
            text = raw.decode("ascii", errors="replace").strip()
            if not text:
                continue
            self.counters.lines_in += 1
            event = protocol.parse(text)
            if event is not None:
                self._dispatch(event)

    def _dispatch(self, event: protocol.RigEvent) -> None:
        try:
            self._on_event(event)
        except Exception:  # noqa: BLE001 - one bad handler must not kill the reader
            log.exception("rig: handler failed on %s", event.name)

    def _keepalive(self, connection_stop: threading.Event) -> None:
        while not connection_stop.wait(self._keepalive_seconds):
            if self._stop.is_set():
                return
            if not self.send(protocol.ping()):
                return
            self.counters.pings += 1
