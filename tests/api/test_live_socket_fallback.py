"""Run the socket fallback's behavioral assertions in Node (P3-12).

The fallback used to be reachable only from the client's start-up timeout. `tests/api/live_socket_fallback.mjs`
drives the real `live.js` with a fake WebSocket, so the close-after-auth path is exercised as code, not
as text; `tests/api/test_live_socket.py` keeps the text-level contract checks of the same file.
"""

import shutil
import subprocess
from pathlib import Path


def test_a_close_after_auth_starts_polling():
    node = shutil.which("node")
    assert node, "Node is required to verify the socket fallback"
    subprocess.run(
        [node, str(Path(__file__).with_name("live_socket_fallback.mjs"))],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
