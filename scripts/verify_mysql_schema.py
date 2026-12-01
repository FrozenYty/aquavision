#!/usr/bin/env python3
"""Prove the delivered MySQL script built the schema P4-13 promises.

The `mysql` job in `.github/workflows/ci.yml` loads `tests/fixtures/database-script-v1.0.sql` into
a MySQL 8.0 service container and runs this script. It talks to the server through the `mysql`
command-line client, not a Python driver: a MySQL dependency would be added to the repository only
to count four numbers.

What must be true, in the connected database:

* ``tables``: 14 base tables.
* ``species_dict rows``: 4 seed rows.
* ``foreign keys``: 16.
* ``table-level unique constraints``: 2. MySQL records column-level ``UNIQUE`` and table-level
  constraints alike in ``information_schema.TABLE_CONSTRAINTS``, so this script counts unique
  indexes that span more than one column - the two ``ALTER TABLE ... ADD CONSTRAINT ... UNIQUE``
  statements are the only composite ones here.

Connection comes from the environment, using the names the CI job sets:

* ``MYSQL_HOST`` (default ``127.0.0.1``)
* ``MYSQL_PORT`` (default ``3306``)
* ``MYSQL_USER`` (default ``root``)
* ``MYSQL_DATABASE`` (default ``aquavision``)
* ``MYSQL_PWD`` is read by the client itself, so the password never appears in an argument list.

Exit codes: 0 when all four counts match, 1 when any does not, 2 when the server cannot be queried
(the client is missing, the connection is refused, or a query returns no number).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Mapping

#: The numbers P4-13 states, in the order its sentence names them.
EXPECTED = {
    "tables": 14,
    "species_dict rows": 4,
    "foreign keys": 16,
    "table-level unique constraints": 2,
}

#: One count per expectation, each scoped to the database this connection selected.
COUNTS = {
    "tables": (
        "SELECT COUNT(*) FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'"
    ),
    "species_dict rows": "SELECT COUNT(*) FROM species_dict",
    "foreign keys": (
        "SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE()"
    ),
    "table-level unique constraints": (
        "SELECT COUNT(*) FROM ("
        "SELECT TABLE_NAME, INDEX_NAME FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND NON_UNIQUE = 0 "
        "GROUP BY TABLE_NAME, INDEX_NAME HAVING COUNT(*) > 1"
        ") AS composite_unique"
    ),
}

#: Rows printed when a count is wrong, so the log names what is actually there.
DETAILS = {
    "tables": (
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME"
    ),
    "species_dict rows": "SELECT class_code FROM species_dict ORDER BY species_id",
    "foreign keys": (
        "SELECT CONSTRAINT_NAME FROM information_schema.REFERENTIAL_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE() ORDER BY CONSTRAINT_NAME"
    ),
    "table-level unique constraints": (
        "SELECT INDEX_NAME FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND NON_UNIQUE = 0 "
        "GROUP BY TABLE_NAME, INDEX_NAME HAVING COUNT(*) > 1 ORDER BY INDEX_NAME"
    ),
}

CLIENT = "mysql"


def connection_args() -> list[str]:
    """Client options from the environment; the password stays in MYSQL_PWD."""
    return [
        f"--host={os.environ.get('MYSQL_HOST', '127.0.0.1')}",
        f"--port={os.environ.get('MYSQL_PORT', '3306')}",
        f"--user={os.environ.get('MYSQL_USER', 'root')}",
        "--batch",
        "--skip-column-names",
    ]


def database() -> str:
    return os.environ.get("MYSQL_DATABASE", "aquavision")


def query(sql: str) -> list[str]:
    """Run one statement and return its output lines, or raise RuntimeError."""
    completed = subprocess.run(
        [CLIENT, *connection_args(), f"--execute={sql}", database()],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or f"{CLIENT} exited {completed.returncode}"
        raise RuntimeError(message)
    return completed.stdout.splitlines()


def count(name: str) -> int:
    """The single number a count query returned."""
    rows = query(COUNTS[name])
    try:
        return int(rows[0].strip())
    except (IndexError, ValueError) as error:
        raise RuntimeError(f"{name}: expected one number, got {rows!r}") from error


def collect() -> dict[str, int]:
    """The four counts, in the order P4-13 names them."""
    return {name: count(name) for name in EXPECTED}


def check(counts: Mapping[str, int]) -> list[str]:
    """Every expectation a set of counts violates, one line each; empty means pass."""
    return [
        f"{name}: expected {expected}, found {counts.get(name)}"
        for name, expected in EXPECTED.items()
        if counts.get(name) != expected
    ]


def main() -> int:
    if shutil.which(CLIENT) is None:
        print(f"{CLIENT} is not on PATH; install the MySQL client first.", file=sys.stderr)
        return 2
    try:
        counts = collect()
    except RuntimeError as error:
        print(f"cannot query MySQL: {error}", file=sys.stderr)
        return 2

    width = max(len(name) for name in EXPECTED)
    for name, expected in EXPECTED.items():
        state = "OK" if counts[name] == expected else "MISMATCH"
        print(f"{name:{width}}  {counts[name]:4d}  expected {expected:4d}  {state}")

    problems = check(counts)
    if not problems:
        print(f"schema matches P4-13: all {len(EXPECTED)} counts as delivered")
        return 0

    print()
    for problem in problems:
        print(f"  {problem}")
    for name in EXPECTED:
        if counts[name] == EXPECTED[name]:
            continue
        print(f"actual {name}:")
        try:
            rows = query(DETAILS[name])
        except RuntimeError as error:
            print(f"  details unavailable: {error}")
            continue
        for row in rows or [""]:
            print(f"  {row}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
