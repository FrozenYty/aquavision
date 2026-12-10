"""WIoU v3 box loss (P4-02 E3, SRS AR-03).

Replaces the CIoU term of ultralytics' `BboxLoss` with Wise-IoU v3 (arXiv:2301.10051, eq. 17-22).
For xyxy boxes L = r * R_WIoU * (1 - IoU), where

- R_WIoU = exp(d^2 / (W_g^2 + H_g^2)): squared centre distance over the smallest **enclosing** box
  (the box term is detached, as in the reference implementation);
- beta is the detached IoU loss over its running mean, and r = beta / (delta * alpha ** (beta - delta))
  is non-monotonic, so neither the highest- nor the lowest-quality boxes dominate the gradient.

The DFL term is untouched. Constants are the paper's (alpha 1.9, delta 3); the running mean uses the
reference implementation's momentum 0.01 (that repository's newer defaults are alpha 1.7 / delta 2.7).
The mean is updated only when gradients are enabled, so validation passes do not move it.

`call_count()` lets the harness prove the patched forward actually ran: it is checked after the first
epoch, and a run whose patch never took effect is aborted instead of being reported as a WIoU result.

Usage:
    from wiou import patch
    patch()
"""

from __future__ import annotations

import torch
from ultralytics.utils.loss import BboxLoss, bbox2dist
from ultralytics.utils.metrics import bbox_iou

ALPHA = 1.9
DELTA = 3.0
MOMENTUM = 0.01

#: The CIoU forward this module replaces; kept so tests can compare against the untouched loss.
_ORIGINAL_FORWARD = BboxLoss.forward


class _State:
    """The running mean of the IoU loss and the call count; one per process (one training run)."""

    iou_mean = 1.0
    calls = 0


def ratio(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """R_WIoU = exp(d^2 / (W_g^2 + H_g^2)) for xyxy boxes; the enclosing box term is detached."""
    pred_xy = (pred[..., :2] + pred[..., 2:4]) / 2
    target_xy = (target[..., :2] + target[..., 2:4]) / 2
    min_coord = torch.minimum(pred[..., :4], target[..., :4])
    max_coord = torch.maximum(pred[..., :4], target[..., :4])
    wh_box = max_coord[..., 2:4] - min_coord[..., :2]
    l2_box = (wh_box**2).sum(-1, keepdim=True)
    d_center = pred_xy - target_xy
    l2_center = (d_center**2).sum(-1, keepdim=True)
    return torch.exp(l2_center / (l2_box.detach() + 1e-7))


def focusing_factor(loss_iou: torch.Tensor, state: _State = _State) -> torch.Tensor:
    """r = beta / (delta * alpha ** (beta - delta)) with beta the detached loss over its mean."""
    beta = loss_iou.detach() / state.iou_mean
    return beta / (DELTA * torch.pow(ALPHA, beta - DELTA))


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
    pred, target = pred_bboxes[fg_mask], target_bboxes[fg_mask]
    loss_iou = 1.0 - bbox_iou(pred, target, xywh=False, CIoU=False)
    if torch.is_grad_enabled():
        with torch.no_grad():
            _State.iou_mean = (1.0 - MOMENTUM) * _State.iou_mean + MOMENTUM * float(loss_iou.mean())
    loss_iou = focusing_factor(loss_iou) * ratio(pred, target) * loss_iou
    loss_iou = (loss_iou * weight).sum() / target_scores_sum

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
