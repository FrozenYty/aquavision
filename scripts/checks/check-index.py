#!/usr/bin/env python3
"""Every document the index names exists (P4-09).

`docs/INDEX-en.md` and `docs/INDEX-zh.md` are the map of the documentation: a path they name that is
not on disk is a dead route, and the submission gate says the index lists nothing that does not exist.
References resolve as repository-root files (`PLAN.md`), `docs/` files (`srs-en.md`) and the one code
path the index names (`api.js`); the index's `name-en/zh.md` shorthand is its description of the pair
rule, not a file, so it is skipped by name. A pair shorthand (`srs-en/zh.md`) must resolve both halves.

    python scripts/checks/check-index.py

Exit codes: 0 every reference exists, 1 a reference is missing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
INDEXES = (ROOT / "docs" / "INDEX-en.md", ROOT / "docs" / "INDEX-zh.md")
TOKEN = re.compile(r"`([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)`")
SKIP = {"name-en.md", "name-zh.md", "name-en/zh.md"}


def candidates(token: str) -> list[Path]:
    """The files a reference may name, in resolution order."""
    if "-en/zh." in token:
        base = token.replace("-en/zh.", "-en.")
        return [ROOT / "docs" / base, ROOT / "docs" / base.replace("-en.", "-zh.")]
    return [ROOT / token, ROOT / "docs" / token, ROOT / "web" / "static" / "js" / token]


def analyse(index: Path) -> list[str]:
    """Every reference in one index that names no file, as one line per reference."""
    text = index.read_text(encoding="utf-8")
    problems = []
    for token in sorted(set(TOKEN.findall(text)) - SKIP):
        paths = candidates(token)
        if "-en/zh." in token:
            missing = [path for path in paths if not path.exists()]
        else:
            missing = [] if any(path.exists() for path in paths) else paths
        if missing:
            tried = ", ".join(str(path.relative_to(ROOT)) for path in paths)
            problems.append(f"{index.name}: `{token}` names no file (tried {tried})")
    return problems


def main() -> int:
    problems = [problem for index in INDEXES for problem in analyse(index)]
    for problem in problems:
        print(f"  {problem}", file=sys.stderr)
    if problems:
        print(f"\n{len(problems)} dead reference(s) in the document index.", file=sys.stderr)
        return 1
    count = sum(len(set(TOKEN.findall(index.read_text(encoding="utf-8")))) for index in INDEXES)
    print(f"all {count} document references exist")
    return 0


if __name__ == "__main__":
    sys.exit(main())
