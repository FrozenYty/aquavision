"""A real Chromium page must fail the drill when its main content goes missing."""

import importlib.util
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest


def test_a_broken_page_fails_the_browser_drill(tmp_path):
    path = Path(__file__).resolve().parents[2] / "scripts/demo/demo_dry_run.py"
    spec = importlib.util.spec_from_file_location("demo_dry_run", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # A Windows Edge launcher can exit before its Chromium child opens the CDP port.
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    binary = str(chrome) if os.name == "nt" and chrome.is_file() else module.browser_binary()
    if not binary and os.environ.get("CI"):
        pytest.skip("P4-20 browser fixture requires Edge, Chrome or Chromium")
    assert binary, "P4-20 requires Edge, Chrome or Chromium on rehearsal machines"

    class Pages(BaseHTTPRequestHandler):
        def do_GET(self):
            pages = {
                "/templates/home.html": '<a href="good.html">Good</a><a href="bad.html">Bad</a>',
                "/templates/good.html": '<main id="content">Ready</main>',
                "/templates/bad.html": "<main>Missing the required element</main>",
            }
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(pages.get(self.path, "").encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Pages) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            with module.browser(binary, tmp_path) as page:
                good = module.inspect_screen(page, origin, "good", "#content", timeout=2)
                bad = module.inspect_screen(page, origin, "bad", "#content", timeout=2)
                if os.name == "nt":
                    page.call("Browser.close")
            assert good["failures"] == []
            assert good["clicks"] == bad["clicks"] == 1
            assert bad["failures"] == ["required content not rendered: #content"]
            assert module.write_report(tmp_path, [good, bad]) == 1
        except module.BrowserUnavailable as exc:
            if os.environ.get("CI"):
                pytest.skip(f"P4-20 browser cannot launch on this runner: {exc}")
            raise
        finally:
            server.shutdown()
            thread.join()
