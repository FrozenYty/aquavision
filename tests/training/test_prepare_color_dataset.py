"""Tests for scripts/data/prepare_color_dataset.py (P4-02 E1).

The corrected copy must keep the frames and labels and apply the operator; choosing frames is the
frozen snapshot's job and must not happen here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts" / "data"))

import prepare_color_dataset as prep  # noqa: E402


def make_image(path: Path, seed: int) -> None:
    rng = np.random.default_rng(seed)
    image = rng.integers(0, 120, (64, 64, 3), dtype=np.uint8)
    image[:, :, 0] = np.clip(image[:, :, 0].astype(int) + 80, 0, 255)
    cv2.imwrite(str(path), image)


def test_write_split_corrects_images_and_copies_labels(tmp_path: Path) -> None:
    source = tmp_path / "source" / "train"
    (source / "images").mkdir(parents=True)
    (source / "labels").mkdir(parents=True)
    images = []
    for index in (1, 2):
        image = source / "images" / f"train-{index}.jpg"
        make_image(image, seed=index)
        (source / "labels" / f"train-{index}.txt").write_text(
            "0 0.500000 0.500000 0.200000 0.200000\n", encoding="utf-8"
        )
        images.append(image)

    count = prep.write_split(images, source / "labels", tmp_path / "out", "train")

    assert count == 2
    for index in (1, 2):
        corrected = tmp_path / "out" / "train" / "images" / f"train-{index}.jpg"
        label = tmp_path / "out" / "train" / "labels" / f"train-{index}.txt"
        assert corrected.is_file() and label.is_file()
        # The operator changes the pixels; the label is copied byte for byte.
        assert not np.array_equal(
            cv2.imread(str(corrected)), cv2.imread(str(source / "images" / f"train-{index}.jpg"))
        )
        assert label.read_text(encoding="utf-8") == "0 0.500000 0.500000 0.200000 0.200000\n"
