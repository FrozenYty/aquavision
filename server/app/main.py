"""Application factory and the cross-cutting behaviour (P1-02).

Everything that applies to every request lives here: the request id, the envelope handlers, and the
health check. Routers only receive a session and a user; they never build a response by hand.

The request id is generated here and echoed by `envelope.ok`, so a caller reporting a problem can hand
over the id on screen and the log line is one search away.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import envelope, params
from app.config import get_settings
from app.db import PROJECT_ROOT, engine_from_dsn, resolve_dsn
from app.detector import load_online, load_version
from app.envelope import (
    BAD_PARAM,
    INTERNAL,
    MISSING_PARAM,
    NOT_FOUND,
    STATUS,
    UNAUTHENTICATED,
    ApiError,
    request_id_ctx,
)
from app.envelope import (
    envelope as build,
)
from app.rig.wiring import build_link
from app.routers import (
    auth,
    capture,
    datasets,
    demo,
    detect,
    experiments,
    feedback,
    hard_samples,
    live,
    models,
    reports,
    review,
    species,
    stats,
    system,
    tasks,
    users,
)
from app.routers.capture import MAX_BODY_BYTES
from app.schedule import Scheduler
from app.vision.roi import FULL_FRAME
from app.worker import Worker

log = logging.getLogger("aquavision")

ROUTERS = (
    auth.router,
    users.router,
    capture.router,
    tasks.router,
    detect.router,
    experiments.router,
    review.router,
    hard_samples.router,
    feedback.router,
    datasets.router,
    stats.router,
    reports.router,
    models.router,
    species.router,
    system.router,
    demo.router,
    live.router,
)


async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[JSONResponse]]
) -> JSONResponse:
    """Give every request an id, put it on the context, and echo it in the header."""
    request_id = f"req-{uuid.uuid4().hex[:8]}"
    token = request_id_ctx.set(request_id)
    request.state.request_id = request_id
    try:
        # The declared body ceiling (P3-26) is enforced from the header, before the body is read or
        # parsed: a hundred-megabyte JSON must cost the process nothing to refuse.
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
            return JSONResponse(
                status_code=STATUS[BAD_PARAM],
                content=build(
                    BAD_PARAM,
                    f"请求体超过上限：{declared} 字节 > {MAX_BODY_BYTES} 字节（声明的上限），已拒绝",
                ),
                headers={"X-Request-Id": request_id},
            )
        response = await call_next(request)
    finally:
        request_id_ctx.reset(token)
    response.headers["X-Request-Id"] = request_id
    return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the online model, start the detection pool, the capture schedule and the rig link.

    A model that cannot be loaded must not stop the API: the detector is absent, the reason is kept
    on `app.state.detector_error`, and only the detection routes answer it.
    """
    detector = None
    detector_error = None
    try:
        detector, detector_error = load_online(app.state.session_factory, get_settings())
    except Exception as exc:  # noqa: BLE001 - e.g. the database is unreachable at start-up
        detector_error = f"在线模型加载失败：{type(exc).__name__}: {exc}"
        log.exception("could not load the online detector")
    if detector_error:
        log.warning("detection unavailable: %s", detector_error)
    app.state.detector = detector
    app.state.detector_error = detector_error

    worker = None
    if getattr(app.state, "worker_enabled", False):
        worker = Worker(
            app.state.session_factory,
            workers=getattr(app.state, "max_concurrency", 1),
            poll_seconds=getattr(app.state, "worker_poll_seconds", 1.0),
            detector=detector,
            unavailable_reason=detector_error,
            # The operator's limit, read at each claim rather than fixed at start-up (ADR 0015).
            limit=lambda: params.effective(app.state.session_factory, "max_concurrency"),
            # The tank polygon is deployment geometry, not an operator preference: it is parsed once
            # when the app is built and every stored box passes it (`app/vision/roi.py`).
            roi=getattr(app.state, "tank_roi", FULL_FRAME),
        )
        worker.start()
        app.state.worker = worker
    # The capture schedule is a second timer beside the queue (FR-M2-02, AC-06). It is off unless the
    # deployment turned it on, so a fresh clone starts none, and it owns its progress in `sys_param`.
    scheduler = None
    if getattr(app.state, "schedule_enabled", False):
        scheduler = Scheduler(app.state.session_factory)
        scheduler.start()
        app.state.scheduler = scheduler

    # The rig link is started last and stopped first: a panel that asks for a frame while the
    # database is gone would produce a verdict nobody can store. `build_link` owns the decision: it
    # returns None when no wire is configured, and a BLE link needs no port (ADR 0016), so gating on
    # `rig_port` here started nothing at all for `AV_RIG_TRANSPORT=ble`.
    def on_rig_trigger(quality, jpeg) -> None:
        """Persist and queue one hardware-button frame after its panel verdict has been sent."""
        from app.rig.ingest import ingest_trigger

        try:
            ingest_trigger(app.state.session_factory, get_settings(), quality, jpeg)
        except Exception:  # noqa: BLE001 - the panel has its answer; the log keeps the failure
            log.exception("rig: trigger frame could not be stored")

    link = build_link(get_settings(), app.state.session_factory, on_trigger=on_rig_trigger)
    app.state.rig_link = link
    if link is not None:
        link.start()
        # The verdict camera is opened lazily on the first physical trigger. Warming it here held a
        # DirectShow handle from start-up; closing that handle when the page opened its live preview
        # raced with the DSHOW open and could end the process. The four-second trigger budget is hit
        # only by the first press on a cold camera, which is the right trade for a stable live page.

    try:
        yield
    finally:
        if link is not None:
            link.stop()
        if scheduler is not None:
            scheduler.stop()
        if worker is not None:
            worker.stop()


