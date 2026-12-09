#!/usr/bin/env python3
"""Remove regenerable caches; nothing under data/, models/ or .git/ is touched.

The repository keeps every tool cache under `.cache/` (ignored): pytest, ruff, test scratch and
PlatformIO. `__pycache__` is the one cache a repository setting cannot move, so this script removes
those directories too. The default is a dry run; `--apply` deletes.

Usage:
    python scripts/maintenance/clean_caches.py
    python scripts/maintenance/clean_caches.py --apply
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CACHE = ROOT / ".cache"
LEGACY = [
    ROOT / ".pytest_cache",
    ROOT / ".ruff_cache",
    ROOT / "tests" / "tmp",
    ROOT / "firmware" / "main" / ".pio",
]
SKIPPED = {".git", "data", "models", "node_modules", ".pio", ".cache"}


def targets() -> list[Path]:
    """Every cache directory this repository can create, without duplicates."""
    found: list[Path] = [CACHE, *LEGACY]
    found.extend(
        path
        for path in ROOT.rglob("__pycache__")
        if path.is_dir() and not (SKIPPED & set(path.relative_to(ROOT).parts))
    )
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in found:
        if path not in seen and path.exists():
            seen.add(path)
            unique.append(path)
    return unique


def size(path: Path) -> int:
    """Bytes under one path; a file is its own size."""
    if path.is_file():
        return path.stat().st_size
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def human(number: int) -> str:
    value = float(number)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def remove(path: Path) -> None:
    """Remove a file or a directory tree; a locked file is reported, not hidden."""
    if path.is_file():
        path.unlink()
    else:
        shutil.rmtree(path)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="delete the listed caches")
    args = parser.parse_args(argv)

    paths = targets()
    if not paths:
        print("no caches found")
        return 0

    total = 0
    for path in paths:
        amount = size(path)
        total += amount
        print(f"{human(amount):>10}  {path.relative_to(ROOT)}")

    print(f"{human(total):>10}  total")
    if not args.apply:
        print("\ndry run; pass --apply to delete")
        return 0

    for path in paths:
        try:
            remove(path)
        except OSError as exc:
            print(f"could not remove {path.relative_to(ROOT)}: {exc}", file=sys.stderr)
            return 1
    print(f"removed {len(paths)} cache path(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
