"""Tests for scripts/ema.py (P4-02 E2).

The attention block must preserve channels and be deterministic; the wrapper must leave the head's
output contract (and its attributes the loss reads) untouched. These need torch and ultralytics, so
they skip on the server-only environment.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import ema  # noqa: E402


def test_the_block_preserves_shape_and_is_deterministic() -> None:
    block = ema.EMA(32)
    x = torch.randn(2, 32, 20, 20)
    first, second = block(x), block(x)
    assert first.shape == x.shape
    assert torch.equal(first, second)


def test_the_wrapper_keeps_the_head_attributes_and_output() -> None:
    from ultralytics.nn.modules import Detect

    detect = Detect(nc=4, ch=(16, 32, 64))
    wrapper = ema.wrap_detect(detect)
    features = [torch.randn(1, c, s, s) for c, s in ((16, 40), (32, 20), (64, 10))]
    out = wrapper(features)
    assert out is not None
    assert tuple(wrapper.stride) == tuple(detect.stride)
    assert wrapper.nc == detect.nc
