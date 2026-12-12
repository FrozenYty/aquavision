"""The remote-capture protocol between the web page and the rig.

`CMD CAPTURE` lets the capture page own a shot: the panel shows CAPTURING without an `EVT TRIGGER`,
the rig's four-second timeout is suspended, and the panel returns to READY on `CMD READY`, on a
verdict, on a physical press, or when the link goes away.

`protocol.cpp` includes Arduino headers, so it cannot run on the host; this file holds the source of
the four places a wrong edit would break, the way `tests/test_rig_presentation.py` holds the state
machine to its table. The firmware job in CI is what proves it still compiles.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "firmware" / "main" / "src"
STATE = (SRC / "rig_state.h").read_text(encoding="utf-8")
PROTOCOL = (SRC / "protocol.cpp").read_text(encoding="utf-8")
MAIN = (SRC / "main.cpp").read_text(encoding="utf-8")
README = (REPO / "firmware" / "README.md").read_text(encoding="utf-8")


def _between(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    return text[begin : text.index(end, begin)]


def test_the_state_carries_the_remote_flag() -> None:
    assert "bool remoteCapture = false;" in STATE


def test_capture_marks_a_remote_capture_without_a_trigger() -> None:
    block = _between(PROTOCOL, 'strcmp(command, "CAPTURE")', 'strcmp(command, "READY")')
    assert "state.screen = rig::Screen::Capturing;" in block
    assert "state.score = -1;" in block
    assert "state.verdictAt = 0;" in block
    assert "state.remoteCapture = true;" in block
    assert "emitScreen(state)" in block
    # The trigger is the button's event; a remote capture must not fake one.
    assert "emitTrigger" not in block


def test_ready_clears_the_remote_capture_and_returns_idle() -> None:
    block = _between(PROTOCOL, 'strcmp(command, "READY")', 'strcmp(command, "SCAN")')
    assert "state.remoteCapture = false;" in block
    assert "state.screen = rig::Screen::Ready;" in block
    assert "emitScreen(state)" in block


def test_a_verdict_ends_the_remote_capture() -> None:
    block = _between(PROTOCOL, "bool handleResult", "void handleLine")
    assert "state.remoteCapture = false;" in block


def test_the_rig_timeout_is_suspended_while_the_pc_owns_the_shot() -> None:
    block = _between(MAIN, "void serviceCaptureTimeout", "void serviceVerdictTimeout")
    guard = block.index("if (state.remoteCapture)")
    timeout = block.index("cfg::CAPTURE_TIMEOUT_MS")
    assert guard < timeout, "the remote guard must return before the timeout is compared"


def test_a_press_takes_local_control_back_and_does_not_capture() -> None:
    block = _between(MAIN, "void serviceButton", "void serviceCaptureTimeout")
    press = block.index("if (state.remoteCapture)")
    capture = block.index("state.screen = rig::Screen::Capturing;")
    guard = block[press:capture]
    assert press < capture, "the remote guard must run before the capture starts"
    assert "state.remoteCapture = false;" in guard
    # Leaving the face on CAPTURING would let the four-second timeout paint a false RETAKE.
    assert "state.screen = rig::Screen::Ready;" in guard
    assert "emitScreen(state)" in guard


def test_a_lost_link_returns_a_remote_capture_to_idle() -> None:
    block = _between(MAIN, "void serviceLink", "void servicePresentation")
    reset = block.index("state.remoteCapture = false;")
    assert block.index("state.screen = rig::Screen::Ready;") > reset
    assert "emitScreen(state)" in block[reset:]


def test_the_readme_documents_the_test_command() -> None:
    assert "CMD CAPTURE" in README
    assert "remoteCapture" in README
