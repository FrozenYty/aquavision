"""One capture owner at a time, and the rig told (P0).

`CaptureOwnership` is the process-local registry behind `/api/capture/sessions`: it refuses a second
owner with 409, lets only the owner close, releases on a failed camera check, on the lease expiring
and when the live socket goes away, and sends `CMD CAPTURE` / `CMD READY` for each transition. The
link is faked, so no hardware and no camera are involved.
"""

from __future__ import annotations

import pytest
from app.capture_ownership import CaptureOwnership
from app.envelope import ApiError


class FakeLink:
    """Records what the server would send; the firmware grammar is tested elsewhere."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, line: str) -> bool:
        self.sent.append(line)
        return True


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make(ttl: float = 10.0) -> tuple[CaptureOwnership, FakeLink, Clock]:
    link = FakeLink()
    clock = Clock()
    registry = CaptureOwnership(lambda: link, ttl_seconds=ttl, clock=clock)
    return registry, link, clock


def test_open_tells_the_rig_capture_and_a_second_owner_is_refused() -> None:
    registry, link, _ = make()

    registry.open("s-1", 1, check_camera=lambda: None)

    assert link.sent == ["CMD CAPTURE\n"]
    with pytest.raises(ApiError) as refused:
        registry.open("s-2", 1, check_camera=lambda: None)
    assert refused.value.code == 40901
    assert registry.status() == {"owner": 1, "capturing": True}


def test_only_the_owner_closes_and_ready_follows() -> None:
    registry, link, _ = make()
    registry.open("s-1", 1, check_camera=lambda: None)

    with pytest.raises(ApiError) as refused:
        registry.close("s-1", 2)
    assert refused.value.code == 40301

    registry.close("s-1", 1)
    assert link.sent[-1] == "CMD READY\n"
    with pytest.raises(ApiError) as gone:
        registry.close("s-1", 1)
    assert gone.value.code == 40401


def test_a_failed_camera_check_releases_the_claim() -> None:
    registry, link, _ = make()

    def no_camera() -> None:
        raise RuntimeError("camera busy")

    with pytest.raises(RuntimeError):
        registry.open("s-1", 1, check_camera=no_camera)

    assert link.sent == ["CMD CAPTURE\n", "CMD READY\n"]
    registry.open("s-2", 1, check_camera=lambda: None)  # the refusal left nothing locked


def test_the_lease_expires_and_releases_the_claim() -> None:
    registry, link, clock = make(ttl=10.0)
    registry.open("s-1", 1, check_camera=lambda: None)

    clock.now = 11.0

    assert registry.current() is None
    assert link.sent[-1] == "CMD READY\n"
    registry.open("s-2", 1, check_camera=lambda: None)


def test_the_live_socket_going_away_releases_the_capture() -> None:
    registry, link, _ = make()
    registry.open("s-1", 1, check_camera=lambda: None)
    registry.live_connected = True

    registry.release()
    registry.live_connected = False

    assert link.sent[-1] == "CMD READY\n"
    assert registry.status() == {"owner": None, "capturing": False}
