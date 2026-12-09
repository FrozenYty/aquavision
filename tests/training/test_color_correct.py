"""Tests for scripts/data/color_correct.py (P4-02 E1).

The operator is the experiment: if it is not deterministic or does not move the channel balance the
way AR-01 says, the E1 delta means nothing. These tests pin the three claims without a GPU.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts" / "data"))

import color_correct as cc  # noqa: E402


def cast_image(seed: int = 7) -> np.ndarray:
    """A synthetic blue-green cast frame (BGR order), like the tank's water."""
    rng = np.random.default_rng(seed)
    image = rng.integers(0, 120, (64, 64, 3), dtype=np.uint8)
    image[:, :, 0] = np.clip(image[:, :, 0].astype(int) + 80, 0, 255)
    return image


def test_grey_world_moves_the_channel_means_together() -> None:
    image = cast_image()
    before = image.reshape(-1, 3).mean(axis=0)
    corrected = cc.grey_world(image)
    after = corrected.reshape(-1, 3).mean(axis=0)
    assert (after.max() - after.min()) < 0.6 * (before.max() - before.min())


def test_red_compensation_does_not_lower_red() -> None:
    image = cast_image()
    corrected = cc.red_compensation(image)
    assert corrected[:, :, 2].mean() >= image[:, :, 2].mean()


def test_the_operator_is_deterministic_and_shape_preserving() -> None:
    image = cast_image()
    first, second = cc.correct(image), cc.correct(image)
    assert np.array_equal(first, second)
    assert first.shape == image.shape
    assert first.dtype == image.dtype
