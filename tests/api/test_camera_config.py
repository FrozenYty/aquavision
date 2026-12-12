"""The deployment's camera geometry and quality are settings, not constants (P0).

Width, height and exposure used to be chosen at each construction site, and the live feed encoded
every frame at a hardcoded quality of 90. This suite holds the one helper every production path now
builds the camera through, and the two places a value could silently drift back into code: the
`/api/cameras` route and the live socket's encoder.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
from app.config import Settings
from app.routers import capture as capture_router
from app.routers import live
from app.vision.capture import CameraSource, camera_from_settings


def test_the_helper_carries_the_deployment_geometry_and_exposure() -> None:
    settings = Settings(camera_width=1280, camera_height=720, camera_exposure=-6.0)
    source = camera_from_settings(settings, index=2)
    assert isinstance(source, CameraSource)
    assert (source.index, source.width, source.height, source.exposure) == (2, 1280, 720, -6.0)


def test_the_cameras_route_opens_the_configured_camera(monkeypatch) -> None:
    """The page's device list must report the same geometry the feed will use."""
    seen: dict[str, object] = {}

    class RecordingCamera:
        def __init__(self, **kwargs):
            seen.update(kwargs)

        def open(self) -> None:
            pass

        def close(self) -> None:
            pass

        @property
        def size(self) -> tuple[int, int]:
            return (1280, 720)

    monkeypatch.setattr("app.vision.capture.CameraSource", RecordingCamera)
    monkeypatch.setattr(capture_router, "effective", lambda _factory, _name, _settings: 0)
    monkeypatch.setattr("app.rig.wiring.live_camera_active", lambda: False)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(session_factory=None)))

    body = capture_router.list_cameras(request, Settings(camera_width=1280, camera_height=720))

    assert body["code"] == 0
    assert (seen["width"], seen["height"]) == (1280, 720)


class FakeSource:
    """One grey frame; the live encoder needs pixels, no device."""

    def open(self) -> None:
        pass

    def read(self) -> np.ndarray:
        return np.full((24, 32, 3), 120, dtype=np.uint8)

    def close(self) -> None:
        pass


def test_the_live_frame_is_encoded_at_the_configured_quality(monkeypatch) -> None:
    """A quality of 90 in the socket was the only place that ignored AV_FRAME_JPEG_QUALITY."""
    recorded: dict[str, object] = {}
    real_encode = live.cv2.imencode

    def spy(extension, image, params=None):
        recorded["params"] = params
        return real_encode(extension, image, params)

    monkeypatch.setattr(live.cv2, "imencode", spy)
    live._grab(FakeSource(), index=1, threshold=lambda: 60, jpeg_quality=55)

    assert recorded["params"] == [live.cv2.IMWRITE_JPEG_QUALITY, 55]
