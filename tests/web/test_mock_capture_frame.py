"""Run the mock capture page's frame assertions in Node (P3-36).

Figure 3 of the traceability matrix shows a running capture session; the mock feed that draws
it is exercised as behaviour by `tests/web/mock_capture_frame.mjs`, the way
`tests/api/live_socket_fallback.mjs` exercises the socket fallback.
"""

import shutil
import subprocess
from pathlib import Path


def test_the_mock_capture_page_draws_a_frame():
    node = shutil.which("node")
    assert node, "Node is required to verify the mock capture page"
    subprocess.run(
        [node, str(Path(__file__).with_name("mock_capture_frame.mjs"))],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
