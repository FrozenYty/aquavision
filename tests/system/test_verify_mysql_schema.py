"""The MySQL schema check arithmetic, plus a live case only when a server is configured (P4-13).

`scripts/maintenance/verify_mysql_schema.py` is what CI's `mysql` job runs against a MySQL 8.0 service
container. Everything decidable without a server lives in ``check``: four counts in, a list of
mismatches out. Those tests always run, so a wrong expectation or a broken comparison fails the
ordinary suite. The end-to-end case is skipped unless a MySQL client and ``MYSQL_PWD`` are present,
because the normal test environment has no database and the CI job that does have one does not run
pytest.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent


def _load() -> object:
    spec = importlib.util.spec_from_file_location(
        "verify_mysql_schema", REPO / "scripts" / "maintenance" / "verify_mysql_schema.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CHECK = _load()


@pytest.fixture
def counts() -> dict[str, int]:
    """The counts that satisfy every expectation."""
    return dict(CHECK.EXPECTED)


def test_the_expectations_are_the_p4_13_numbers() -> None:
    """A silent change of a number would make CI agree with the wrong schema."""
    assert CHECK.EXPECTED == {
        "tables": 14,
        "species_dict rows": 4,
        "foreign keys": 16,
        "table-level unique constraints": 2,
    }


def test_a_complete_schema_passes(counts: dict[str, int]) -> None:
    assert CHECK.check(counts) == []


@pytest.mark.parametrize(
    "name",
    ["tables", "species_dict rows", "foreign keys", "table-level unique constraints"],
)
def test_each_wrong_count_is_reported(counts: dict[str, int], name: str) -> None:
    counts[name] += 1
    problems = CHECK.check(counts)
    assert len(problems) == 1
    assert name in problems[0]
    assert str(CHECK.EXPECTED[name]) in problems[0]
    assert str(counts[name]) in problems[0]


def test_every_wrong_count_is_reported_at_once(counts: dict[str, int]) -> None:
    for name in counts:
        counts[name] = 0
    assert len(CHECK.check(counts)) == len(CHECK.EXPECTED)


def test_a_missing_count_is_a_mismatch(counts: dict[str, int]) -> None:
    del counts["foreign keys"]
    problems = CHECK.check(counts)
    assert len(problems) == 1
    assert "foreign keys" in problems[0]
    assert "None" in problems[0]


def test_a_missing_client_is_a_connection_failure(monkeypatch, capsys) -> None:
    monkeypatch.setattr(CHECK.shutil, "which", lambda _name: None)
    assert CHECK.main() == 2
    assert "mysql" in capsys.readouterr().err


@pytest.mark.skipif(
    shutil.which("mysql") is None or not os.environ.get("MYSQL_PWD"),
    reason="needs the MySQL client and MYSQL_PWD pointing at a loaded database",
)
def test_a_live_server_satisfies_every_count() -> None:
    assert CHECK.check(CHECK.collect()) == []
