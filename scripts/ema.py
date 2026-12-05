"""EMA attention between the neck and the detection head (P4-02 E2, SRS AR-02).

The block is Ouyang et al.'s efficient multi-scale attention: channels are split into groups, a
shared 1x1 conv builds horizontal and vertical attention maps, a GroupNorm and a 3x3 conv produce two
grouped feature tensors, and their cross-attention weights rescale the input. It preserves the
channel count, so it can wrap the three feature maps the detection head consumes without touching the
backbone or the head's own weights.

`wrap_detect` wraps a detection head with `EMADetect`, which applies one EMA per level and then calls
the original head. The wrapper keeps the head's pretrained weights; the three EMA blocks are the only
new parameters. It must be installed after `YOLO.train`'s rebuild - see `trainer_class`, which wraps
inside `DetectionTrainer.get_model`; wrapping the in-memory YOLO before `train()` is discarded by the
rebuild and also hides the source Detect from the weight transfer.

Usage (inside training):
    from ema import trainer_class
    model.train(trainer=trainer_class(), ...)
"""

from __future__ import annotations

import torch
from torch import nn


class EMA(nn.Module):
    """Efficient multi-scale attention, channel-preserving (Ouyang et al., 2023)."""

    def __init__(self, channels: int, factor: int = 8):
        super().__init__()
        groups = min(factor, channels)
        while groups > 1 and channels % groups:
            groups -= 1
        self.groups = groups
        inner = channels // groups
        self.softmax = nn.Softmax(-1)
        self.agp = nn.AdaptiveAvgPool2d((1, 1))
        self.pool_h = nn.AdaptiveAvgPool2d((None, 1))
        self.pool_w = nn.AdaptiveAvgPool2d((1, None))
        self.gn = nn.GroupNorm(inner, inner)
        self.conv1x1 = nn.Conv2d(inner, inner, kernel_size=1)
        self.conv3x3 = nn.Conv2d(inner, inner, kernel_size=3, padding=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        batch, channels, height, width = x.shape
        groups = self.groups
        inner = channels // groups
        grouped = x.reshape(batch * groups, inner, height, width)
        along_h = self.pool_h(grouped)
        along_w = self.pool_w(grouped).permute(0, 1, 3, 2)
        joint = self.conv1x1(torch.cat([along_h, along_w], dim=2))
        along_h, along_w = torch.split(joint, [height, width], dim=2)
        first = self.gn(grouped * along_h.sigmoid() * along_w.permute(0, 1, 3, 2).sigmoid())
        second = self.conv3x3(grouped)
        attention_h = self.softmax(self.agp(first).reshape(batch * groups, -1, 1).permute(0, 2, 1))
        features_h = second.reshape(batch * groups, inner, -1)
        attention_w = self.softmax(self.agp(second).reshape(batch * groups, -1, 1).permute(0, 2, 1))
        features_w = first.reshape(batch * groups, inner, -1)
        weights = (attention_h @ features_h + attention_w @ features_w).reshape(
            batch * groups, 1, height, width
        )
        return (grouped * weights.sigmoid()).reshape(batch, channels, height, width)


class EMADetect(nn.Module):
    """The original detection head with one EMA in front of each of its feature maps."""

    def __init__(self, detect: nn.Module):
        super().__init__()
        self.detect = detect
        channels = [branch[0].conv.in_channels for branch in detect.cv2]
        self.ema = nn.ModuleList(EMA(channel) for channel in channels)

    def forward(self, features: list[torch.Tensor]) -> object:
        attended = [block(tensor) for block, tensor in zip(self.ema, features, strict=True)]
        return self.detect(attended)

    def __getattr__(self, name: str):
        try:
            return super().__getattr__(name)
        except AttributeError:
            if name == "detect":
                raise
            return getattr(self.detect, name)


def wrap_detect(detect: nn.Module) -> EMADetect:
    """Wrap a loaded detection head; returns the wrapper that owns it."""
    return EMADetect(detect)


def wrap_model(model: nn.Module) -> nn.Module:
    """Wrap a built detection model's head; returns the model for chaining."""
    model.model[-1] = wrap_detect(model.model[-1])
    return model


def trainer_class():
    """A DetectionTrainer that installs the wrapper after the rebuild and the weight transfer.

    `YOLO.train` does not train the in-memory model: it rebuilds one through `get_model` and
    transfers the checkpoint into it. Wrapping before `train()` would hide the source Detect from
    that transfer - the head's class branch is then rebuilt at the YAML width instead of the
    checkpoint's, and the wrapper is discarded. `get_model` is the seam.
    """
    from ultralytics.models.yolo.detect import DetectionTrainer

    class EMATrainer(DetectionTrainer):
        def get_model(self, cfg=None, weights=None, verbose=True):
            return wrap_model(super().get_model(cfg=cfg, weights=weights, verbose=verbose))

    return EMATrainer
