"""Runtime settings (P1-02).

One object, read once, injected everywhere. Architecture §8 keeps every environment-dependent value
here: no port, path or secret is hardcoded elsewhere. The DSN keeps the name `DB_DSN` so the existing
`init_db` script and this module read the same variable; everything else is prefixed `AV_`.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.vision.roi import Roi


class Settings(BaseSettings):
    """Settings, loaded from the environment and `.env` if present."""

    # `populate_by_name` is not cosmetic: every field carries an explicit `validation_alias`, and with
    # `extra="ignore"` a constructor call by field name (`Settings(rig_port=...)`) was accepted and then
    # silently discarded, leaving the default. A setting that ignores what it was told is worse than one
    # that refuses it - a test for the rig link hit exactly this.
    model_config = SettingsConfigDict(
        env_prefix="AV_", env_file=".env", extra="ignore", populate_by_name=True
    )

    # Shared with scripts/maintenance/init_db.py — do not rename without changing it too.
    db_dsn: str = Field(default="sqlite:///data/app.db", validation_alias="DB_DSN")

    # The secret is deliberately weak by default so a fresh clone runs; deployment must override it,
    # and the health endpoint reports whether it has.
    jwt_secret: str = Field(default="dev-only-insecure-secret", validation_alias="AV_JWT_SECRET")
    jwt_hours: int = Field(default=8, validation_alias="AV_JWT_HOURS")

    data_dir: str = Field(default="data", validation_alias="AV_DATA_DIR")
    # The zone every calendar question is answered in (ADR 0014): a date filter's day, a statistics
    # bucket, a report period, and the offset on every timestamp the API emits. Storage stays naive
    # UTC; this setting only decides how that instant reads.
    timezone: str = Field(default="Asia/Shanghai", validation_alias="AV_TIMEZONE")
    # Intermediate frames older than this are cleanup candidates (FR-M2-05).
    retention_days: int = Field(default=30, validation_alias="AV_RETENTION_DAYS")
    max_concurrency: int = Field(default=2, validation_alias="AV_MAX_CONCURRENCY")
    detect_interval_ms: int = Field(default=300, validation_alias="AV_DETECT_INTERVAL_MS")
    quality_threshold: int = Field(default=60, validation_alias="AV_QUALITY_THRESHOLD")
    #: The tank's region of interest (P0/P1): a normalised polygon, `AV_TANK_ROI="x1,y1 x2,y2 ..."`.
    #: Empty is the full frame. Boxes whose centre falls outside it are dropped on every path that
    #: produces them - the live socket and the detection queue - so the statistics count only what
    #: is in the tank, and a reflection of the room can no longer be an urchin.
    tank_roi: str = Field(default="", validation_alias="AV_TANK_ROI")
    camera_index: int = Field(default=0, validation_alias="AV_CAMERA_INDEX")
    #: Exposure written to the camera before the exposure is locked. DirectShow units open at whatever
    #: auto-exposure last chose, and the first guess is usually too dark; the capture and rig paths both
    #: pin this value. Measured on the demo bench 11-29: -6 scored 60, -5 74, -4 94, -3 76 (over-exposed).
    camera_exposure: float = Field(default=-4.0, validation_alias="AV_CAMERA_EXPOSURE")
    #: The capture geometry and JPEG quality are the deployment's, not the code's (P0). The demo
    #: camera is opened at 1920x1080 and encoded at quality 60; another bench camera is one variable
    #: away. The quality applies wherever the server encodes a frame itself - the live feed and the
    #: rig verdict path; an uploaded frame is re-encoded by OpenCV's default, as before.
    camera_width: int = Field(default=1920, ge=320, le=4096, validation_alias="AV_CAMERA_WIDTH")
    camera_height: int = Field(default=1080, ge=240, le=2160, validation_alias="AV_CAMERA_HEIGHT")
    frame_jpeg_quality: int = Field(
        default=90, ge=30, le=100, validation_alias="AV_FRAME_JPEG_QUALITY"
    )

    # The rig link (P2-17). Empty port means the link is off: the server runs fine without a board, which
    # is the normal case for everyone who is not at the rig.
    rig_port: str = Field(default="", validation_alias="AV_RIG_PORT")
    rig_baud: int = Field(default=115200, validation_alias="AV_RIG_BAUD")
    #: Which wire carries the rig link (ADR 0016, docs/spec/rig-transport-en.md §11): `serial` over the cable, or
    #: `ble` for the finished rig, which is found by its advertised name and needs no port. Named rather
    #: than a boolean so a third carrier is one value and not a second flag nobody remembers.
    rig_transport: Literal["serial", "ble"] = Field(
        default="serial", validation_alias="AV_RIG_TRANSPORT"
    )
    # The rig requires a keepalive at least every two seconds or it declares itself offline.
    rig_keepalive_seconds: float = Field(default=2.0, validation_alias="AV_RIG_KEEPALIVE_SECONDS")

    # The detection queue pool (architecture §5). Tests disable it so the suite stays deterministic.
    worker_enabled: bool = Field(default=True, validation_alias="AV_WORKER_ENABLED")
    worker_poll_seconds: float = Field(
        default=1.0, ge=0.05, validation_alias="AV_WORKER_POLL_SECONDS"
    )

    # Scheduled capture (P3-13, FR-M2-02, AC-06). Off by default: a timer that writes frames must be
    # turned on on purpose, so a fresh clone and the whole test suite start none. The plan is the
    # deployment's, not a page's - changing it needs a restart - and its progress lives in
    # `sys_param`, not a new table (see `app/schedule.py`).
    schedule_enabled: bool = Field(default=False, validation_alias="AV_SCHEDULE_ENABLED")
    # FR-M2-02's business rule: the minimum interval is five minutes.
    schedule_interval_minutes: int = Field(
        default=10, ge=5, validation_alias="AV_SCHEDULE_INTERVAL_MINUTES"
    )
    schedule_count: int = Field(default=6, ge=1, validation_alias="AV_SCHEDULE_COUNT")
    #: Frames each batch holds (TC-CAP-04's "planned frame count"); one is the honest minimum.
    schedule_frames: int = Field(default=1, ge=1, le=100, validation_alias="AV_SCHEDULE_FRAMES")
    schedule_site: str = Field(default="A3", max_length=32, validation_alias="AV_SCHEDULE_SITE")

    # Demo mode (P3-06). Off by default because its one action deletes the business data: turning it
    # on is a deployment decision, not something a fresh clone gets by accident.
    demo_enabled: bool = Field(default=False, validation_alias="AV_DEMO_ENABLED")

    @field_validator("tank_roi")
    @classmethod
    def _the_roi_must_parse(cls, value: str) -> str:
        """Refuse a polygon at start-up, naming the variable, rather than at the first detection.

        The alternative is a feed that keeps streaming boxes the deployment believes are filtered:
        a typo in one coordinate would silently turn the filter off (or into a line) with nothing
        on screen saying so.
        """
        Roi.parse(value)
        return value

    @property
    def tank_roi_polygon(self) -> Roi:
        """The parsed polygon; `FULL_FRAME` when `AV_TANK_ROI` is empty."""
        return Roi.parse(self.tank_roi)

    @property
    def jwt_secret_is_default(self) -> bool:
        """True when nobody has set a real secret — surfaced by /api/health, never silently."""
        return self.jwt_secret == "dev-only-insecure-secret"


@lru_cache
def get_settings() -> Settings:
    return Settings()
