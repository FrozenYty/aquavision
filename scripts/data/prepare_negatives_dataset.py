#!/usr/bin/env python3
"""Build the E4 hard-negative dataset from the door-visible tank negatives package (P0/P1).

The package holds 45 empty tank+door training frames, 15 held-out ones, and 180 A3 false-positive
crops taken from training frames only. Every image is a negative: it carries an empty label file,
so the trainer learns "nothing here" rather than a new class.

The script extracts the zip into a new directory, verifies every file against `manifest.json`
(SHA-256, `is_negative`, split) and writes:

- `data/dataset-e4/negatives/{train,val}/{images,labels}` - copies with empty labels; `val` is
  never in the training list;
- `data/dataset-e4/train.txt` - the frozen DUO training list plus the negatives and hard crops;
- `data/dataset-e4/val.txt` - the frozen DUO validation list, so best-checkpoint selection stays
  comparable with E0/A3;
- `data/dataset-e4/dataset.yaml`.

The package is private project material: it is extracted under `data/` and never committed.

Usage:
    python scripts/data/prepare_negatives_dataset.py \\
        --zip aquavision-tank-door-negatives-2026-12-09.zip
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLASSES = ("holothurian", "strongylocentrotus", "chlamys", "asterias")


def refuse(message: str) -> None:
    raise SystemExit(f"refused: {message}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(package: Path) -> list[dict]:
    path = package / "manifest.json"
    if not path.is_file():
        refuse(f"{path} is missing; the package layout is not the documented one")
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries:
        refuse(f"{path}: expected a non-empty list of image entries")
    return entries


def verify(package: Path, entries: list[dict]) -> dict[str, list[dict]]:
    """Every entry's hash, negativity and split, grouped by split, with the documented counts."""
    groups: dict[str, list[dict]] = {"train": [], "val": []}
    for entry in entries:
        raw = entry.get("path")
        if not isinstance(raw, str):
            refuse(f"{entry!r}: no path")
        path = package / raw
        if not path.is_file():
            refuse(f"{path} is in the manifest but not in the package")
        if entry.get("is_negative") is not True:
            refuse(f"{path}: is_negative is not true, and this set has to be all negative")
        if entry.get("sha256") and sha256(path) != entry["sha256"]:
            refuse(f"{path}: SHA-256 does not match the manifest")
        split = entry.get("split")
        if split not in groups:
            refuse(f"{path}: unknown split {split!r}")
        groups[split].append(entry)
    return groups


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=REPO / "data" / "dataset-e4")
    parser.add_argument("--frozen", type=Path, default=REPO / "data" / "frozen")
    parser.add_argument("--dataset-root", type=Path, default=REPO / "data" / "dataset")
    parser.add_argument("--package-dir", type=Path, default=REPO / "data" / "tank-door-negatives")
    args = parser.parse_args()

    package = args.package_dir
    if package.exists():
        refuse(f"{package} already exists; remove it or pass --package-dir pointing elsewhere")
    package.mkdir(parents=True)
    with zipfile.ZipFile(args.zip) as archive:
        archive.extractall(package)  # the package is data, never executed

    entries = read_manifest(package)
    groups = verify(package, entries)
    if len(groups["train"]) != 45 or len(groups["val"]) != 15:
        refuse(
            f"expected 45 train and 15 val empty-tank frames, got "
            f"{len(groups['train'])}/{len(groups['val'])}"
        )
    hard = sorted((package / "hard-negatives" / "train").glob("*.jpg"))
    if len(hard) != 180:
        refuse(f"expected 180 hard-negative crops, got {len(hard)}")

    # A held-out frame must not be countable as training data, whatever the manifest says.
    val_names = {Path(entry["path"]).name for entry in groups["val"]}
    train_names = {Path(entry["path"]).name for entry in groups["train"]} | {p.name for p in hard}
    overlap = val_names & train_names
    if overlap:
        refuse(f"val frames also appear as training data: {', '.join(sorted(overlap))}")

    out = args.out
    if out.exists():
        refuse(f"{out} already exists; remove it before rebuilding")
    for split, entries_of_split in groups.items():
        images = out / "negatives" / split / "images"
        labels = out / "negatives" / split / "labels"
        images.mkdir(parents=True)
        labels.mkdir(parents=True)
        for entry in entries_of_split:
            source = package / entry["path"]
            shutil.copy2(source, images / source.name)
            (labels / f"{source.stem}.txt").write_text("", encoding="utf-8")

    hard_out = out / "negatives" / "train" / "images"
    hard_labels = out / "negatives" / "train" / "labels"
    for source in hard:
        shutil.copy2(source, hard_out / source.name)
        (hard_labels / f"{source.stem}.txt").write_text("", encoding="utf-8")

    frozen_train = (args.frozen / "train.txt").read_text(encoding="utf-8").splitlines()
    frozen_val = (args.frozen / "val.txt").read_text(encoding="utf-8").splitlines()
    if not frozen_train or not frozen_val:
        refuse(f"{args.frozen}: train.txt or val.txt is empty")
    negative_train = sorted(
        line for line in (out / "negatives" / "train" / "images").iterdir() if line.is_file()
    )
    train_lines = [line for line in frozen_train if line.strip()] + [
        path.as_posix() for path in negative_train
    ]
    val_lines = [line for line in frozen_val if line.strip()]
    (out / "train.txt").write_text("\n".join(train_lines) + "\n", encoding="utf-8")
    (out / "val.txt").write_text("\n".join(val_lines) + "\n", encoding="utf-8")

    names = "\n".join(f"  {index}: {name}" for index, name in enumerate(CLASSES))
    (out / "dataset.yaml").write_text(
        f"path: {(args.dataset_root).as_posix()}\n"
        f"train: {(out / 'train.txt').as_posix()}\n"
        f"val: {(out / 'val.txt').as_posix()}\n"
        f"test: {(args.dataset_root / 'test' / 'images').as_posix()}\n"
        "names:\n"
        f"{names}\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "train_images": len(train_lines),
                "val_images": len(val_lines),
                "negatives_train": len(groups["train"]),
                "negatives_val": len(groups["val"]),
                "hard_negatives": len(hard),
                "dataset": (out / "dataset.yaml").as_posix(),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