#: The one format the application writes; uvicorn keeps its own for the access log.
LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


class RequestIdFilter(logging.Filter):
    """Append the request id in force to every record that reaches a handler (contract §1).

    The id already travels in the context, in the response envelope and in `X-Request-Id`, but a
    caller who reports a failure still could not find the matching log line: no record carried it.
    A filter is used rather than a formatter because uvicorn configures its own handlers and the root
    handlers may already exist (`basicConfig` is a no-op then); appending to the record's message
    reaches both without either handler having to learn a new format string.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        request_id = request_id_ctx.get()
        if request_id and not getattr(record, "request_id_attached", False):
            record.msg = f"{record.getMessage()} [req={request_id}]"
            record.args = None
            record.request_id_attached = True
        return True


def install_request_id_logging() -> None:
    """Put the filter on every root handler, including one that already existed when app was built."""
    for handler in logging.getLogger().handlers:
        if not any(isinstance(item, RequestIdFilter) for item in handler.filters):
            handler.addFilter(RequestIdFilter())


def create_app() -> FastAPI:
    # The application's own loggers have to be visible at INFO, because a hardware link that starts and
    # says nothing looks exactly like a link that never started. Uvicorn configures its own loggers and
    # leaves the root alone, so one root handler here is what makes `app.*` appear in the terminal.
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    install_request_id_logging()

    settings = get_settings()
    app = FastAPI(
        title="AquaVision",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    dsn = resolve_dsn(settings.db_dsn)
    if dsn.startswith("sqlite:///"):
        Path(dsn.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = engine_from_dsn(dsn)
    app.state.engine = engine
    app.state.session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    # The comparison route loads a second, named version through this seam (P4-10). Tests replace it
    # with a fake factory, so two detectors run on one frame without ultralytics installed.
    app.state.model_loader = load_version
    app.state.dsn = dsn

    # P0: one capture owner at a time, and the rig told with `CMD CAPTURE` / `CMD READY`. The link is
    # read lazily because the registry is built before the lifespan starts it (and tests build no link).
    from app.capture_ownership import CaptureOwnership

    app.state.capture_ownership = CaptureOwnership(lambda: getattr(app.state, "rig_link", None))

    def probe_camera() -> None:
        """Open and close the camera once; a device that cannot open fails the session open."""
        from app.vision.capture import CameraSource, CaptureError

        index = params.effective(app.state.session_factory, "camera_index", settings)
        try:
            source = CameraSource(index=index)
            source.open()
            source.close()
        except CaptureError as err:
            raise ApiError(INTERNAL, f"相机不可用：{err}") from err

    app.state.camera_probe = probe_camera
    app.state.worker_enabled = settings.worker_enabled
    app.state.worker_poll_seconds = settings.worker_poll_seconds
    app.state.max_concurrency = settings.max_concurrency
    app.state.schedule_enabled = settings.schedule_enabled
    # Parsed at start-up, where `Settings` already refused a polygon that does not make sense.
    app.state.tank_roi = settings.tank_roi_polygon

    app.middleware("http")(request_context)

    @app.exception_handler(ApiError)
    async def on_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=build(exc.code, exc.message))

    @app.exception_handler(OperationalError)
    @app.exception_handler(InterfaceError)
    async def on_database_unavailable(_: Request, exc: Exception) -> JSONResponse:
        """A database that cannot be reached is not an unknown bug: say so, and name what to fix.

        `OperationalError` is what sqlite and PostgreSQL raise when the database cannot be opened or a
        connection drops mid-request; `InterfaceError` is the driver's "connection is closed". Before
        this handler they fell through to the generic 500 and the caller read "服务器内部错误", which
        tells an operator nothing about the database. The traceback still goes to the log; the caller
        gets the contract's server-error code and the setting to check.
        """
        log.exception("database unavailable", exc_info=exc)
        return JSONResponse(
            status_code=STATUS[INTERNAL],
            content=build(
                INTERNAL,
                "数据库无法连接，本次请求没有完成。请确认数据库已启动、DB_DSN 指向正确的地址，"
                "然后重试。",
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def on_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Report the schema's own distinction: a field that is absent, or one that is invalid.

        Every rejection used to answer `40001 MISSING_PARAM`, so a value the caller had sent but that
        failed its range was reported as a value they had not sent, and `40002` was defined but never
        reached from validation (PLAN P4-05). Pydantic's error type carries the distinction; only
        `missing` is the missing-parameter case.
        """
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
        if first.get("type") == "missing":
            code, said = MISSING_PARAM, "缺少参数"
        else:
            code, said = BAD_PARAM, "参数有误"
        message = f"{said}：{field}" if field else said
        return JSONResponse(status_code=STATUS[code], content=build(code, message))

    @app.exception_handler(StarletteHTTPException)
    async def on_http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 401:
            return JSONResponse(status_code=401, content=build(UNAUTHENTICATED, "请先登录"))
        if exc.status_code == 404:
            return JSONResponse(status_code=404, content=build(NOT_FOUND, "接口不存在"))
        return JSONResponse(status_code=exc.status_code, content=build(BAD_PARAM, str(exc.detail)))

    @app.exception_handler(Exception)
    async def on_unexpected(_: Request, exc: Exception) -> JSONResponse:
        # Never a bare 500 with a stack trace: the detail goes to the log, the code to the caller.
        log.exception("unhandled error", exc_info=exc)
        return JSONResponse(status_code=STATUS[INTERNAL], content=build(INTERNAL, "服务器内部错误"))

    @app.get("/api/health")
    def health() -> dict[str, object]:
        """Liveness and the facts a deployer needs: database, secret, mounted routes, the rig link."""
        try:
            with app.state.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            database = "ok"
        except SQLAlchemyError as err:
            database = f"unavailable: {type(err).__name__}"

        # P3-24: the page has to say whether the rig is there and whether the gap is a gap. `None`
        # means no wire is configured at all, which is different from "configured and away".
        link = getattr(app.state, "rig_link", None)
        rig = None if link is None else {"connected": bool(link.connected), "gap": bool(link.gap)}

        return envelope.ok(
            {
                "status": "ok" if database == "ok" else "degraded",
                "database": database,
                # Included routers are nested, so counting `app.routes` counts wrappers.
                "routes": sum(len(router.routes) for router in ROUTERS) + 1,
                "contract_routes": 54,
                "jwt_secret_is_default": settings.jwt_secret_is_default,
                "rig": rig,
                # P0: who owns the capture right now, and whether the rig is being told to show CAP.
                "capture": (
                    ownership.status()
                    if (ownership := getattr(app.state, "capture_ownership", None)) is not None
                    else {"owner": None, "capturing": False}
                ),
            }
        )

    for router in ROUTERS:
        app.include_router(router)

    # The backend serves the pages as well as the API, so a browser has one origin for both. Without this
    # the frontend's relative `/api` calls went to whichever static server was serving the pages and came
    # back as "interface not found" - a proxy was assumed and never committed, so a newcomer needed two
    # terminals, two ports and a proxy to see a page talk to the API.
    @app.get("/", include_in_schema=False)
    def index() -> RedirectResponse:
        return RedirectResponse(url="/templates/login.html")

    web_root = PROJECT_ROOT / "web"
    if web_root.is_dir():
        app.mount("/", StaticFiles(directory=web_root, html=True), name="web")
    return app


app = create_app()
