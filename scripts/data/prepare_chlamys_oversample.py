"""Build the AL-04 training list: DUO train with the chlamys frames repeated (P4-01d).

AL-03 is the one acceptance the delivered model misses (chlamys recall 0.5622 against 0.75), and the
lead's guidance for the second AL-04 attempt is to stop tuning seeds and change what the model sees:
the chlamys frames are the rarest class in the frozen split, so this builder appends every training
image that carries at least one chlamys box to the end of the training list `copies - 1` more times.
Ultralytics walks the list, so a path that appears twice is trained twice per epoch.

The held-out val list is copied unchanged, so best-checkpoint selection stays the frozen comparison the
other experiments used, and the test split is never touched here.

Usage:
    python scripts/data/prepare_chlamys_oversample.py --copies 2
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent

DEFAULT_TRAIN_LIST = Path("data/frozen/train.txt")
DEFAULT_VAL_LIST = Path("data/frozen/val.txt")
DEFAULT_LABELS = Path("data/dataset/train/labels")
DEFAULT_OUT = Path("data/dataset-e5")
#: The class index of chlamys in `labels.txt` and `species_dict` (data model 3.6).
CHLAMYS_INDEX = "2"


def label_for(image: str, labels_dir: Path) -> Path:
    """The label file next to an image listed by its full path."""
    return labels_dir / f"{Path(image).stem}.txt"


def has_chlamys(label: Path) -> bool:
    """Whether a YOLO label file names at least one chlamys box."""
    if not label.is_file():
        return False
    for line in label.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if parts and parts[0] == CHLAMYS_INDEX:
            return True
    return False


def build(
    train_list: Path,
    val_list: Path,
    labels_dir: Path,
    out_dir: Path,
    copies: int,
) -> dict[str, object]:
    """Write the oversampled train list, the unchanged val list and a dataset.yaml.

    Returns the counts the caller prints; every image in the input list appears at least once, so a
    mistake here can add frames but never drop one.
    """
    if copies < 1:
        raise SystemExit("--copies must be at least 1")
    images = [line.strip() for line in train_list.read_text(encoding="utf-8").splitlines()]
    images = [line for line in images if line]
    val = [line.strip() for line in val_list.read_text(encoding="utf-8").splitlines() if line.strip()]

    chlamys = [image for image in images if has_chlamys(label_for(image, labels_dir))]
    oversampled = images + chlamys * (copies - 1)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "train.txt").write_text("\n".join(oversampled) + "\n", encoding="utf-8")
    (out_dir / "val.txt").write_text("\n".join(val) + "\n", encoding="utf-8")

    root = Path.cwd().as_posix()
    (out_dir / "dataset.yaml").write_text(
        "\n".join(
            [
                f"path: {root}/data/dataset",
                f"train: {root}/{out_dir.as_posix()}/train.txt",
                f"val: {root}/{out_dir.as_posix()}/val.txt",
                f"test: {root}/data/dataset/test/images",
                "names:",
                "  0: holothurian",
                "  1: strongylocentrotus",
                "  2: chlamys",
                "  3: asterias",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return {
        "train_images": len(images),
        "chlamys_images": len(chlamys),
        "oversampled": len(oversampled),
        "val_images": len(val),
        "out_dir": out_dir.as_posix(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-list", type=Path, default=DEFAULT_TRAIN_LIST)
    parser.add_argument("--val-list", type=Path, default=DEFAULT_VAL_LIST)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--copies", type=int, default=2)
    args = parser.parse_args()

    counts = build(args.train_list, args.val_list, args.labels, args.out, args.copies)
    print(
        "train {train_images} images, {chlamys_images} carrying chlamys; list {oversampled} entries; "
        "val {val_images}; written to {out_dir}".format(**counts)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
