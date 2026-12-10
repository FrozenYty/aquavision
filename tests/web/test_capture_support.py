"""Capture support and per-box feedback run through explicit API outcomes."""

import shutil
import subprocess
from pathlib import Path


def test_capture_support_api_outcomes():
    node = shutil.which("node")
    assert node, "Node is required for capture support tests"
    result = subprocess.run(
        [node, str(Path(__file__).with_name("capture_support.mjs"))],
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
