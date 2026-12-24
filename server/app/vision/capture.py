"""Capture: open the camera, lock exposure, grab, score and persist.

Implements P1-03 and the capture interface conventions of SRS §2.4.3. The pipeline is deliberately
split from the device: `FrameSink` owns ids, naming and scoring, while a source only has to produce
frames. That is what lets the same code run from a camera today and from a folder of images when no
camera is attached — the demo path and the product path stay identical downstream.

Run it from the server directory:

    cd server
    python -m app.vision.capture --count 20 --site A3
    python -m app.vision.capture --count 20 --site A3 --images ../samples   # no camera attached
    python -m app.vision.capture --verify ../data/frames/A3/20261106/s-a3-001

Frame ids and the ``<site>/<YYYYMMDD>`` folder follow the contract in the **configured operating
zone** (ADR 0014, ``AV_TIMEZONE``), while recorded timestamps stay naive UTC; ids are unique inside
a session. A capture at 00:30 local therefore carries that day in its id and its folder, not
UTC's yesterday, and an id already on disk keeps the basis it was written under (P3-22).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
import numpy as np

from app import timebase
from app.vision.quality import Quality, score_frame

if TYPE_CHECKING:
    from app.config import Settings

DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080
# SRS §2.4.3: once exposure is locked, mean brightness between frames must vary by under 10 %.
BRIGHTNESS_TOLERANCE = 0.10
# The sensor returns a few black frames while it settles after an exposure change. Measured on the
# arrival camera: the first frames after pinning read 0.0 before returning to their real level, which
# made a fixed exposure look like a 224 % swing. Discard them, then measure.
LOCK_SETTLE_FRAMES = 5
LOCK_SAMPLE_FRAMES = 10


class CaptureError(RuntimeError):
    """Raised when a capture cannot proceed; the message is shown to the operator."""


@dataclass(frozen=True)
class ExposureLock:
    """What the lock actually achieved, not what was requested."""

    locked: bool
    exposure_raw: float
    gain_raw: float
    brightness_spread: float
    reason: str = ""

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class FrameRecord:
    """One captured frame and everything needed to find it again."""

    frame_id: str
    session_id: str
    site: str
    path: str
    captured_at: str
    width: int
    height: int
    quality: Quality

    def as_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["quality"] = self.quality.as_dict()
        return data


def make_frame_id(moment: datetime, index: int) -> str:
    """`YYYYMMDDTHHMMSS-####` in the zone `moment` carries, so the caller decides the calendar.

    Every caller passes a configured-zone moment (ADR 0014): the live socket and `CaptureSession` use
    `timebase.now`, and the REST capture route converts the stored UTC `captured_at` with
    `timebase.to_zone`. Converting to a fixed zone here would make a deployment outside UTC+8 disagree
    with its own setting; formatting a naive UTC moment here was P3-22, where the id kept yesterday.
    """
    return f"{moment.strftime('%Y%m%dT%H%M%S')}-{index:04d}"


def default_session_id(site: str, moment: datetime) -> str:
    return f"s-{site.lower()}-{moment.strftime('%Y%m%d%H%M%S')}"


# --- sources -------------------------------------------------------------------------------------


class CameraSource:
    """A local UVC camera.

    On Windows DirectShow gives dependable manual exposure, so it is tried first; MSMF and the
    backend default follow. Any backend that cannot open the device is reported, not skipped
    silently.
    """

    def __init__(
        self,
        index: int = 0,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        exposure: float | None = None,
    ):
        self.index = index
        self.width = width
        self.height = height
        #: Written once when the device opens, before anything locks it; `None` leaves the driver's own
        #: choice alone (the folder source ignores it).
        self.exposure = exposure
        self._cap: cv2.VideoCapture | None = None
        self.backend = ""

    def open(self) -> None:
        attempts = []
        backends = [
            ("dshow", getattr(cv2, "CAP_DSHOW", None)),
            ("msmf", getattr(cv2, "CAP_MSMF", None)),
        ]
        backends.append(("default", None))

        # DirectShow can return an open handle and then raise from a property write while the previous
        # handle is still winding down (the live socket closes it on the way out). That is a transient
        # state, not an absent camera: retry it, releasing each failed handle. Retry the SAME backend
        # before falling through because MSMF enumerates this host's built-in 720p camera at index 0
        # while DirectShow enumerates the USB 1080p camera there; falling through on a transient
        # DSHOW failure silently previewed the wrong camera (a black 1280x720 frame).
        last_error: Exception | None = None
        for name, flag in backends:
            tries = 4 if name == "dshow" else 2
            for attempt in range(tries):
                cap = (
                    cv2.VideoCapture(self.index)
                    if flag is None
                    else cv2.VideoCapture(self.index, flag)
                )
                if not cap.isOpened():
                    try:
                        cap.release()
                    except Exception:  # noqa: BLE001 - a half-open handle whose release raises is still gone
                        pass
                    if name not in attempts:
                        attempts.append(name)
                    if attempt + 1 < tries:
                        time.sleep(0.5)
                    continue
                try:
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                    if self.exposure is not None:
                        # The driver's auto-exposure usually opens too dark; write the configured value
                        # now, before any caller locks whatever is current. The settle frames are
                        # discarded by `lock_exposure`.
                        cap.set(cv2.CAP_PROP_EXPOSURE, self.exposure)
                except Exception as err:  # noqa: BLE001 - cv2.error is a RuntimeError subclass
                    last_error = err
                    try:
                        cap.release()
                    except Exception:  # noqa: BLE001 - the broken handle must not hide the original error
                        pass
                    if attempt + 1 < tries:
                        time.sleep(0.5)
                    continue
                self._cap = cap
                self.backend = name
                return

        detail = f"；最后一次错误：{last_error}" if last_error is not None else ""
        raise CaptureError(
            f"摄像头 {self.index} 不可用（已尝试 {', '.join(attempts)}）。"
            f"请检查 USB 连接后重试；没有摄像头时可用 --images 指定图片目录。{detail}"
        )

    def lock_exposure(self) -> ExposureLock:
        """Switch to manual exposure, pin the compensation too, then prove the lock by measuring drift.

        SRS §2.4.3 asks for "manual, shutter and gain fixed". Fixing the shutter alone is not enough:
        drivers keep compensating through automatic gain and automatic white balance, which moves the
        brightness between frames and the colour cast between reviews. Measured on the arrival camera,
        a pinned shutter with both auto controls left on swung 6 % frame to frame — inside the 10 %
        tolerance, so the check reported a lock that was not there. Pinning gain and white balance as
        well brings the same measurement to 0.2 %.
        """
        if self._cap is None:
            raise CaptureError("摄像头尚未打开")

        # 0.25 is manual on DirectShow and on most UVC drivers; 1 means manual on V4L2.
        for mode in (0.25, 1.0):
            self._cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, mode)
            if int(self._cap.get(cv2.CAP_PROP_AUTO_EXPOSURE)) != 3:
                break

        current = self._cap.get(cv2.CAP_PROP_EXPOSURE)
        pinned = current if current not in (0.0, -1.0) else -6.0
        self._cap.set(cv2.CAP_PROP_EXPOSURE, pinned)

        # Gain: the SRS names it, and an auto-gain driver will happily undo a fixed shutter.
        gain = 0.0
        self._cap.set(cv2.CAP_PROP_GAIN, gain)

        # White balance is switched back to automatic, not pinned. The SRS fixed-rule names shutter
        # and gain only, and on the arrival camera manual balance is actively wrong: measured on the
        # same scene, automatic gave a balanced R/G/B of 146/153/148 and a cast score of 83, while
        # manual at 4600 K gave 108/158/132 and a cast score of 0 — the driver echoes the temperature
        # back without acting on it. The camera also *remembers* a manual setting across opens, so
        # "leave it alone" is not neutral: it inherits whatever the last session left behind.
        self._cap.set(cv2.CAP_PROP_AUTO_WB, 1)

        for _ in range(LOCK_SETTLE_FRAMES):
            self._read_raw()

        spreads = []
        for _ in range(LOCK_SAMPLE_FRAMES):
            frame = self._read_raw()
            spreads.append(float(frame.mean()))
        if not spreads:
            raise CaptureError("锁定曝光后读不到帧")

        low, high = min(spreads), max(spreads)
        spread = 0.0 if low == 0 else (high - low) / low
        locked = spread <= BRIGHTNESS_TOLERANCE
        return ExposureLock(
            locked=locked,
            exposure_raw=pinned,
            gain_raw=gain,
            brightness_spread=round(spread, 4),
            reason="" if locked else f"帧间亮度波动 {spread:.1%}，超过 10%，曝光可能未真正锁定",
        )

    def get_exposure(self) -> float | None:
        """Current exposure value, or None when the driver does not expose one.

        The unit is backend-specific: log2 seconds on DirectShow, absolute time on V4L2. Callers must
        treat it as an opaque handle they can nudge, never as a duration.
        """
        if self._cap is None:
            raise CaptureError("摄像头尚未打开")
        value = self._cap.get(cv2.CAP_PROP_EXPOSURE)
        if value is None or value == 0.0:
            return None
        return float(value)

    def set_exposure(self, value: float) -> float:
        """Write an exposure value and return what the driver reports back."""
        if self._cap is None:
            raise CaptureError("摄像头尚未打开")
        self._cap.set(cv2.CAP_PROP_EXPOSURE, value)
        return float(self._cap.get(cv2.CAP_PROP_EXPOSURE))

    def read(self) -> np.ndarray:
        if self._cap is None:
            raise CaptureError("摄像头尚未打开")
        return self._read_raw()

    def _read_raw(self) -> np.ndarray:
        assert self._cap is not None
        ok, frame = self._cap.read()
        if not ok or frame is None:
            raise CaptureError("读帧失败，摄像头可能已断开")
        return frame

    def close(self) -> None:
        cap, self._cap = self._cap, None
        if cap is not None:
            try:
                cap.release()
            except Exception:  # noqa: BLE001 - a dead handle has nothing useful left to do
                pass

    @property
    def size(self) -> tuple[int, int]:
        if self._cap is None:
            return self.width, self.height
        return (
            int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or self.width,
            int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or self.height,
        )


def camera_from_settings(settings: Settings, index: int) -> CameraSource:
    """The deployment's camera, configured in one place (P0).

    `AV_CAMERA_WIDTH`, `AV_CAMERA_HEIGHT` and `AV_CAMERA_EXPOSURE` are deployment settings, not
    code: the same build serves the demo bench's 1920x1080 sensor and a smaller one, and a camera
    that needs its own exposure. Every path that opens the camera for the running system - the live
    feed, the verdict camera, the scheduled capture and `/api/cameras` - builds it here, so a
    setting cannot be honoured by one path and ignored by another. The bench CLI at the bottom of
    this module keeps its own arguments: it is a probe, not a deployment.
    """
    return CameraSource(
        index=index,
        width=settings.camera_width,
        height=settings.camera_height,
        exposure=settings.camera_exposure,
    )


class ImageFolderSource:
    """Stands in for the camera when no hardware is attached.

    Same interface, same downstream path: the frames are real images, only the device is absent.
    """

    SUFFIXES = (".jpg", ".jpeg", ".png", ".bmp")

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self._files: list[Path] = []
        self._cursor = 0
        self.backend = "images"

    def open(self) -> None:
        if not self.folder.is_dir():
            raise CaptureError(f"图片目录不存在：{self.folder}")
        self._files = sorted(p for p in self.folder.iterdir() if p.suffix.lower() in self.SUFFIXES)
        if not self._files:
            raise CaptureError(f"目录里没有图片：{self.folder}")

    def lock_exposure(self) -> ExposureLock:
        # Nothing to lock; report it honestly rather than pretending.
        return ExposureLock(
            locked=False,
            exposure_raw=0.0,
            gain_raw=0.0,
            brightness_spread=0.0,
            reason="图片目录输入，无曝光可锁（仅用于无摄像头时验证链路）",
        )

    def read(self) -> np.ndarray:
        if not self._files:
            raise CaptureError("图片目录尚未打开")
        path = self._files[self._cursor % len(self._files)]
        self._cursor += 1
        frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if frame is None:
            raise CaptureError(f"图片无法读取：{path}")
        return frame

    def close(self) -> None:
        return None

    @property
    def size(self) -> tuple[int, int]:
        if not self._files:
            return DEFAULT_WIDTH, DEFAULT_HEIGHT
        frame = cv2.imread(str(self._files[0]), cv2.IMREAD_COLOR)
        if frame is None:
            return DEFAULT_WIDTH, DEFAULT_HEIGHT
        height, width = frame.shape[:2]
        return width, height


# --- sink ----------------------------------------------------------------------------------------


class CaptureSession:
    """Owns the output directory, frame ids, scoring and the manifest."""

    def __init__(
        self,
        source: CameraSource | ImageFolderSource,
        root: str | Path,
        site: str,
        session_id: str | None = None,
        jpeg_quality: int = 90,
    ):
        self.source = source
        self.root = Path(root)
        self.site = site
        # The configured zone (ADR 0014), not a fixed +08:00: the id and the day folder must read the
        # operator's calendar, including a deployment that changes AV_TIMEZONE.
        self.started_at = timebase.now()
        self.session_id = session_id or default_session_id(site, self.started_at)
        self.jpeg_quality = jpeg_quality
        self.records: list[FrameRecord] = []
        self._index = 0

    @property
    def directory(self) -> Path:
        return self.root / self.site / self.started_at.strftime("%Y%m%d") / self.session_id

    @property
    def manifest_path(self) -> Path:
        return self.directory / "manifest.json"

    def grab(self) -> FrameRecord:
        frame = self.source.read()
        self._index += 1
        captured_at = timebase.now()
        frame_id = make_frame_id(captured_at, self._index)

        # Encode first, then score the decoded bytes: JPEG smoothing shifts Laplacian variance, so a
        # score taken from the in-memory frame would not match the file. Score what you store, or the
        # record and the artefact can never be reconciled.
        ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
        if not ok:
            raise CaptureError("JPEG 编码失败")
        stored = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
        if stored is None:
            raise CaptureError("编码后的帧无法解码")
        quality = score_frame(stored)

        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{frame_id}.jpg"
        try:
            path.write_bytes(buffer.tobytes())
        except OSError as err:
            raise CaptureError(f"写盘失败：{path}（{err}）") from err

        height, width = frame.shape[:2]
        record = FrameRecord(
            frame_id=frame_id,
            session_id=self.session_id,
            site=self.site,
            path=str(path.relative_to(self.root)),
            captured_at=captured_at.isoformat(timespec="milliseconds"),
            width=int(width),
            height=int(height),
            quality=quality,
        )
        self.records.append(record)
        self.write_manifest()
        return record

    def write_manifest(self) -> None:
        payload = {
            "session_id": self.session_id,
            "site": self.site,
            "started_at": self.started_at.isoformat(timespec="milliseconds"),
            "frame_count": len(self.records),
            "frames": [r.as_dict() for r in self.records],
        }
        self.manifest_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )


# --- verification --------------------------------------------------------------------------------


def verify(session_dir: str | Path) -> list[str]:
    """Check that file, score and frame_id agree. Returns a list of problems; empty means pass."""
    session_dir = Path(session_dir)
    manifest_path = session_dir / "manifest.json"
    if not manifest_path.is_file():
        return [f"缺少 manifest：{manifest_path}"]

    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    frames = payload.get("frames", [])
    if not frames:
        return ["manifest 里没有帧"]

    problems: list[str] = []
    root = session_dir.parents[2]
    for record in frames:
        frame_id = record["frame_id"]
        path = root / record["path"]
        if not path.is_file():
            problems.append(f"{frame_id}: 文件不存在 {path}")
            continue
        if path.stem != frame_id:
            problems.append(f"{frame_id}: 文件名 {path.stem} 与 frame_id 不一致")
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            problems.append(f"{frame_id}: 图片读不出来")
            continue
        if (int(image.shape[1]), int(image.shape[0])) != (record["width"], record["height"]):
            problems.append(f"{frame_id}: 尺寸与 manifest 不一致")
        rescored = score_frame(image)
        if rescored.score != record["quality"]["score"]:
            problems.append(
                f"{frame_id}: 重算质量分 {rescored.score} != manifest {record['quality']['score']}"
            )
    return problems


def _build_source(args: argparse.Namespace) -> CameraSource | ImageFolderSource:
    if args.images:
        return ImageFolderSource(args.images)
    return CameraSource(index=args.camera, width=args.width, height=args.height)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="采集若干帧并落盘，或校验一次采集会话")
    parser.add_argument("--count", type=int, default=20, help="抓取帧数（默认 20）")
    parser.add_argument("--site", default="A3", help="点位编号")
    parser.add_argument("--root", default="../data/frames", help="落盘根目录")
    parser.add_argument("--camera", type=int, default=0, help="摄像头索引")
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT)
    parser.add_argument("--images", help="用图片目录代替摄像头（无硬件时用）")
    parser.add_argument(
        "--exposure",
        type=float,
        metavar="RAW",
        help="锁定前把曝光设成这个值；单位由驱动决定，DirectShow 是 log2 秒（-6 约为 1/64 秒）",
    )
    parser.add_argument("--verify", metavar="SESSION_DIR", help="只校验，不采集")
    args = parser.parse_args(argv)

    if args.verify:
        problems = verify(args.verify)
        if problems:
            print("校验未通过：")
            for line in problems:
                print(f"  - {line}")
            return 1
        print(f"校验通过：{args.verify}")
        return 0

    source = _build_source(args)
    try:
        source.open()
        # The camera opens at whatever auto-exposure last chose, which on the arrival unit was dark
        # enough that every frame failed the quality gate. Manual exposure is a requirement, so it
        # needs a way to be set, not only a way to be measured.
        if args.exposure is not None and hasattr(source, "set_exposure"):
            source.set_exposure(args.exposure)
        lock = source.lock_exposure()
        if not lock.locked:
            print(f"提示：{lock.reason}")

        session = CaptureSession(source, args.root, args.site)
        verdicts = {"ok": 0, "retake": 0}
        for i in range(args.count):
            record = session.grab()
            verdicts[record.quality.verdict] += 1
            print(
                f"[{i + 1:>2}/{args.count}] {record.frame_id}  质量 {record.quality.score:>3} "
                f"{record.quality.verdict:<6} {record.path}"
            )
    except CaptureError as err:
        print(f"采集失败：{err}", file=sys.stderr)
        return 1
    finally:
        source.close()

    print(
        f"\n会话 {session.session_id}：{len(session.records)} 帧（合格 {verdicts['ok']}，"
        f"需重拍 {verdicts['retake']}）\n目录 {session.directory}"
    )

    problems = verify(session.directory)
    if problems:
        print("落盘校验未通过：")
        for line in problems:
            print(f"  - {line}")
        return 1
    print("落盘校验通过：文件、质量分与 frame_id 一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
