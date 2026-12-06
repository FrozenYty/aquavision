"""Tests for scripts/wiou.py (P4-02 E3).

The loss is the experiment: the focusing factor must be positive, grow with the centre distance for
the same box size, and the patched forward must produce the two loss terms with the same signature
ultralytics calls and count its calls so the harness can abort a run whose patch never took effect.
Needs torch; skips where it is absent.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import wiou  # noqa: E402


class Fresh:
    delta = 1.0


def test_the_focusing_factor_grows_with_distance() -> None:
    pred = torch.tensor([[0.30, 0.30, 0.50, 0.50]])
    near = torch.tensor([[0.31, 0.31, 0.51, 0.51]])
    far = torch.tensor([[0.55, 0.55, 0.75, 0.75]])

    near_factor = wiou.focusing_factor(pred, near, Fresh)
    far_factor = wiou.focusing_factor(pred, far, Fresh)

    assert float(near_factor) > 0 and float(far_factor) > 0
    assert float(far_factor) > float(near_factor)


def test_the_patch_replaces_the_forward_and_the_terms_are_finite() -> None:
    from ultralytics.utils.loss import BboxLoss

    wiou.patch()
    assert BboxLoss.forward is wiou.patched_forward

    loss = BboxLoss(reg_max=16)
    count = 8
    pred_dist = torch.rand(count, 64)
    pred_bboxes = torch.rand(count, 4) * 0.5
    anchor_points = torch.rand(count, 2)
    target_bboxes = torch.clamp(pred_bboxes + 0.02, 0, 1)
    target_scores = torch.rand(count, 4)
    target_scores_sum = target_scores.sum()
    fg_mask = torch.ones(count, dtype=torch.bool)
    loss_iou, loss_dfl = loss.forward(
        pred_dist,
        pred_bboxes,
        anchor_points,
        target_bboxes,
        target_scores,
        target_scores_sum,
        fg_mask,
        torch.tensor([640.0, 640.0]),
        torch.tensor([8.0, 8.0]),
    )
    assert torch.isfinite(loss_iou) and float(loss_iou) >= 0
    assert torch.isfinite(loss_dfl) and float(loss_dfl) >= 0
    assert wiou.call_count() == 1


def test_the_patched_loss_stays_in_the_original_range() -> None:
    """A (N,) factor against a (N, 1) IoU broadcasts to (N, N) and inflates the loss by N."""
    from ultralytics.utils.loss import BboxLoss

    count = 32
    torch.manual_seed(0)
    corners = torch.rand(count, 2)
    sizes = 0.05 + 0.2 * torch.rand(count, 2)
    pred = torch.cat([corners, corners + sizes], 1).clamp(0, 1)
    target = (pred + (torch.rand(count, 4) - 0.5) * 0.1).clamp(0, 1)
    target[:, 2:] = torch.maximum(target[:, 2:], target[:, :2] + 0.01)
    scores = torch.nn.functional.one_hot(torch.randint(0, 4, (count,)), 4).float()
    args = (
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
    loss = BboxLoss(reg_max=16)
    before = float(wiou._ORIGINAL_FORWARD(loss, *args)[0])
    wiou.patch()
    after = float(loss.forward(*args)[0])
    assert 0.05 * before <= after <= 2.0 * before
