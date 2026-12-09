"""Freeze the training snapshot before the official runs (P4-01a).

The test split is the official DUO test set: 1111 images, md5-pinned by `tests/fixtures/test-manifest.txt` since
P0-01, and never touched here. What this script freezes is the other side - the train and val lists
the official runs are allowed to read - and it fixes the one leak the prepared dataset has.

**The leak is real and perceptual.** DUO's train and test splits contain the same pictures stored
twice: different bytes (so the md5 manifests cannot see it) and an identical 64-bit difference hash.
The 2026-12-04 freeze found 37 dhash groups with members on both sides of the test boundary. Removing
the test copies would move the frozen 1111-image set; removing the train/val copies keeps the test set
untouched and stops the leak, so the non-test members of any group that contains a test image are
excluded and listed by name.

The snapshot is a set of files rather than a copied directory: `train.txt` and `val.txt` name exactly
the images the runs may read, `dataset.yaml` ties them to the unchanged test directory, and
`manifest.txt` pins every kept file by md5. `snapshot.json` carries the counts, the class
distribution and the digest. `--check` recomputes the manifest and refuses a changed byte by name.

Usage:
    python scripts/freeze_dataset.py                    # build data/frozen, print the summary
    python scripts/freeze_dataset.py --check            # verify the built snapshot, write nothing
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import prepare_dataset as prep

SPLITS = ("train", "val", "test")
DEFAULT_SNAPSHOT = "DUO-85:15-frozen"


def md5_of(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def scan(dataset: Path) -> dict[str, list[Path]]:
    """The images of each split, sorted; a split with no images is refused."""
    found: dict[str, list[Path]] = {}
    for split in SPLITS:
        images = sorted((dataset / split / "images").glob("*.jpg"))
        if not images:
            raise SystemExit(f"no images under {dataset / split / 'images'}")
        found[split] = images
    return found


def label_stats(dataset: Path, split: str, images: list[Path], classes: int) -> dict:
    """Box counts per class, empty-label images, and the first label that names no class."""
    per_class = {index: 0 for index in range(classes)}
    empty = boxes = 0
    for image in images:
        label = dataset / split / "labels" / f"{image.stem}.txt"
        if not label.is_file():
            raise SystemExit(f"missing label file for {split}/{image.name}")
        rows = [line for line in label.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not rows:
            empty += 1
        for row in rows:
            index = int(row.split()[0])
            if index not in per_class:
                raise SystemExit(
                    f"{split}/{label.name} names class {index}, expected 0..{classes - 1}"
                )
            per_class[index] += 1
            boxes += 1
    return {"boxes": boxes, "empty_labels": empty, "per_class_boxes": per_class}


def crossing_groups(groups: list[list[str]]) -> list[list[str]]:
    """The dhash groups with members in more than one split."""
    return [g for g in groups if len({key.split("/")[0] for key in g}) > 1]


def key_of(dataset: Path, image: Path) -> str:
    """The image's path relative to the dataset root, e.g. `train/images/train-1.jpg`."""
    return image.relative_to(dataset).as_posix()


