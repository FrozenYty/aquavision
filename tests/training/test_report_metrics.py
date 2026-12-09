"""The P4-21 metric tables are generated from recorded runs, and a bad record is refused.

The training runs themselves need a GPU; these tests run the reproducer that turns them into the
three tables - the seven SRS Table 6-1 metrics, the ablation deltas against E0, and the
reproducibility pair. The fixture under ``tests/fixtures/`` is the same columns ``train_experiment``
holds, so the JSON path and the SQLite path must agree. The refusal cases are the ones the task
names: a missing or NULL metric, a duplicated run, an ablation row with no baseline, and a repeat
that differs by 1 % or more.

On a tree without ``scripts/maintenance/report_metrics.py`` this file cannot even be collected, which is the
correct failure: the check is the script.
"""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from app.db import Base, engine_from_dsn
from app.models import TrainExperiment
from sqlalchemy.orm import Session

REPO = Path(__file__).resolve().parent.parent.parent
SCRIPT = REPO / "scripts" / "maintenance" / "report_metrics.py"
FIXTURE = REPO / "tests" / "fixtures" / "experiments.json"
METRIC_IDS = [f"AL-0{index}" for index in range(1, 8)]

sys.path.insert(0, str(REPO / "scripts" / "maintenance"))

import report_metrics as report  # noqa: E402


def fixture_rows() -> list[dict]:
    """A fresh copy of the committed run export, so one test cannot leak into the next."""
    return copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))


def build(rows: list[dict], per_class: dict | None = None, allow_miss: bool = False) -> dict:
    return report.build_report(
        rows,
        source="tests/fixtures/experiments.json",
        per_class=per_class,
        allow_miss=allow_miss,
    )


