"""Build the colour-corrected copy of the frozen snapshot for E1 (P4-02 AR-01).

The E1 experiment isolates the underwater colour-correction operator: the same frozen train/val/test
images, preprocessed once with `color_correct.correct()` and written as a parallel YOLO dataset. The
labels are copied unchanged; the test split keeps all 1111 frames so the comparison against E0 is on
the same pictures, only corrected.

The source is the frozen snapshot's lists (`data/frozen/train.txt`, `val.txt`) and the official test
directory; nothing here chooses frames. The run manifest of E1 records the frozen snapshot's digest,
so the corrected copy is traceable to the same manifest the baseline used.

Usage:
    python scripts/prepare_color_dataset.py
    python scripts/prepare_color_dataset.py --source data/dataset --frozen data/frozen --out data/dataset-e1
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))

from color_correct import correct

SPLITS = ("train", "val", "test")
CLASS_CODES = ["holothurian", "strongylocentrotus", "chlamys", "asterias"]


def write_split(images: list[Path], label_root: Path, out: Path, split: str) -> int:
    """Correct each image, copy its label beside it, return the count."""
    (out / split / "images").mkdir(parents=True, exist_ok=True)
    (out / split / "labels").mkdir(parents=True, exist_ok=True)
    for image in images:
        frame = cv2.imread(str(image))
        if frame is None:
            raise SystemExit(f"cannot read {image}")
        cv2.imwrite(str(out / split / "images" / image.name), correct(frame))
        label = label_root / f"{image.stem}.txt"
        if not label.is_file():
            raise SystemExit(f"missing label {label}")
        shutil.copy2(label, out / split / "labels" / label.name)
    print(f"{split}: {len(images)} images")
    return len(images)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/dataset"))
    parser.add_argument("--frozen", type=Path, default=Path("data/frozen"))
    parser.add_argument("--out", type=Path, default=Path("data/dataset-e1"))
    args = parser.parse_args()

    for split in ("train", "val"):
        lines = (args.frozen / f"{split}.txt").read_text(encoding="utf-8").splitlines()
        images = [Path(line) for line in lines if line.strip()]
        write_split(images, args.source / split / "labels", args.out, split)
    test_images = sorted((args.source / "test" / "images").glob("*.jpg"))
    write_split(test_images, args.source / "test" / "labels", args.out, "test")

    names = "\n".join(f"  {index}: {code}" for index, code in enumerate(CLASS_CODES))
    (args.out / "dataset.yaml").write_text(
        f"path: {args.out.resolve().as_posix()}\n"
        "train: train/images\nval: val/images\ntest: test/images\n"
        f"names:\n{names}\n",
        encoding="utf-8",
    )
    print(f"dataset written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
