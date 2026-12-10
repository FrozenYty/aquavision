"""Tests for scripts/training/wiou.py (P4-02 E3).

The loss is the experiment, so the tests pin the published formulas rather than a shape: r must be
the paper's non-monotonic beta / (delta * alpha ** (beta - delta)), R_WIoU must use the smallest
enclosing box, and the patched forward must produce ultralytics' two terms, stay in the original
magnitude range and count its calls (the harness aborts a run whose patch never took effect).
Needs torch; skips where it is absent.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts" / "training"))

import wiou  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_state():
    wiou._State.iou_mean = 1.0
    wiou._State.calls = 0


def test_the_focusing_factor_is_the_paper_formula() -> None:
    beta = torch.tensor([0.5, 1.0, 2.0, 3.0, 5.0, 8.0])
    factor = wiou.focusing_factor(beta)
    assert factor.tolist() == pytest.approx([0.8296, 1.2030, 1.2670, 1.0, 0.4617, 0.1077], rel=1e-3)
    assert factor[2] > factor[1] and factor[4] < factor[3]  # non-monotonic by design


def test_the_ratio_uses_the_smallest_enclosing_box() -> None:
    pred = torch.tensor([[0.30, 0.30, 0.50, 0.50]])
    far = torch.tensor([[0.55, 0.55, 0.75, 0.75]])
    expected = torch.exp(torch.tensor(0.125 / 0.405))
    assert float(wiou.ratio(pred, far)) == pytest.approx(float(expected), rel=1e-6)


def synthetic_inputs(count: int = 32):
    torch.manual_seed(0)
    corners = torch.rand(count, 2)
    sizes = 0.05 + 0.2 * torch.rand(count, 2)
    pred = torch.cat([corners, corners + sizes], 1).clamp(0, 1)
    target = (pred + (torch.rand(count, 4) - 0.5) * 0.1).clamp(0, 1)
    target[:, 2:] = torch.maximum(target[:, 2:], target[:, :2] + 0.01)
    scores = torch.nn.functional.one_hot(torch.randint(0, 4, (count,)), 4).float()
    return (
        torch.rand(count, 64),
        pred,
        torch.rand(count, 2),
        target,
        scores,
        scores.sum(),
        torch.ones(count, dtype=torch.bool),
        torch.tensor([640.0, 640.0]),
        torch.tensor([8.0, 8.0]),
    )


def test_the_patch_replaces_the_forward_and_the_terms_are_finite() -> None:
    from ultralytics.utils.loss import BboxLoss

    wiou.patch()
    assert BboxLoss.forward is wiou.patched_forward
    loss_iou, loss_dfl = BboxLoss(reg_max=16).forward(*synthetic_inputs())
    assert torch.isfinite(loss_iou) and float(loss_iou) >= 0
    assert torch.isfinite(loss_dfl) and float(loss_dfl) >= 0
    assert wiou.call_count() == 1


def test_the_running_mean_moves_only_when_gradients_are_enabled() -> None:
    from ultralytics.utils.loss import BboxLoss

    wiou.patch()
    loss = BboxLoss(reg_max=16)
    args = synthetic_inputs()
    with torch.enable_grad():
        before = float(wiou._State.iou_mean)
        loss.forward(*args)
        moved = float(wiou._State.iou_mean)
    assert moved != before
    with torch.no_grad():
        loss.forward(*args)
        assert float(wiou._State.iou_mean) == moved


def test_the_patched_loss_stays_in_the_original_range() -> None:
    """Catches the (N,) factor against a (N, 1) IoU, which broadcasts to (N, N) and inflates by N."""
    from ultralytics.utils.loss import BboxLoss

    loss = BboxLoss(reg_max=16)
    args = synthetic_inputs()
    before = float(wiou._ORIGINAL_FORWARD(loss, *args)[0])
    wiou.patch()
    after = float(loss.forward(*args)[0])
    assert 0.1 * before <= after <= 3.0 * before
