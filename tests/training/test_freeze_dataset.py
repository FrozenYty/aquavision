"""Tests for scripts/data/freeze_dataset.py (P4-01a).

The snapshot is the one artefact every later number inherits. Two rules are asserted here, because
both can fail silently and neither is visible in a directory listing:

- a near-duplicate of a frame that stays in the test split may not remain in train or val. The leak
  check is perceptual (dhash), not md5: DUO's train and test splits contain re-encoded copies with
  different bytes and the same picture;
- the manifest describes exactly the files the snapshot keeps, and a changed byte anywhere in it is
  refused by name.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts" / "data"))

import freeze_dataset as freeze  # noqa: E402


def make_image(path: Path, seed: int) -> None:
    rng = np.random.default_rng(seed)
    cv2.imwrite(str(path), rng.integers(0, 255, (64, 64, 3), dtype=np.uint8))


def reencode(source: Path, target: Path) -> None:
    """Write the same picture again, so the bytes and md5 differ and the dhash does not."""
    image = cv2.imread(str(source))
    cv2.imwrite(str(target), image, [cv2.IMWRITE_JPEG_QUALITY, 70])


def make_split(root: Path, split: str, count: int, seed: int) -> None:
    images = root / split / "images"
    labels = root / split / "labels"
    images.mkdir(parents=True)
    labels.mkdir(parents=True)
    for index in range(1, count + 1):
        make_image(images / f"{split}-{index}.jpg", seed + index)
        (labels / f"{split}-{index}.txt").write_text(
            "0 0.500000 0.500000 0.200000 0.200000\n", encoding="utf-8"
        )


def write_test_manifest(root: Path, path: Path) -> None:
    lines = []
    for image in sorted((root / "test" / "images").glob("*.jpg")):
        lines.append(f"{image.name} {hashlib.md5(image.read_bytes()).hexdigest()}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_synthetic(root: Path, manifest: Path) -> tuple[Path, dict]:
    make_split(root, "train", 3, seed=10)
    make_split(root, "val", 2, seed=20)
    make_split(root, "test", 2, seed=30)
    # train-3 is a re-encoded copy of test-2: different md5, identical dhash.
    reencode(root / "test" / "images" / "test-2.jpg", root / "train" / "images" / "train-3.jpg")
    write_test_manifest(root, manifest)
    out = root / "frozen"
    summary = freeze.build_snapshot(
        dataset=root,
        out=out,
        snapshot="SYN-85:15",
        seed=42,
        test_manifest=manifest,
        class_codes=["holothurian", "strongylocentrotus", "chlamys", "asterias"],
    )
    return out, summary


def test_a_copy_of_a_test_frame_leaves_the_training_splits(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    out, summary = build_synthetic(root, tmp_path / "test-manifest.txt")

    assert summary["dropped"]["count"] == 1
    assert summary["dropped"]["names"] == ["train/images/train-3.jpg"]
    kept = (out / "train.txt").read_text(encoding="utf-8").splitlines()
    assert [Path(line).name for line in kept] == ["train-1.jpg", "train-2.jpg"]
    assert summary["groups"]["crossing_splits"] == 0
    assert summary["splits"]["train"]["images"] == 2
    assert summary["splits"]["val"]["images"] == 2
    assert summary["splits"]["test"]["images"] == 2

    # The two files are not byte-identical: only the perceptual check can see the duplicate.
    train = root / "train" / "images" / "train-3.jpg"
    test = root / "test" / "images" / "test-2.jpg"
    assert hashlib.md5(train.read_bytes()).hexdigest() != hashlib.md5(test.read_bytes()).hexdigest()


def test_the_manifest_pins_the_kept_files_and_refuses_a_changed_byte(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    out, summary = build_synthetic(root, tmp_path / "test-manifest.txt")

    manifest = (out / "manifest.txt").read_text(encoding="utf-8").splitlines()
    assert len(manifest) == 6
    assert summary["manifest"]["lines"] == 6
    assert (
        summary["manifest"]["sha256"]
        == hashlib.sha256((out / "manifest.txt").read_bytes()).hexdigest()
    )
    assert freeze.verify_snapshot(out) == []

    victim = root / "train" / "images" / "train-1.jpg"
    victim.write_bytes(victim.read_bytes() + b"\0")
    problems = freeze.verify_snapshot(out)
    assert len(problems) == 1
    assert "train-1.jpg" in problems[0]


def test_a_test_manifest_that_disagrees_is_refused(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    make_split(root, "train", 1, seed=10)
    make_split(root, "val", 1, seed=20)
    make_split(root, "test", 1, seed=30)
    manifest = tmp_path / "test-manifest.txt"
    write_test_manifest(root, manifest)
    manifest.write_text("test-1.jpg " + "0" * 32 + "\n", encoding="utf-8")

    try:
        freeze.build_snapshot(
            dataset=root,
            out=root / "frozen",
            snapshot="SYN",
            seed=42,
            test_manifest=manifest,
            class_codes=["holothurian", "strongylocentrotus", "chlamys", "asterias"],
        )
    except SystemExit as exc:
        assert "test-1.jpg" in str(exc)
    else:  # pragma: no cover - the failure path is the test
        raise AssertionError("a test manifest that disagrees must be refused")
