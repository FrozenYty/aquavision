"""WIoU v3 box loss (P4-02 E3, SRS AR-03).

Replaces the CIoU term of ultralytics' `BboxLoss` with Wise-IoU v3: the IoU loss of a prediction is
weighted by a dynamic focusing factor built from the distance between the prediction and target
centres relative to the enclosing box, normalised by a running mean of that ratio. Low-quality
predictions are focused on without a hand-set threshold; the DFL term is untouched.

The patch is process-wide and is installed by `train_experiment.py` before training when the config
says `loss: wiou`. `call_count()` lets the harness prove the patched forward actually ran: it is
checked after the first epoch, and a run whose patch never took effect is aborted instead of being
reported as a WIoU result.

Usage:
    from wiou import patch
    patch()
"""

from __future__ import annotations

import torch
from ultralytics.utils.loss import BboxLoss, bbox2dist
from ultralytics.utils.metrics import bbox_iou

ALPHA = 1.9
MOMENTUM = 0.9

#: The CIoU forward this module replaces; kept so tests can compare against the untouched loss.
_ORIGINAL_FORWARD = BboxLoss.forward


class _State:
    """The running mean of the distance ratio and the call count; one per process."""

    delta = 1.0
    calls = 0


def focusing_factor(
    pred: torch.Tensor, target: torch.Tensor, state: _State = _State
) -> torch.Tensor:
    """WIoU v3's r: beta / (delta * alpha), with beta in [0, 1] and delta a running mean."""
    pred_cx, pred_cy = (pred[:, 0] + pred[:, 2]) / 2, (pred[:, 1] + pred[:, 3]) / 2
    target_cx, target_cy = (target[:, 0] + target[:, 2]) / 2, (target[:, 1] + target[:, 3]) / 2
    distance = (pred_cx - target_cx) ** 2 + (pred_cy - target_cy) ** 2
    width = (torch.max(pred[:, 0], target[:, 0]) - torch.min(pred[:, 2], target[:, 2])).abs()
    height = (torch.max(pred[:, 1], target[:, 1]) - torch.min(pred[:, 3], target[:, 3])).abs()
    beta = (distance / (width**2 + height**2 + 1e-7)).clamp(0.0, 1.0)
    with torch.no_grad():
        state.delta = (1.0 - MOMENTUM) * state.delta + MOMENTUM * float(beta.mean())
    return beta.detach() / (state.delta * ALPHA)


def patched_forward(
    self,
    pred_dist: torch.Tensor,
    pred_bboxes: torch.Tensor,
    anchor_points: torch.Tensor,
    target_bboxes: torch.Tensor,
    target_scores: torch.Tensor,
    target_scores_sum: torch.Tensor,
    fg_mask: torch.Tensor,
    imgsz: torch.Tensor,
    stride: torch.Tensor,
) -> tuple[torch.Tensor, torch.Tensor]:
    """The original forward with the CIoU term replaced by WIoU v3; DFL is copied unchanged."""
    _State.calls += 1
    fg_mask = fg_mask.nonzero(as_tuple=True)
    weight = target_scores[fg_mask].sum(-1, keepdim=True)
    iou = bbox_iou(pred_bboxes[fg_mask], target_bboxes[fg_mask], xywh=False, CIoU=False)
    # bbox_iou returns (N, 1); a (N,) factor would broadcast to (N, N) and inflate the sum by N.
    factor = focusing_factor(pred_bboxes[fg_mask], target_bboxes[fg_mask]).unsqueeze(-1)
    loss_iou = (factor * (1.0 - iou) * weight).sum() / target_scores_sum

    if self.dfl_loss:
        target_ltrb = bbox2dist(anchor_points, target_bboxes, self.dfl_loss.reg_max - 1)
        loss_dfl = (
            self.dfl_loss(pred_dist[fg_mask].view(-1, self.dfl_loss.reg_max), target_ltrb[fg_mask])
            * weight
        )
        loss_dfl = loss_dfl.sum() / target_scores_sum
    else:
        target_ltrb = bbox2dist(anchor_points, target_bboxes)
        target_ltrb = target_ltrb * stride
        target_ltrb[..., 0::2] /= imgsz[1]
        target_ltrb[..., 1::2] /= imgsz[0]
        pred_dist = pred_dist * stride
        pred_dist[..., 0::2] /= imgsz[1]
        pred_dist[..., 1::2] /= imgsz[0]
        loss_dfl = (
            torch.nn.functional.l1_loss(
                pred_dist[fg_mask], target_ltrb[fg_mask], reduction="none"
            ).mean(-1, keepdim=True)
            * weight
        )
        loss_dfl = loss_dfl.sum() / target_scores_sum
    return loss_iou, loss_dfl


def patch() -> None:
    """Install the WIoU forward on ultralytics' BboxLoss for this process."""
    BboxLoss.forward = patched_forward


def call_count() -> int:
    """How many times the patched forward has run in this process."""
    return _State.calls
