"""The document index resolves, and the check says so when it does not (P4-09).

`scripts/check-index.py` is the gate for "the document index lists nothing that does not exist": it
reads both index files and treats every path they name as a reference that must exist. These tests run
it against this repository, then against indexes written here, so a failure has two independent ways to
show up - a dead reference in the real map, or a check that stopped noticing dead references.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load() -> object:
    spec = importlib.util.spec_from_file_location(
        "check_index", REPO / "scripts" / "check-index.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CHECK = _load()


def _index(tmp_path: Path, text: str, name: str = "INDEX-test.md") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_the_repository_index_resolves() -> None:
    """The real index every submission is checked against; this is the case that can go red."""
    problems = [problem for index in CHECK.INDEXES for problem in CHECK.analyse(index)]
    assert problems == [], "\n".join(problems)


def test_a_reference_to_a_missing_document_is_reported(tmp_path: Path) -> None:
    index = _index(tmp_path, "| read | `requirements/srs-en.md` | `no-such-document.md` |\n")
    problems = CHECK.analyse(index)
    assert len(problems) == 1
    assert "no-such-document.md" in problems[0]
    assert "names no file" in problems[0]


def test_a_root_file_is_a_reference_like_any_other(tmp_path: Path) -> None:
    index = _index(tmp_path, "| read | `PLAN.md` | `README.md` |\n")
    assert CHECK.analyse(index) == []


def test_the_pair_shorthand_expands_to_both_files(tmp_path: Path) -> None:
    """`srs-en/zh.md` names two files - the index's shorthand, not a route of its own."""
    index = _index(tmp_path, "| read | `requirements/srs-en/zh.md` |\n")
    assert CHECK.analyse(index) == []
    expanded = [
        candidate.relative_to(CHECK.ROOT).as_posix()
        for candidate in CHECK.candidates("requirements/srs-en/zh.md")
    ]
    assert expanded == ["docs/requirements/srs-en.md", "docs/requirements/srs-zh.md"]


def test_the_code_path_named_by_the_index_resolves(tmp_path: Path) -> None:
    index = _index(tmp_path, "| an endpoint | `api-contract`, `api.js` |\n")
    assert CHECK.analyse(index) == []


def test_a_dead_reference_fails_the_check(tmp_path: Path, monkeypatch) -> None:
    """The command's exit code is what CI reads, so it must be 1 for a dead reference."""
    index = _index(tmp_path, "| read | `gone-forever.md` |\n")
    monkeypatch.setattr(CHECK, "INDEXES", (index,))
    assert CHECK.main() == 1
