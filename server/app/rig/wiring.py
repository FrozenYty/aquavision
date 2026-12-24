"""Wiring: the settings, the wire and the verdict handler, assembled once (P2-17, P3-38).

Kept apart from `main.py` so the assembly can be read without the rest of the application around it, and
so the tests can build a service over a fake transport without touching the app factory.

Two wires reach the same conversation (`docs/spec/rig-transport-en.md` §8): the serial port this module has
always opened, and the BLE client, which is selected by `AV_RIG_TRANSPORT=ble`. Nothing above this module
knows which one it got - `RigLink` takes the factory and calls `readline`, `write` and `close` either way.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import numpy as np
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.params import effective
from app.rig.link import LinkState, RigLink, Transport
from app.rig.service import RigService
from app.vision.quality import Quality, score_frame

if TYPE_CHECKING:
    from app.rig.ble import BleClient

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class TriggerCapture:
    """One frame read for the rig, with both its verdict and the bytes the page can persist."""

    quality: Quality
    jpeg: bytes


#: How long `stop` waits for the BLE client's worker after the link is closed. A client inside a scan
#: cannot be interrupted before the scan's own timeout, and the radio has to be released before the
#: process goes away.
BLE_STOP_SECONDS = 25.0

#: The camera the rig's verdicts are taken from. Opening it and pinning the exposure costs about six
#: seconds on this unit - the driver returns black frames while it settles at 5 fps - which is longer
#: than the rig's four-second verdict timeout. So it is opened and locked once, then one frame per
#: trigger is read (~0.2 s). `None` means not open; `_VERDICT_CAMERA_KEY` remembers which device and
#: which geometry/exposure it was opened with, because the operator's `camera_index` can change
#: (ADR 0015) and a deployment restart with another `AV_CAMERA_*` must not reuse the old handle.
_VERDICT_CAMERA: object | None = None
_VERDICT_CAMERA_KEY: tuple[int, float | None, int, int] | None = None
_VERDICT_CAMERA_LOCK = threading.Lock()
#: A live socket owns the physical camera while it is open. The verdict camera is closed before the
#: live source opens, so Windows never sees two DirectShow handles for one device.
_LIVE_CAMERA_OWNERS = 0

#: The newest frame the live socket has already read. A hardware trigger during a live preview must
#: not open a second DirectShow handle (that fails by design); it scores and stores this frame instead.
_LIVE_FRAME_LOCK = threading.Lock()
_LIVE_FRAME: tuple[Quality, bytes] | None = None


class BleRigLink(RigLink):
    """A `RigLink` over the BLE client, which owns the client's worker thread and its radio as well.

    `RigLink.stop` closes the transport and joins its own threads; the client has a worker of its own and a
    link to release, and only the assembly that built both can stop both. Written as a class rather than a
    callback because the shutdown path is the one place a forgotten call leaves a radio held open.
    """

    def __init__(self, client: BleClient, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self._client = client

    def stop(self, timeout: float = 5.0) -> None:
        super().stop(timeout)
        self._client.stop(timeout=BLE_STOP_SECONDS)

    def request_link(self) -> None:
        """Ask the BLE client to start a fresh attempt after `Failed` or Disconnect (C1)."""
        if self.state is LinkState.DOWN:
            self.start()
        self._client.request_link()

    def disconnect(self) -> None:
        """Stop the reader and the BLE client, leaving both reusable by `request_link()`."""
        super().stop()
        self._client.disconnect()


def publish_live_frame(quality: Quality, jpeg: bytes) -> None:
    """Remember the newest live frame so a rig trigger can use it without reopening the camera."""
    global _LIVE_FRAME
    with _LIVE_FRAME_LOCK:
        _LIVE_FRAME = (quality, jpeg)


def _drop_live_frame() -> None:
    global _LIVE_FRAME
    with _LIVE_FRAME_LOCK:
        _LIVE_FRAME = None


def build_link(
    settings: Settings,
    session_factory: sessionmaker | None = None,
    *,
    on_trigger: Callable[[Quality, bytes | None], None] | None = None,
) -> RigLink | None:
    """The link when a wire is configured, otherwise None.

    None is the normal answer: a developer's machine, CI, and every machine that is not at the rig run
    without a board, and the application must not treat that as a degraded state. It is also the answer
    for `serial` with no port; `ble` needs none, because the rig is found by its advertised name.
    """
    client: BleClient | None = None
    open_transport: Callable[[], Transport]

    if settings.rig_transport == "ble":
        # Imported here, like `serial` below, so a machine without bleak still serves every page that does
        # not talk to the rig.
        from app.rig.ble import RIG_NAME, BleClient

        client = BleClient()
        # C1, once, at service start-up (§8). `RigLink`'s factory only *looks* at the client's state, so
        # its own retry loop cannot start an attempt, extend one or restart the budget.
        client.request_link()
        open_transport = client.open_transport
        log.info("rig: link configured over BLE (%s)", RIG_NAME)
    else:
        if not settings.rig_port:
            return None

        import serial  # imported here so a machine without pyserial still runs the web application

        def open_transport() -> serial.Serial:
            return serial.Serial(
                settings.rig_port,
                settings.rig_baud,
                timeout=0.5,
            )

        log.info("rig: link configured on %s", settings.rig_port)

    service: RigService | None = None
    if client is None:
        link: RigLink = RigLink(
            open_transport,
            on_event=lambda event: service.handle(event) if service is not None else None,
            keepalive_seconds=settings.rig_keepalive_seconds,
        )
    else:
        link = BleRigLink(
            client,
            open_transport,
            on_event=lambda event: service.handle(event) if service is not None else None,
            keepalive_seconds=settings.rig_keepalive_seconds,
        )
    # The panel's verdict follows the same threshold as the capture route, read when the trigger
    # arrives; without a database the link still works, at the configured value (ADR 0015).
    threshold: int | Callable[[], int] = settings.quality_threshold
    if session_factory is not None:

        def live_threshold() -> int:
            """The threshold in force when a trigger arrives, not the one from start-up (ADR 0015)."""
            return effective(session_factory, "quality_threshold", settings)

        threshold = live_threshold

    def camera_index() -> int:
        return 0

    if session_factory is not None:

        def live_camera_index() -> int:
            """The device index in force when a trigger arrives, not the one from start-up (ADR 0015)."""
            return effective(session_factory, "camera_index", settings)

        camera_index = live_camera_index
    service = RigService(
        link,
        capture=lambda: _camera_capture(camera_index(), settings),
        threshold=threshold,
        on_trigger=on_trigger,
    )
    return link


def acquire_live_camera() -> None:
    """Take the physical camera for the live socket and close the verdict handle first."""
    global _LIVE_CAMERA_OWNERS, _VERDICT_CAMERA, _VERDICT_CAMERA_KEY
    _drop_live_frame()
    source: object | None = None
    with _VERDICT_CAMERA_LOCK:
        _LIVE_CAMERA_OWNERS += 1
        source = _VERDICT_CAMERA
        _VERDICT_CAMERA = None
        _VERDICT_CAMERA_KEY = None
    if source is not None:
        try:
            source.close()  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - closing a dead handle is the best we can do
            log.debug("rig: closing the verdict camera for the live feed failed", exc_info=True)


def release_live_camera() -> None:
    """Return the camera to the verdict path after the live socket closes."""
    global _LIVE_CAMERA_OWNERS
    _drop_live_frame()
    with _VERDICT_CAMERA_LOCK:
        _LIVE_CAMERA_OWNERS = max(0, _LIVE_CAMERA_OWNERS - 1)


def live_camera_active() -> bool:
    """Whether a live socket currently owns the physical camera."""
    with _VERDICT_CAMERA_LOCK:
        return _LIVE_CAMERA_OWNERS > 0


def _verdict_camera(index: int, settings: Settings | None = None) -> object:
    """The shared, exposure-locked camera for verdicts, opened on first use or when its key changes.

    The key is the device index plus the deployment's geometry and exposure: the operator can move
    `camera_index` at run time (ADR 0015), and a handle opened at another resolution or exposure is
    not the camera this request asked for.
    """
    from app.vision.capture import CameraSource, camera_from_settings

    global _VERDICT_CAMERA, _VERDICT_CAMERA_KEY
    if _LIVE_CAMERA_OWNERS:
        raise RuntimeError("the camera is serving a live preview")
    if settings is None:
        key: tuple[int, float | None, int, int] = (index, None, 0, 0)
    else:
        key = (index, settings.camera_exposure, settings.camera_width, settings.camera_height)
    if _VERDICT_CAMERA is not None and _VERDICT_CAMERA_KEY == key:
        return _VERDICT_CAMERA
    if _VERDICT_CAMERA is not None:
        try:
            _VERDICT_CAMERA.close()  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - closing a dead handle is the best we can do
            log.debug("rig: closing the old verdict camera failed", exc_info=True)
        _VERDICT_CAMERA = None
        _VERDICT_CAMERA_KEY = None
    source = (
        CameraSource(index=index) if settings is None else camera_from_settings(settings, index)
    )
    source.open()
    source.lock_exposure()
    _VERDICT_CAMERA = source
    _VERDICT_CAMERA_KEY = key
    return source


def warm_verdict_camera(camera_index: Callable[[], int], settings: Settings | None = None) -> None:
    """Open and pin the verdict camera ahead of the first trigger; failures are logged, not raised."""
    try:
        with _VERDICT_CAMERA_LOCK:
            if _LIVE_CAMERA_OWNERS:
                return
            _verdict_camera(camera_index(), settings)
        log.info("rig: verdict camera ready")
    except Exception:  # noqa: BLE001 - a missing camera costs a NO REPLY, not the server
        log.warning(
            "rig: verdict camera could not be opened; triggers will answer NO REPLY", exc_info=True
        )


def _camera_capture(index: int, settings: Settings | None = None) -> TriggerCapture:
    """Grab one frame from the shared camera, encode it and score the bytes that will be stored."""
    global _VERDICT_CAMERA, _VERDICT_CAMERA_KEY
    with _VERDICT_CAMERA_LOCK:
        if _LIVE_CAMERA_OWNERS:
            # The live socket owns the only camera handle. Pressing the ESP32 button during a live
            # preview uses the newest frame that preview already captured; opening a second handle
            # raises "the camera is serving a live preview" and loses the trigger.
            with _LIVE_FRAME_LOCK:
                latest = _LIVE_FRAME
            if latest is None:
                raise RuntimeError("the live preview has not produced a frame yet")
            quality, jpeg = latest
            return TriggerCapture(quality, jpeg)
        source = _verdict_camera(index, settings)
        try:
            frame = source.read()  # type: ignore[attr-defined]
            quality = settings.frame_jpeg_quality if settings is not None else None
            ok, buffer = (
                cv2.imencode(".jpg", frame)
                if quality is None
                else cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
            )
            if not ok:
                raise RuntimeError("JPEG encoding failed")
            jpeg = buffer.tobytes()
            decoded = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
            if decoded is None:
                raise RuntimeError("encoded frame could not be decoded")
            return TriggerCapture(score_frame(decoded), jpeg)
        except Exception:
            try:
                source.close()  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001 - already failing; do not mask the real error
                pass
            _VERDICT_CAMERA = None
            _VERDICT_CAMERA_INDEX = None
            _VERDICT_CAMERA_EXPOSURE = None
            raise
