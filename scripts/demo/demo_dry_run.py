"""Run P4-20 against a disposable server and a clean Chromium profile."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import httpx
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
SCREENS = {
    "capture": ("#live img", "#btn-close"),
    "result-detail": ("#stage img", "#btn-review"),
    "review": ("#viewport img", "#btn-submit"),
    "stats": ("#chart-trend svg", "#basis"),
    "reports": ("#preview h3", "#btn-generate"),
}
ERROR = re.compile(r"^.*?\b(?:ERROR|CRITICAL)(?:\s|:)", re.MULTILINE)
NO_RENDER = ".av-stage-blank, .av-state.is-error"
MOCK = ".av-proto-badge, #demo-note:not([hidden])"


class BrowserUnavailable(RuntimeError):
    """Chromium never opened a debugging port."""


def browser_binary() -> str | None:
    for name in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        if binary := shutil.which(name):
            return binary
    for root in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES")):
        if root:
            for suffix in (
                "Microsoft/Edge/Application/msedge.exe",
                "Google/Chrome/Application/chrome.exe",
            ):
                if (binary := Path(root) / suffix).is_file():
                    return str(binary)
    return None


@contextmanager
def process(args, **options):
    child = subprocess.Popen(args, **options)
    try:
        yield child
    finally:
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def wait_for(probe, timeout=20, *, step="render"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := probe():
            return result
        time.sleep(0.04)
    raise TimeoutError(f"{step} deadline elapsed")


class Page:
    def __init__(self, ws):
        self.ws = ws
        self.serial = 0
        self.events = []
        for domain in ("Page", "Network", "Runtime", "Log"):
            self.call(f"{domain}.enable")
        self.call("Network.setCacheDisabled", cacheDisabled=True)

    def call(self, method, **params):
        self.serial += 1
        self.ws.send(json.dumps({"id": self.serial, "method": method, "params": params}))
        deadline = time.monotonic() + 5
        while True:
            message = json.loads(self.ws.recv(timeout=max(0, deadline - time.monotonic())))
            if message.get("id") == self.serial:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})
            self.events.append(message)

    def js(self, expression):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True)
        return result.get("result", {}).get("value")

    def click(self, selector):
        point = self.js(f"""(() => {{
            const el = document.querySelector({json.dumps(selector)});
            el.scrollIntoView({{block: 'center'}});
            const r = el.getBoundingClientRect();
            const x = r.left + r.width / 2, y = r.top + r.height / 2;
            return el.contains(document.elementFromPoint(x, y)) ? {{x, y}} : null;
        }})()""")
        if point is None:
            raise RuntimeError(f"click target obstructed: {selector}")
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, button="left", clickCount=1, **point)


@contextmanager
def browser(binary, work, width=1920, height=1080):
    profile = work / "browser"
    flags = (
        "--headless=new --disable-background-networking --no-first-run --remote-debugging-port=0"
    )
    resolver = "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"
    command = [binary, *flags.split(), resolver, f"--user-data-dir={profile}", "about:blank"]
    startup_log = work / "browser-startup.log"
    with (
        startup_log.open("wb") as error_out,
        process(command, stdout=subprocess.DEVNULL, stderr=error_out) as child,
    ):
        marker = profile / "DevToolsActivePort"

        def debug_port():
            if child.poll() is not None:
                raise BrowserUnavailable(f"Chromium exited with status {child.returncode}")
            return marker.read_text().splitlines() if marker.exists() else None

        try:
            port = wait_for(debug_port, step="browser startup")[0]
        except (BrowserUnavailable, TimeoutError) as exc:
            lines = startup_log.read_text(encoding="utf-8", errors="replace").splitlines()
            reason = " / ".join(lines[-3:]) if lines else "no CDP port or browser diagnostics"
            raise BrowserUnavailable(f"{exc}: {reason}") from exc
        targets = httpx.get(f"http://127.0.0.1:{port}/json/list", timeout=3, trust_env=False).json()
        target = next(t for t in targets if t["type"] == "page")
        with connect(target["webSocketDebuggerUrl"], proxy=None, open_timeout=5) as ws:
            page = Page(ws)
            page.call(
                "Emulation.setDeviceMetricsOverride",
                width=width,
                height=height,
                deviceScaleFactor=1,
                mobile=False,
            )
            yield page


def visible(page, selector):
    return page.js(
        f"[...document.querySelectorAll({json.dumps(selector)})]"
        ".some(e => e.getClientRects().length && (!('naturalWidth' in e) || e.naturalWidth))"
    )


def traffic(events, origin):
    urls, errors, broken, requests = set(), [], [], {}
    host = urlsplit(origin).netloc
    for event in events:
        method, data = event.get("method"), event.get("params", {})
        if method in ("Network.requestWillBeSent", "Network.webSocketCreated"):
            url = data.get("url") or data["request"]["url"]
            requests[data["requestId"]] = url
            parts = urlsplit(url)
            if parts.scheme not in ("data", "blob"):
                urls.add(f"{parts.scheme}://{parts.netloc}")
            if parts.scheme not in ("data", "blob") and (
                parts.netloc != host or parts.scheme not in ("http", "ws")
            ):
                broken.append(f"off-origin request: {url}")
        if method == "Network.responseReceived" and data["response"]["status"] >= 400:
            broken.append(f"HTTP {data['response']['status']}: {data['response']['url']}")
        if method == "Network.loadingFailed" and not data.get("canceled"):
            broken.append(f"{data['errorText']}: {requests.get(data['requestId'], 'request')}")
        if method == "Runtime.exceptionThrown":
            detail = data["exceptionDetails"]
            errors.append(detail.get("exception", {}).get("description", detail["text"]))
        if method == "Runtime.consoleAPICalled" and data["type"] in ("error", "assert"):
            errors.append(
                " ".join(str(a.get("value", a.get("description", ""))) for a in data["args"])
            )
        if method == "Log.entryAdded" and data["entry"]["level"] == "error":
            errors.append(data["entry"]["text"])
    return sorted(urls), errors, broken


def log_errors(log):
    return [line for line in log.splitlines() if ERROR.match(line)]


def inspect_screen(
    page, origin, name, selector, *, timeout=20, log=lambda: "", start_capture=False
):
    failures, clicks, rendered = [], 0, None
    start = time.monotonic()
    initial_log = len(log())
    page.events.clear()

    def remaining():
        return timeout - (time.monotonic() - start)

    def on_screen():
        return page.js(f"location.pathname.endsWith('/{name}.html')")

    try:
        page.call("Page.navigate", url=f"{origin}/templates/home.html")
        link = f'a[href="{name}.html"]'
        wait_for(
            lambda: page.js("location.pathname.endsWith('/home.html')") and visible(page, link),
            remaining(),
        )
        page.click(link)
        clicks = 1
        if start_capture:
            # The button exists in the HTML before the page module imports finish; clicking it too
            # early does nothing and the live frame never arrives. Wait for the handler to be bound.
            wait_for(
                lambda: (
                    on_screen()
                    and visible(page, "#btn-open")
                    and page.js("document.readyState === 'complete'")
                    and page.js("typeof document.querySelector('#btn-open').onclick === 'function'")
                ),
                remaining(),
            )
            page.click("#btn-open")

        def ready():
            return (
                on_screen()
                and visible(page, selector)
                and not visible(page, ".spinner-border")
                and page.js(
                    "document.readyState === 'complete' && document.fonts.status === 'loaded'"
                )
            )

        wait_for(ready, remaining())
        rendered = round(time.monotonic() - start, 3)
        if remaining() <= 0:
            failures.append(f"render exceeded the {timeout} second limit")
    except TimeoutError:
        failures.append(
            f"required content not rendered: {selector}"
            if clicks
            else "overview link not reachable"
        )
    except RuntimeError as exc:
        failures.append(str(exc))
    mocked = visible(page, MOCK) or bool(page.js("sessionStorage.getItem('av_mock') === '1'"))
    placeholder = visible(page, NO_RENDER) or (
        name == "capture" and not visible(page, "#live img") and visible(page, "#live.av-empty")
    )
    if mocked:
        failures.append("mock content is visible or enabled")
    if placeholder:
        failures.append("placeholder or failed content is visible")
    # Let render-turn resource events reach CDP before taking the final snapshot.
    time.sleep(0.15)
    page.js("document.readyState")
    origins, console, broken = traffic(page.events, origin)
    server_errors = log_errors(log()[initial_log:])
    if console:
        failures.append("browser console reported errors")
    if server_errors:
        failures.append("server logged errors")
    return dict(
        screen=name,
        clicks=clicks,
        render_seconds=rendered,
        mock=mocked,
        placeholder=placeholder,
        origins=origins,
        console_errors=console,
        server_errors=server_errors,
        failures=failures + broken,
    )


def keyboard_probe(page, selector):
    for _ in range(80):
        page.call(
            "Input.dispatchKeyEvent", type="keyDown", key="Tab", code="Tab", windowsVirtualKeyCode=9
        )
        if page.js(f"document.activeElement?.matches({json.dumps(selector)})"):
            focus = page.js("""(() => {
                const style = getComputedStyle(document.activeElement);
                return style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0 ||
                    style.boxShadow !== 'none';
            })()""")
            return dict(control=selector, tab_reachable=True, visible_focus=focus)
    return dict(control=selector, tab_reachable=False, visible_focus=False)


def write_report(output, rows, *, error=None, skipped=None, server_errors=()):
    failed = error or server_errors or any(row["failures"] for row in rows)
    status = "skipped" if skipped else "failed" if failed else "passed"
    report = dict(
        status=status, error=error, skip_reason=skipped, server_errors=server_errors, screens=rows
    )
    output.mkdir(parents=True, exist_ok=True)
    (output / "demo-dry-run.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    header = "Screen | Clicks | Render s | Mock | Placeholder | Console errors | Server errors | Origins | Failures"
    lines = [f"# Demo dry run ({status})", "", header, " | ".join(["---"] * 9)]
    for row in rows:
        seconds = row["render_seconds"]
        duration = f"{seconds:.3f}" if seconds is not None else "timeout"
        fields = [row["screen"], row["clicks"], duration, row["mock"], row["placeholder"]]
        fields.extend([len(row["console_errors"]), len(row["server_errors"])])
        fields.extend([", ".join(row["origins"]), ", ".join(row["failures"])])
        lines.append(" | ".join(str(value).replace("|", "\\|") for value in fields))
    lines.extend(["", *(reason for reason in (error, skipped, *server_errors) if reason)])
    lines.extend(["", "## Keyboard defects"])
    for row in rows:
        keys = row.get("keyboard")
        if keys and (not keys["tab_reachable"] or not keys["visible_focus"]):
            lines.append(
                f"- {row['screen']}: {keys['control']} is unreachable by Tab or lacks visible focus."
            )
    lines.append("- Enter activation was not exercised.")
    markdown = "\n".join(lines) + "\n"
    (output / "demo-dry-run.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    return {"passed": 0, "failed": 1, "skipped": 77}[status]


def seed_frame(client, path, password, call):
    credentials = {"username": "admin", "password": password}
    token = call(client, "POST", "/api/auth/login", json=credentials)["token"]
    session = call(client, "POST", "/api/capture/sessions", token=token, json={})["session_id"]
    frame = {"point_code": "A3", "image_b64": base64.b64encode(path.read_bytes()).decode()}
    call(client, "POST", f"/api/capture/sessions/{session}/frames", token=token, json=frame)
    call(client, "POST", f"/api/capture/sessions/{session}/close", token=token)


def run(binary, work, args, rows, log):
    from demo import StepFailed, call

    password = secrets.token_urlsafe(18)
    env = {
        **os.environ,
        "DB_DSN": f"sqlite:///{(work / 'demo.db').as_posix()}",
        "AV_DATA_DIR": str(work / "data"),
        "AV_WORKER_ENABLED": "0",
        "AV_SCHEDULE_ENABLED": "0",
        "AV_RIG_PORT": "",
        "AV_RIG_TRANSPORT": "serial",
        "AV_DEMO_ENABLED": "0",
        "AV_JWT_SECRET": secrets.token_hex(32),
        "PYTHONUTF8": "1",
    }
    if args.camera_index is not None:
        env["AV_CAMERA_INDEX"] = str(args.camera_index)
    init = subprocess.run(
        [sys.executable, "scripts/maintenance/init_db.py", "--admin-password", password],
        cwd=ROOT,
        env=env,
        capture_output=True,
        timeout=30,
    )
    if init.returncode:
        raise RuntimeError(
            f"init_db exited {init.returncode}: {init.stderr.decode('utf-8', 'replace')}"
        )
    uvicorn = "-m uvicorn app.main:app --app-dir server --host 127.0.0.1 --port 0"
    command = [sys.executable, *uvicorn.split()]

    def server_log():
        return log.read_text(encoding="utf-8", errors="replace")

    with (
        log.open("wb") as stream,
        process(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT) as app,
    ):

        def address():
            if app.poll() is not None:
                raise RuntimeError(f"server exited during startup ({app.returncode})")
            return re.search(r"Uvicorn running on (http://127\.0\.0\.1:\d+)", server_log())

        origin = wait_for(address, 30, step="server startup")[1]
        try:
            with httpx.Client(base_url=origin, timeout=5, trust_env=False) as client:
                if call(client, "GET", "/api/health")["database"] != "ok":
                    raise RuntimeError("scratch database failed its health check")
                if args.frame:
                    seed_frame(client, args.frame, password, call)
        except StepFailed as exc:
            raise RuntimeError(str(exc)) from exc

        with browser(binary, work, args.width, args.height) as page:
            page.call("Page.navigate", url=f"{origin}/templates/login.html")
            wait_for(
                lambda: (
                    page.js("document.readyState === 'complete'") and visible(page, "#btn-login")
                ),
                step="sign-in form",
            )
            page.js(
                f"document.querySelector('#account').value='admin';"
                f"document.querySelector('#password').value={json.dumps(password)};"
            )
            page.click("#btn-login")
            wait_for(lambda: page.js("location.pathname.endsWith('/home.html')"), step="sign-in")
            for name, (selector, control) in SCREENS.items():
                row = inspect_screen(
                    page,
                    origin,
                    name,
                    selector,
                    log=server_log,
                    start_capture=name == "capture" and args.camera_index is not None,
                )
                row["keyboard"] = keyboard_probe(page, control)
                rows.append(row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Edge/Chrome/Chromium executable")
    parser.add_argument(
        "--frame", type=Path, help="Recorded JPEG to ingest through the capture API"
    )
    parser.add_argument("--camera-index", type=int, help="Start live capture on this demo camera")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--output", type=Path, default=ROOT / "data/demo-dry-run")
    args = parser.parse_args()
    binary = args.browser or browser_binary()
    if not binary:
        reason = "Edge, Chrome or Chromium is required for P4-20"
        return (
            write_report(args.output, [], skipped=reason)
            if os.environ.get("CI")
            else write_report(args.output, [], error=reason)
        )
    rows, error, skipped = [], None, None
    with TemporaryDirectory(prefix="aquavision-drill-") as scratch:
        work = Path(scratch)
        log = work / "server.log"
        try:
            run(binary, work, args, rows, log)
        except BrowserUnavailable as exc:
            if os.environ.get("CI"):
                skipped = str(exc)
            else:
                error = str(exc)
        except (RuntimeError, OSError, httpx.HTTPError, subprocess.SubprocessError) as exc:
            error = (
                f"Setup or browser failed after {len(rows)} screens ({type(exc).__name__}): {exc}"
            )
        server_errors = (
            log_errors(log.read_text(encoding="utf-8", errors="replace")) if log.exists() else []
        )
    return write_report(
        args.output, rows, error=error, skipped=skipped, server_errors=server_errors
    )


if __name__ == "__main__":
    sys.exit(main())
