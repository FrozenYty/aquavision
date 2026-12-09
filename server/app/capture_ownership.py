"""Who owns the capture: one page at a time, and the rig told so (P0).

Two tabs cannot both capture: the physical camera, the rig's panel and the quality gate are one
resource. A page opens a capture session, which makes it the owner; a second open is refused with
409. Closing the session, the owner's live socket going away, or the lease expiring releases it.

The rig is told with `CMD CAPTURE` / `CMD READY` (firmware/README.md). Without a wire the calls are
no-ops - a desktop with no rig still captures, it just has no panel to synchronise.

The registry is process-local, like the link it drives: one server, one camera, one owner.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from app.envelope import CONFLICT, FORBIDDEN, NOT_FOUND, ApiError
from app.rig import protocol

#: How long an owner may be silent before its lease expires. The live socket and every posted frame
#: renew it; a page that is closed without calling close cannot leave the camera locked.
DEFAULT_TTL_SECONDS = 120.0


class CaptureOwnership:
    """The one owner of the capture, the lease under it, and the two rig commands."""

    def __init__(
        self,
        link: Callable[[], object | None],
        *,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._link = link
        self._ttl = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._owner: dict[str, object] | None = None
        #: True while a live socket is streaming; a session open then skips the camera probe, because
        #: the stream itself is holding the device.
        self.live_connected = False

    def _send(self, line: str) -> None:
        link = self._link()
        if link is not None:
            link.send(line)

    def _expire_locked(self) -> None:
        if self._owner is not None and self._clock() - float(self._owner["last_seen"]) > self._ttl:
            self._owner = None
            self._send(protocol.ready())

    def current(self) -> dict[str, object] | None:
        with self._lock:
            self._expire_locked()
            return None if self._owner is None else dict(self._owner)

    def open(
        self, session_id: str, user_id: int, *, check_camera: Callable[[], None]
    ) -> None:
        """Claim the capture; the camera check runs after the claim and cleans it up on failure."""
        with self._lock:
            self._expire_locked()
            if self._owner is not None:
                raise ApiError(CONFLICT, "另一个页面正在采集，关闭它或那个标签页后才能开始")
            self._owner = {
                "session_id": session_id,
                "user_id": user_id,
                "last_seen": self._clock(),
            }
            self._send(protocol.capture())
        try:
            check_camera()
        except Exception:
            with self._lock:
                if self._owner is not None and self._owner["session_id"] == session_id:
                    self._owner = None
                    self._send(protocol.ready())
            raise

    def touch(self, session_id: str) -> None:
        with self._lock:
            self._expire_locked()
            if self._owner is not None and self._owner["session_id"] == session_id:
                self._owner["last_seen"] = self._clock()

    def close(self, session_id: str, user_id: int) -> None:
        """Release the owner. A missing or expired session is 404, someone else's is 403."""
        with self._lock:
            self._expire_locked()
            if self._owner is None or self._owner["session_id"] != session_id:
                raise ApiError(NOT_FOUND, "采集会话不存在或已结束")
            if self._owner["user_id"] != user_id:
                raise ApiError(FORBIDDEN, "只有打开该采集会话的页面可以关闭它")
            self._owner = None
            self._send(protocol.ready())

    def release(self) -> None:
        """The live socket went away: nobody can close the session any more, so release it."""
        with self._lock:
            if self._owner is not None:
                self._owner = None
                self._send(protocol.ready())

    def status(self) -> dict[str, object]:
        with self._lock:
            self._expire_locked()
            owner = None if self._owner is None else int(self._owner["user_id"])
            return {"owner": owner, "capturing": self._owner is not None}