def build_snapshot(
    dataset: Path,
    out: Path,
    snapshot: str,
    seed: int,
    test_manifest: Path,
    class_codes: list[str],
    split_ratio: str = "85:15",
) -> dict:
    """Write the frozen lists, yaml, manifest and summary; return the summary."""
    images = scan(dataset)
    hashes = {
        key_of(dataset, image): prep.dhash64(image) for split in SPLITS for image in images[split]
    }
    groups = prep.group_frames(hashes)
    crossing = crossing_groups(groups)
    broken = [g for g in crossing if "test" not in {key.split("/")[0] for key in g}]
    if broken:
        raise SystemExit(f"a dhash group crosses train and val: {sorted(broken[0])}")

    dropped = sorted(key for g in crossing for key in g if not key.startswith("test/"))
    kept = {
        split: [image for image in images[split] if key_of(dataset, image) not in dropped]
        for split in SPLITS
    }
    kept_keys = {key_of(dataset, image) for split in SPLITS for image in kept[split]}
    still_crossing = crossing_groups(prep.group_frames({key: hashes[key] for key in kept_keys}))
    if still_crossing:
        raise SystemExit(f"a group still crosses a split: {sorted(still_crossing[0])}")

    splits = {}
    for split in SPLITS:
        stats = label_stats(dataset, split, kept[split], len(class_codes))
        splits[split] = {
            "images": len(kept[split]),
            **stats,
            "per_class_boxes": {
                class_codes[index]: count for index, count in stats["per_class_boxes"].items()
            },
        }

    out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "val"):
        (out / f"{split}.txt").write_text(
            "\n".join(image.resolve().as_posix() for image in kept[split]) + "\n",
            encoding="utf-8",
        )
    names = "\n".join(f"  {index}: {code}" for index, code in enumerate(class_codes))
    (out / "dataset.yaml").write_text(
        f"path: {dataset.resolve().as_posix()}\n"
        f"train: {(out / 'train.txt').resolve().as_posix()}\n"
        f"val: {(out / 'val.txt').resolve().as_posix()}\n"
        f"test: {(dataset / 'test' / 'images').resolve().as_posix()}\n"
        f"names:\n{names}\n",
        encoding="utf-8",
    )

    lines = []
    for split in SPLITS:
        for image in kept[split]:
            lines.append(f"{key_of(dataset, image)} {md5_of(image)}")
    manifest = out / "manifest.txt"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")

    computed_test = {image.name: md5_of(image) for image in images["test"]}
    committed = dict(
        line.split() for line in test_manifest.read_text(encoding="utf-8").splitlines() if line
    )
    if computed_test != committed:
        differing = sorted(set(computed_test) ^ set(committed)) or sorted(
            name for name in computed_test if computed_test[name] != committed.get(name)
        )
        raise SystemExit(
            f"the test split disagrees with {test_manifest.name} at {differing[0]}: "
            f"{computed_test.get(differing[0])} != {committed.get(differing[0])}"
        )

    summary = {
        "snapshot": snapshot,
        "dataset_root": dataset.resolve().as_posix(),
        "seed": seed,
        "split_ratio": split_ratio,
        "rule": (
            "scripts/prepare_dataset.py --seed 42, then drop the non-test members of every dhash "
            f"group (hamming <= {prep.HAMMING_MAX}) that contains a test image"
        ),
        "class_codes": class_codes,
        "splits": splits,
        "dropped": {
            "count": len(dropped),
            "names": dropped,
            "reason": "near-duplicates of frozen test frames (different bytes, identical dhash)",
        },
        "groups": {
            "total": len(groups),
            "crossing_splits": len(still_crossing),
            "largest": max(len(g) for g in groups),
        },
        "manifest": {
            "path": manifest.resolve().as_posix(),
            "lines": len(lines),
            "sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        },
        "test_manifest": {
            "path": test_manifest.resolve().as_posix(),
            "lines": len(committed),
            "sha256": hashlib.sha256(test_manifest.read_bytes()).hexdigest(),
            "matches": True,
        },
    }
    (out / "snapshot.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def verify_snapshot(out: Path) -> list[str]:
    """Recompute the manifest of a built snapshot; return one sentence per changed file."""
    summary = json.loads((out / "snapshot.json").read_text(encoding="utf-8"))
    root = Path(summary["dataset_root"])
    problems = []
    for line in (out / "manifest.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        name, digest = line.split()
        path = root / name
        if not path.is_file():
            problems.append(f"{name} is gone")
        elif md5_of(path) != digest:
            problems.append(f"{name} changed: {digest} -> {md5_of(path)}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/dataset"))
    parser.add_argument("--out", type=Path, default=Path("data/frozen"))
    parser.add_argument("--snapshot", default=DEFAULT_SNAPSHOT)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--split-ratio", default="85:15")
    parser.add_argument(
        "--test-manifest", type=Path, default=Path("tests/fixtures/test-manifest.txt")
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    if args.check:
        problems = verify_snapshot(args.out)
        for problem in problems:
            print(problem)
        print("snapshot verified" if not problems else f"{len(problems)} problem(s)")
        return 0 if not problems else 1

    summary = build_snapshot(
        dataset=args.dataset,
        out=args.out,
        snapshot=args.snapshot,
        seed=args.seed,
        test_manifest=args.test_manifest,
        class_codes=prep.CLASS_CODES,
        split_ratio=args.split_ratio,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
