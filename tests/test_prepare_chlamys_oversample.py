"""The AL-04 oversampling builder: every image kept, chlamys repeated, val untouched (E5)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts" / "data"))

from prepare_chlamys_oversample import build  # noqa: E402


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    images = tmp_path / "images"
    labels = tmp_path / "labels"
    images.mkdir()
    labels.mkdir()
    names = ["a", "b", "c", "d"]
    for name in names:
        (images / f"{name}.jpg").write_bytes(b"x")
    # Two of the four training images carry a chlamys box (class index 2).
    (labels / "a.txt").write_text("0 0.5 0.5 0.1 0.1\n2 0.4 0.4 0.2 0.2\n", encoding="utf-8")
    (labels / "b.txt").write_text("1 0.5 0.5 0.1 0.1\n", encoding="utf-8")
    (labels / "c.txt").write_text("2 0.5 0.5 0.1 0.1\n", encoding="utf-8")
    # `d` deliberately has no label file at all: an empty-label frame must still be trained once.
    train = tmp_path / "train.txt"
    train.write_text(
        "\n".join(str(images / f"{name}.jpg") for name in names) + "\n", encoding="utf-8"
    )
    val = tmp_path / "val.txt"
    val.write_text(f"{images / 'a.jpg'}\n", encoding="utf-8")
    return train, val, labels


def test_every_image_survives_and_chlamys_is_repeated(tmp_path: Path) -> None:
    train, val, labels = _fixture(tmp_path)
    counts = build(train, val, labels, tmp_path / "out", copies=2)

    lines = (tmp_path / "out" / "train.txt").read_text(encoding="utf-8").split()
    assert len(lines) == 6, "four images plus the two chlamys ones again"
    assert set(line for line in lines) == set(train.read_text(encoding="utf-8").split())
    assert counts["chlamys_images"] == 2
    assert counts["oversampled"] == 6


def test_val_list_is_copied_unchanged(tmp_path: Path) -> None:
    train, val, labels = _fixture(tmp_path)
    build(train, val, labels, tmp_path / "out", copies=3)
    assert (tmp_path / "out" / "val.txt").read_text(encoding="utf-8") == val.read_text(
        encoding="utf-8"
    )


def test_dataset_yaml_names_a_test_split(tmp_path: Path) -> None:
    train, val, labels = _fixture(tmp_path)
    build(train, val, labels, tmp_path / "out", copies=2)
    text = (tmp_path / "out" / "dataset.yaml").read_text(encoding="utf-8")
    assert "test:" in text, "the harness evaluates the frozen test split and fails without it"
    assert "2: chlamys" in text


def test_copies_below_one_is_refused(tmp_path: Path) -> None:
    train, val, labels = _fixture(tmp_path)
    try:
        build(train, val, labels, tmp_path / "out", copies=0)
    except SystemExit:
        return
    raise AssertionError("copies=0 must be refused, not silently treated as one")