def run_cli(*arguments: object) -> subprocess.CompletedProcess:
    """Run the script from a working directory that is not the repository root."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, arguments)],
        cwd=FIXTURE.parent,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_seven_metric_rows_come_out_in_srs_order() -> None:
    data = build(fixture_rows())

    assert [metric["id"] for metric in data["metrics"]] == METRIC_IDS
    metric = {entry["id"]: entry for entry in data["metrics"]}
    assert metric["AL-01"]["values"]["E0"] == pytest.approx(0.771)
    assert metric["AL-02"]["values"]["E0"] == pytest.approx(0.561)
    assert metric["AL-03"]["values"]["E0"] == pytest.approx(0.692)
    assert metric["AL-05"]["absolute"]["E0"] == pytest.approx(41.2)
    assert metric["AL-06"]["absolute"]["E0"] == pytest.approx(3.16)


def test_rows_are_sorted_baseline_first_then_improvements_then_the_repeat() -> None:
    """The fixture is stored out of order on purpose; the table is not."""
    data = build(fixture_rows())

    assert data["baseline"] == "E0"
    assert data["runs"] == ["E0", "E1", "E2", "E3", "E0-repeat"]
    assert [row["exp_name"] for row in data["ablation"]] == ["E1", "E2", "E3"]


def test_the_ablation_deltas_and_ratios_are_against_e0() -> None:
    data = build(fixture_rows())
    ablation = {row["exp_name"]: row for row in data["ablation"]}

    assert set(ablation) == {"E1", "E2", "E3"}
    assert ablation["E1"]["delta_map50"] == pytest.approx(0.795 - 0.771)
    assert ablation["E1"]["delta_map50_95"] == pytest.approx(0.579 - 0.561)
    assert ablation["E1"]["fps_ratio"] == pytest.approx(39.8 / 41.2)
    assert ablation["E1"]["params_ratio"] == pytest.approx(1.0)
    assert ablation["E3"]["delta_map50"] == pytest.approx(0.824 - 0.771)
    assert ablation["E3"]["params_ratio"] == pytest.approx(3.21 / 3.16)
    assert "AR-01 underwater colour correction" == ablation["E1"]["note"]


def test_al03_says_the_per_class_split_is_missing_instead_of_repeating_the_average() -> None:
    markdown = report.render_markdown(build(fixture_rows()))

    assert "The per-class split is missing" in markdown
    for code in report.CLASS_CODES:
        assert f"| {code} | missing | missing | missing | missing | missing |" in markdown
    # In the per-class table the average is printed once, as an average - never as four class values.
    per_class = markdown.split("### 1.1 AL-03 per-class recall", 1)[1].split("## 2.", 1)[0]
    assert per_class.count("0.6920") == 1
    assert per_class.count("| missing | missing | missing | missing | missing |") == 4


def per_class_file(tmp_path: Path) -> Path:
    path = tmp_path / "v8n-E3" / "metrics.json"
    path.parent.mkdir()
    path.write_text(
        json.dumps(
            {
                "map50": 0.824,
                "map50_95": 0.61,
                "per_class": {
                    "holothurian": {"recall": 0.81},
                    "strongylocentrotus": {"recall": 0.86},
                    "chlamys": {"recall": 0.74},
                    "asterias": {"recall": 0.79},
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def test_per_class_supplies_al03_for_the_named_run(tmp_path: Path) -> None:
    block = report.read_per_class(per_class_file(tmp_path), run="E3")
    assert block["run"] == "E3"
    assert block["values"]["chlamys"] == pytest.approx(0.74)
    assert block["verdicts"]["chlamys"] is False
    assert block["verdicts"]["holothurian"] is True

    data = build(fixture_rows(), per_class=block)
    al03 = next(metric for metric in data["metrics"] if metric["id"] == "AL-03")
    assert al03["status"] == "recorded"

    markdown = report.render_markdown(data)
    per_class_table = markdown.split("### 1.1 AL-03 per-class recall", 1)[1].split("## 2.", 1)[0]
    assert (
        "| chlamys | missing | missing | missing | 0.7400 | missing | **miss** |" in per_class_table
    )
    assert "AL-03 misses on chlamys" in per_class_table
    assert "AL-03 is judged on `E3`" in markdown


def test_per_class_refuses_a_run_that_is_not_in_the_report(tmp_path: Path) -> None:
    block = report.read_per_class(per_class_file(tmp_path), run="v8n-E3")

    with pytest.raises(report.Refusal, match="not one of the report's runs"):
        build(fixture_rows(), per_class=block)


def test_per_class_refuses_a_table_missing_a_class(tmp_path: Path) -> None:
    path = per_class_file(tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    del payload["per_class"]["chlamys"]
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(report.Refusal, match="chlamys"):
        report.read_per_class(path)


def test_al07_is_reported_as_not_recorded_rather_than_invented() -> None:
    data = build(fixture_rows())
    al07 = next(metric for metric in data["metrics"] if metric["id"] == "AL-07")
    markdown = report.render_markdown(data)

    assert al07["status"] == "missing"
    assert "no count-deviation column" in al07["reason"]
    assert (
        "| E0 | 0.7710 | 0.5610 | 0.6920 | - | 41.20 (100.0 %) | 3.16 (100.0 %) | not recorded |"
        in (markdown)
    )


def test_the_reproducibility_pair_passes_inside_the_tolerance() -> None:
    data = build(fixture_rows())
    reproducibility = data["reproducibility"]

    assert reproducibility["status"] == "pass"
    assert reproducibility["pair"] == ["E0", "E0-repeat"]
    assert [item["metric"] for item in reproducibility["metrics"]] == list(
        report.REPRODUCIBILITY_COLUMNS
    )
    for item in reproducibility["metrics"]:
        assert item["within"] is True
        assert item["percent"] < report.TOLERANCE_PERCENT

    markdown = report.render_markdown(data)
    assert "Result: PASS" in markdown
    assert "| map50 | 0.7710 | 0.7740 | +0.0030 | 0.39 % | yes |" in markdown


def test_the_markdown_is_deterministic_and_carries_no_timestamp() -> None:
    first = report.render_markdown(build(fixture_rows()))
    second = report.render_markdown(build(fixture_rows()))

    assert first == second
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b", first)


def test_a_single_run_is_not_reported_as_reproducible() -> None:
    rows = [row for row in fixture_rows() if row["exp_name"] == "E0"]
    data = build(rows)

    assert data["runs"] == ["E0"]
    assert data["ablation"] == []
    assert data["reproducibility"]["status"] == "not_measured"
    markdown = report.render_markdown(data)
    assert "Not measured" in markdown
    assert "PASS" not in markdown
    assert "not evidence of reproducibility" in markdown


def test_a_missing_metric_column_is_refused_with_the_row_and_column() -> None:
    rows = fixture_rows()
    del rows[0]["map50"]

    with pytest.raises(report.Refusal) as refusal:
        build(rows)

    message = str(refusal.value)
    assert "E1" in message
    assert "map50" in message
    assert "missing" in message


def test_a_null_metric_column_is_refused_with_the_row_and_column() -> None:
    rows = fixture_rows()
    next(row for row in rows if row["exp_name"] == "E2")["map50_95"] = None

    with pytest.raises(report.Refusal) as refusal:
        build(rows)

    message = str(refusal.value)
    assert "E2" in message
    assert "map50_95" in message
    assert "NULL" in message


def test_a_duplicate_exp_name_is_refused() -> None:
    rows = fixture_rows()
    next(row for row in rows if row["exp_name"] == "E0-repeat")["exp_name"] = "E1"

    with pytest.raises(report.Refusal) as refusal:
        build(rows)

    assert "duplicate exp_name 'E1'" in str(refusal.value)


def test_an_ablation_row_without_a_baseline_is_refused() -> None:
    rows = [row for row in fixture_rows() if row["exp_name"] not in ("E0", "E0-repeat")]
    for row in rows:
        row["is_baseline"] = 0

    with pytest.raises(report.Refusal) as refusal:
        build(rows)

    message = str(refusal.value)
    assert "no baseline row" in message
    assert "is_baseline=1" in message
    assert "E1, E2, E3" in message


def test_a_reproducibility_pair_over_the_tolerance_is_refused() -> None:
    rows = fixture_rows()
    next(row for row in rows if row["exp_name"] == "E0-repeat")["map50"] = 0.7864

    with pytest.raises(report.Refusal) as refusal:
        build(rows)

    message = str(refusal.value)
    assert "E0/E0-repeat" in message
    assert "map50" in message
    assert "1 %" in message


def test_each_refusal_makes_the_command_exit_non_zero(tmp_path: Path) -> None:
    cases = {
        "missing-column": (lambda rows: rows[0].pop("map50"), ["E1", "map50"]),
        "duplicate-name": (
            lambda rows: next(row for row in rows if row["exp_name"] == "E0-repeat").update(
                {"exp_name": "E1"}
            ),
            ["duplicate exp_name 'E1'"],
        ),
        "no-baseline": (
            lambda rows: [
                rows.remove(row) for row in list(rows) if row["exp_name"] in ("E0", "E0-repeat")
            ],
            ["no baseline row"],
        ),
        "over-tolerance": (
            lambda rows: next(row for row in rows if row["exp_name"] == "E0-repeat").update(
                {"map50": 0.7864}
            ),
            ["E0/E0-repeat", "map50"],
        ),
    }
    for index, (name, (mutate, expected)) in enumerate(cases.items()):
        rows = fixture_rows()
        mutate(rows)
        export = tmp_path / f"{index}-{name}.json"
        export.write_text(json.dumps(rows), encoding="utf-8")

        result = run_cli("--runs", export)

        assert result.returncode != 0, f"{name}: expected a non-zero exit, got 0"
        assert "refused:" in result.stderr
        for fragment in expected:
            assert fragment in result.stderr, f"{name}: {fragment!r} not in {result.stderr!r}"


def write_database(dsn: str, rows: list[dict]) -> None:
    """Put the fixture rows into a real SQLite database, column for column."""
    engine = engine_from_dsn(dsn)
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            for row in rows:
                session.add(
                    TrainExperiment(
                        exp_name=row["exp_name"],
                        dataset_snapshot=row["dataset_snapshot"],
                        split_ratio=row["split_ratio"],
                        seed=row["seed"],
                        epochs=row["epochs"],
                        batch_size=row["batch_size"],
                        lr=row["lr"],
                        augment_json=row["augment_json"],
                        map50=row["map50"],
                        map50_95=row["map50_95"],
                        recall_avg=row["recall_avg"],
                        fps=row["fps"],
                        params_m=row["params_m"],
                        is_baseline=row["is_baseline"],
                        note=row["note"],
                    )
                )
            session.commit()
    finally:
        engine.dispose()


def test_the_database_path_matches_the_json_export(tmp_path: Path) -> None:
    rows = fixture_rows()
    dsn = f"sqlite:///{(tmp_path / 'runs.db').as_posix()}"
    write_database(dsn, rows)

    database_rows = report.read_database(dsn)

    from_database = build(database_rows)
    from_json = build(rows)
    assert from_database["runs"] == from_json["runs"]
    assert from_database["metrics"] == from_json["metrics"]
    assert from_database["ablation"] == from_json["ablation"]
    assert from_database["reproducibility"] == from_json["reproducibility"]


def test_the_command_reads_db_dsn_when_no_export_is_named(tmp_path: Path) -> None:
    dsn = f"sqlite:///{(tmp_path / 'dsn.db').as_posix()}"
    write_database(dsn, fixture_rows())

    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "DB_DSN": dsn},
    )

    assert result.returncode == 0, result.stderr
    assert "`train_experiment` rows from" in result.stdout
    assert "Result: PASS" in result.stdout


def test_an_empty_experiment_table_is_refused(tmp_path: Path) -> None:
    dsn = f"sqlite:///{(tmp_path / 'empty.db').as_posix()}"
    write_database(dsn, [])

    with pytest.raises(report.Refusal) as refusal:
        build(report.read_database(dsn))

    assert "no experiment rows" in str(refusal.value)


def test_a_database_without_the_table_is_refused(tmp_path: Path) -> None:
    dsn = f"sqlite:///{(tmp_path / 'missing.db').as_posix()}"

    with pytest.raises(report.Refusal) as refusal:
        report.read_database(dsn)

    assert "train_experiment" in str(refusal.value)


def test_the_command_writes_markdown_and_json_from_any_working_directory(tmp_path: Path) -> None:
    markdown_path = tmp_path / "metrics.md"
    json_path = tmp_path / "metrics.json"

    result = run_cli("--runs", FIXTURE, "--md", markdown_path, "--json", json_path)

    assert result.returncode == 0, result.stderr
    markdown = markdown_path.read_text(encoding="utf-8")
    assert markdown.startswith("# P4-21 metric tables")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert [metric["id"] for metric in data["metrics"]] == METRIC_IDS
    assert data["baseline"] == "E0"
    assert data["reproducibility"]["status"] == "pass"


def test_a_reproducibility_miss_refuses_by_default_and_renders_when_allowed() -> None:
    rows = fixture_rows()
    repeat = next(row for row in rows if row["exp_name"] == "E0-repeat")
    repeat["map50_95"] = repeat["map50_95"] * 1.02  # 2 % off, outside the 1 % tolerance

    with pytest.raises(report.Refusal, match="differs by"):
        build(rows)

    data = build(rows, allow_miss=True)
    assert data["reproducibility"]["status"] == "failed"
    assert data["reproducibility"]["offenders"] == ["map50_95"]
    markdown = report.render_markdown(data)
    assert "Result: NOT MET - map50_95 differs by 1 % or more." in markdown


def test_exclude_drops_a_row_before_the_tables() -> None:
    result = run_cli("--runs", FIXTURE, "--exclude", "E1")

    assert result.returncode == 0, result.stderr
    assert "| E1 |" not in result.stdout
    assert "| E2 |" in result.stdout


def test_exclude_refuses_a_name_that_is_not_a_row() -> None:
    result = run_cli("--runs", FIXTURE, "--exclude", "E9")

    assert result.returncode == 1
    assert "not in the report" in result.stderr


def test_per_class_run_needs_the_file() -> None:
    result = run_cli("--runs", FIXTURE, "--per-class-run", "E0")

    assert result.returncode != 0
    assert "needs --per-class" in result.stderr


def test_exclude_refuses_when_every_row_is_gone() -> None:
    arguments: list[object] = ["--runs", FIXTURE]
    for row in fixture_rows():
        arguments += ["--exclude", row["exp_name"]]

    result = run_cli(*arguments)

    assert result.returncode == 1
    assert "removed every row" in result.stderr
