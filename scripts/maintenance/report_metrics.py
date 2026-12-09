#!/usr/bin/env python3
"""Generate the P4-21 metric tables from the recorded training experiments.

The three tables this prints are the ones ``P4-04``, ``P4-08`` and the phase gate paste: the seven
SRS Table 6-1 metrics (AL-01..AL-07), the ablation deltas against the E0 control, and the
reproducibility comparison of one configuration run twice.

**Where the numbers come from.** The ``train_experiment`` rows of the database named by ``DB_DSN``
(or ``--db``), or a JSON export of the same columns (``--runs``) so the check runs on committed
fixtures without a GPU. A JSON export is either the bare list of row objects or an object whose
``experiments`` key holds that list.

**What the table can and cannot say.** The experiment table records one average recall per run, not
a per-class split, and it has no count-deviation column. With `--per-class <delivered metrics.json>`
the AL-03 section is judged on that delivered version's four per-class recalls; without it AL-03 is
reported as *missing* instead of printing the average four times. AL-07 is reported as not recorded.
Both are facts about the recorded data, not errors - P4-04 is where a missing metric is explained,
and a number invented here is exactly the drift this script exists to stop.

**Refusals.** Exit 1, with one sentence naming the row and the column, when a required metric column
is missing or NULL, when two rows share an ``exp_name``, when there is no baseline row
(``is_baseline=1`` or ``exp_name E0``) for the ablation table, or when the reproducibility pair
(``E0`` and ``E0-repeat``) differs by 1 % or more on any metric. A run without its repeat is
reported as *not measured*, never as reproducible. ``--allow-reproducibility-miss`` renders such a
pair with an explicit ``NOT MET`` line instead of refusing - the numbers are still printed, so a
measured miss can be reported honestly; without the flag the refusal stands.

**Determinism.** Rows are printed baseline first, then the improvements by name, then the repeats.
The text carries no timestamp, so a test may compare it byte for byte.

Usage:
    python scripts/maintenance/report_metrics.py --runs tests/fixtures/experiments.json
    python scripts/maintenance/report_metrics.py --db sqlite:///data/app.db --json data/metrics.json
    python scripts/maintenance/report_metrics.py --db sqlite:///data/app.db \
        --per-class models/v8n-A3/metrics.json --per-class-run A3
    python scripts/maintenance/report_metrics.py                      # DB_DSN, or the dev database default
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "server") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "server"))

from app.db import dsn_from_env, engine_from_dsn  # noqa: E402
from app.models import TrainExperiment  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

#: The four classes of SRS section 5.1, in the order ``labels.txt`` must match (data model 3.6).
CLASS_CODES = ("holothurian", "strongylocentrotus", "chlamys", "asterias")

#: The five measured columns every run must carry; a NULL in one cannot go into a results table.
REQUIRED_COLUMNS = ("map50", "map50_95", "recall_avg", "fps", "params_m")

#: P4-08: two runs of one configuration must differ by less than this on every metric.
TOLERANCE_PERCENT = 1.0

#: The control's name and the suffix that marks its second run; P4-08's pair is E0 / E0-repeat.
BASELINE_NAME = "E0"
REPEAT_SUFFIX = "-repeat"

#: Metric columns compared for reproducibility, in table order.
REPRODUCIBILITY_COLUMNS = ("map50", "map50_95", "recall_avg", "fps", "params_m")

#: The columns read from a run row; nothing else in the export is used.
RUN_COLUMNS = (
    "exp_name",
    "dataset_snapshot",
    "split_ratio",
    "seed",
    "epochs",
    "batch_size",
    "lr",
    "augment_json",
    "map50",
    "map50_95",
    "recall_avg",
    "fps",
    "params_m",
    "is_baseline",
    "note",
)


class Refusal(Exception):
    """A record this script will not turn into a table."""


def _flag(value: Any) -> bool:
    """A database SMALLINT or a JSON boolean as a bool; anything else is not a baseline mark."""
    return value is True or value == 1 or value == "1"


def _is_baseline(row: dict[str, Any]) -> bool:
    """The control is the row named E0 or the row the table marks ``is_baseline=1``."""
    return row.get("exp_name") == BASELINE_NAME or _flag(row.get("is_baseline"))


def _number(row: dict[str, Any], column: str) -> float:
    """One required metric as a float, refusing with the row and column that cannot supply it."""
    name = row["exp_name"]
    if column not in row:
        raise Refusal(f"{name}: required metric column '{column}' is missing from the run record")
    value = row[column]
    if value is None:
        raise Refusal(f"{name}: required metric column '{column}' is NULL")
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise Refusal(f"{name}: required metric column '{column}' is not a number: {value!r}")
    number = float(value)
    if column in ("fps", "params_m"):
        if number <= 0:
            raise Refusal(f"{name}: required metric column '{column}' must be positive: {number}")
    elif not 0.0 <= number <= 1.0:
        raise Refusal(
            f"{name}: required metric column '{column}' is a ratio outside 0..1: {number}"
        )
    return number


def read_json(path: Path) -> list[dict[str, Any]]:
    """The run rows of a JSON export, in file order."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise Refusal(f"{path}: cannot read the run export ({error.strerror or error})") from error
    except json.JSONDecodeError as error:
        raise Refusal(f"{path}: is not valid JSON ({error.msg} at line {error.lineno})") from error
    if isinstance(payload, dict):
        for key in ("experiments", "runs"):
            if key in payload:
                payload = payload[key]
                break
        else:
            raise Refusal(
                f"{path}: expected a list of run rows, or an object with an 'experiments' list"
            )
    if not isinstance(payload, list):
        raise Refusal(f"{path}: expected a list of run rows, got {type(payload).__name__}")
    rows: list[dict[str, Any]] = []
    for index, row in enumerate(payload, start=1):
        if not isinstance(row, dict):
            raise Refusal(f"{path}: row {index} is {type(row).__name__}, not a run row")
        rows.append({column: row[column] for column in RUN_COLUMNS if column in row})
    return rows


def _row_of_experiment(row: TrainExperiment) -> dict[str, Any]:
    """One ORM row as the same plain mapping a JSON export would give."""
    return {
        "exp_name": row.exp_name,
        "dataset_snapshot": row.dataset_snapshot,
        "split_ratio": row.split_ratio,
        "seed": row.seed,
        "epochs": row.epochs,
        "batch_size": row.batch_size,
        "lr": None if row.lr is None else float(row.lr),
        "augment_json": row.augment_json,
        "map50": None if row.map50 is None else float(row.map50),
        "map50_95": None if row.map50_95 is None else float(row.map50_95),
        "recall_avg": None if row.recall_avg is None else float(row.recall_avg),
        "fps": None if row.fps is None else float(row.fps),
        "params_m": None if row.params_m is None else float(row.params_m),
        "is_baseline": int(row.is_baseline or 0),
        "note": row.note,
    }


def read_database(dsn: str) -> list[dict[str, Any]]:
    """The `train_experiment` rows of the database the DSN names, in insertion order."""
    engine = engine_from_dsn(dsn)
    try:
        with Session(engine) as session:
            records = session.scalars(
                select(TrainExperiment).order_by(TrainExperiment.exp_id)
            ).all()
            rows = [_row_of_experiment(record) for record in records]
    except SQLAlchemyError as error:
        raise Refusal(
            f"{dsn}: cannot read the train_experiment table ({type(error).__name__}: {error})"
        ) from error
    finally:
        engine.dispose()
    return rows


def read_per_class(path: Path, *, run: str | None = None) -> dict[str, Any]:
    """A delivered metrics.json's per-class recall, validated against the four class codes.

    `run` names the `train_experiment` row the file belongs to; the delivered directory is
    ``v8n-A3`` while the row is ``A3``, so the caller may pass the row name.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise Refusal(
            f"{path}: cannot read the metrics file ({error.strerror or error})"
        ) from error
    except json.JSONDecodeError as error:
        raise Refusal(f"{path}: is not valid JSON ({error.msg} at line {error.lineno})") from error
    per_class = payload.get("per_class") if isinstance(payload, dict) else None
    if not isinstance(per_class, dict):
        raise Refusal(
            f"{path}: no 'per_class' table; point --per-class at a delivered metrics.json"
        )
    values: dict[str, float] = {}
    for code in CLASS_CODES:
        entry = per_class.get(code)
        if not isinstance(entry, dict) or "recall" not in entry:
            raise Refusal(f"{path}: per_class is missing a recall for '{code}'")
        recall = entry["recall"]
        if isinstance(recall, bool) or not isinstance(recall, int | float):
            raise Refusal(f"{path}: per_class['{code}'].recall is not a number: {recall!r}")
        if not 0.0 <= float(recall) <= 1.0:
            raise Refusal(f"{path}: per_class['{code}'].recall is outside 0..1: {recall!r}")
        values[code] = float(recall)
    return {
        "run": run or path.parent.name,
        "values": values,
        "verdicts": {code: value >= 0.75 for code, value in values.items()},
    }


def _ordered_runs(
    baseline: dict[str, Any],
    improvements: list[dict[str, Any]],
    repeats: list[dict[str, Any]],
) -> list[str]:
    """Baseline, then the improvements by name, then the repeats - the same list every run."""
    return (
        [baseline["exp_name"]]
        + sorted(row["exp_name"] for row in improvements)
        + sorted(row["exp_name"] for row in repeats)
    )


def _percent_difference(reference: float, value: float) -> float:
    """The difference as a percentage of the reference; a zero reference is infinite unless equal."""
    if reference == 0:
        return 0.0 if value == 0 else math.inf
    return abs(value - reference) / abs(reference) * 100.0


def prepare(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate the run rows and pick out the baseline, the improvements and the repeat."""
    if not rows:
        raise Refusal(
            "no experiment rows: the experiment table is empty, so there is no table to report"
        )

    seen: set[str] = set()
    for index, row in enumerate(rows, start=1):
        name = row.get("exp_name")
        if not isinstance(name, str) or not name.strip():
            raise Refusal(
                f"row {index}: exp_name is empty, so the row cannot be named in the table"
            )
        if name in seen:
            raise Refusal(
                f"duplicate exp_name '{name}': it names more than one row, so one experiment "
                "would be reported twice"
            )
        seen.add(name)

    baselines = [row for row in rows if _is_baseline(row)]
    if not baselines:
        names = ", ".join(sorted(seen))
        raise Refusal(
            f"no baseline row: no row has is_baseline=1 and none is named '{BASELINE_NAME}', "
            f"so the ablation deltas have no control (rows: {names})"
        )
    if len(baselines) > 1:
        names = ", ".join(row["exp_name"] for row in baselines)
        raise Refusal(
            f"more than one baseline row ({names}): the ablation deltas have no single control"
        )
    baseline = baselines[0]
    repeat_name = f"{baseline['exp_name']}{REPEAT_SUFFIX}"
    repeats = [row for row in rows if row["exp_name"] == repeat_name]
    improvements = [row for row in rows if row is not baseline and row["exp_name"] != repeat_name]

    for row in rows:
        for column in REQUIRED_COLUMNS:
            row[column] = _number(row, column)

    return {
        "baseline": baseline,
        "repeats": repeats,
        "improvements": improvements,
        "names": _ordered_runs(baseline, improvements, repeats),
    }


def _values(prepared: dict[str, Any], key: str) -> dict[str, float | None]:
    """Every run's value of one recorded column, keyed by exp_name."""
    base = prepared["baseline"]
    rows = [base, *prepared["improvements"], *prepared["repeats"]]
    return {row["exp_name"]: row[key] for row in rows}


def _ratios(prepared: dict[str, Any], key: str) -> dict[str, float | None]:
    """Every run's value of one column as a ratio of the baseline's; the baseline itself is 1.0."""
    base = prepared["baseline"]
    baseline_value = base[key]
    rows = [base, *prepared["improvements"], *prepared["repeats"]]
    return {row["exp_name"]: (1.0 if row is base else row[key] / baseline_value) for row in rows}


def _reproducibility(prepared: dict[str, Any], *, allow_miss: bool = False) -> dict[str, Any]:
    """P4-08's comparison of the baseline and its repeat, or the reason it cannot be measured."""
    baseline = prepared["baseline"]
    repeats = prepared["repeats"]
    result: dict[str, Any] = {
        "pair": [baseline["exp_name"], f"{baseline['exp_name']}{REPEAT_SUFFIX}"],
        "tolerance_percent": TOLERANCE_PERCENT,
    }
    if not repeats:
        result["status"] = "not_measured"
        result["reason"] = (
            f"no '{baseline['exp_name']}{REPEAT_SUFFIX}' row: one run of a configuration is not "
            "evidence of reproducibility"
        )
        result["metrics"] = []
        return result

    repeat = repeats[0]
    comparisons = []
    for column in REPRODUCIBILITY_COLUMNS:
        reference = baseline[column]
        value = repeat[column]
        percent = _percent_difference(reference, value)
        comparisons.append(
            {
                "metric": column,
                "baseline": reference,
                "repeat": value,
                "difference": value - reference,
                "percent": percent,
                "within": percent < TOLERANCE_PERCENT,
            }
        )

    offenders = [item for item in comparisons if not item["within"]]
    if offenders and not allow_miss:
        details = "; ".join(
            f"{item['metric']} {item['baseline']:.4f} vs {item['repeat']:.4f} "
            f"({item['percent']:.2f} %)"
            for item in offenders
        )
        raise Refusal(
            f"reproducibility pair {baseline['exp_name']}/{repeat['exp_name']} differs by "
            f"{TOLERANCE_PERCENT:g} % or more: {details}"
        )

    result["status"] = "failed" if offenders else "pass"
    result["metrics"] = comparisons
    result["offenders"] = [item["metric"] for item in offenders]
    return result


def build_report(
    rows: list[dict[str, Any]],
    *,
    source: str,
    per_class: dict[str, Any] | None = None,
    allow_miss: bool = False,
) -> dict[str, Any]:
    """The whole report as plain data; raises Refusal before any table is printed."""
    prepared = prepare(rows)
    if per_class and per_class["run"] not in prepared["names"]:
        raise Refusal(
            f"per-class run '{per_class['run']}' is not one of the report's runs "
            f"({', '.join(prepared['names'])}); pass --per-class-run with the row name"
        )
    baseline = prepared["baseline"]
    baseline_name = baseline["exp_name"]

    map50 = _values(prepared, "map50")
    map50_95 = _values(prepared, "map50_95")
    recall = _values(prepared, "recall_avg")
    fps = _values(prepared, "fps")
    params = _values(prepared, "params_m")

    deltas = {
        name: (None if name == baseline_name else value - map50[baseline_name])
        for name, value in map50.items()
    }
    delta_95 = {
        name: (None if name == baseline_name else value - map50_95[baseline_name])
        for name, value in map50_95.items()
    }
    fps_ratios = _ratios(prepared, "fps")
    params_ratios = _ratios(prepared, "params_m")

    metrics: list[dict[str, Any]] = [
        {"id": "AL-01", "metric": "mAP@0.5", "target": ">= 0.75", "values": map50},
        {"id": "AL-02", "metric": "mAP@0.5:0.95", "target": ">= 0.45", "values": map50_95},
        {
            "id": "AL-03",
            "metric": "Per-class recall",
            "target": ">= 0.75 for all four classes",
            "values": recall,
            "status": "recorded" if per_class else "average_only",
            "reason": (
                f"the per-class split is recorded for {per_class['run']} in section 1.1; the "
                "other runs carry the average only"
                if per_class
                else "train_experiment records recall_avg only: the per-class split is missing "
                "for every run, so the average cannot stand in for the four classes"
            ),
        },
        {
            "id": "AL-04",
            "metric": "mAP@0.5 improvement over E0",
            "target": ">= +0.03",
            "values": deltas,
        },
        {
            "id": "AL-05",
            "metric": "Inference speed",
            "target": ">= 90 % of E0",
            "values": fps_ratios,
            "absolute": fps,
            "unit": "fps ratio to the baseline",
        },
        {
            "id": "AL-06",
            "metric": "Parameters",
            "target": "<= +20 % of E0",
            "values": params_ratios,
            "absolute": params,
            "unit": "parameter ratio to the baseline",
        },
        {
            "id": "AL-07",
            "metric": "Count deviation",
            "target": "<= 15 %",
            "status": "missing",
            "reason": (
                "train_experiment has no count-deviation column: AL-07 is the manual clip count "
                "of AC-33, not a training metric"
            ),
        },
    ]

    ablation = [
        {
            "exp_name": row["exp_name"],
            "note": row.get("note"),
            "map50": map50[row["exp_name"]],
            "delta_map50": deltas[row["exp_name"]],
            "map50_95": map50_95[row["exp_name"]],
            "delta_map50_95": delta_95[row["exp_name"]],
            "fps_ratio": fps_ratios[row["exp_name"]],
            "params_ratio": params_ratios[row["exp_name"]],
        }
        for row in sorted(prepared["improvements"], key=lambda row: row["exp_name"])
    ]

    return {
        "source": source,
        "baseline": baseline_name,
        "runs": prepared["names"],
        "metrics": metrics,
        "al03_per_class": (
            {
                "classes": list(CLASS_CODES),
                "runs": prepared["names"],
                "status": "recorded",
                "run": per_class["run"],
                "target": 0.75,
                "values": per_class["values"],
                "verdicts": per_class["verdicts"],
            }
            if per_class
            else {
                "classes": list(CLASS_CODES),
                "runs": prepared["names"],
                "status": "missing",
                "reason": (
                    "train_experiment records recall_avg only: the per-class split is missing "
                    "for every run"
                ),
            }
        ),
        "ablation": ablation,
        "reproducibility": _reproducibility(prepared, allow_miss=allow_miss),
    }


def _cell(text: str) -> str:
    """A table cell that cannot break the row: no pipes and no newlines."""
    return " ".join(text.replace("|", "\\|").split())


def _metric_cell(metric: dict[str, Any], name: str) -> str:
    """One cell of the AL table; a metric the table does not hold says so instead of a number."""
    if "values" not in metric:
        return "not recorded"
    value = metric["values"][name]
    if value is None:
        return "-"
    if metric["id"] == "AL-04":
        return f"{value:+.4f}"
    return f"{value:.4f}"


def render_markdown(report: dict[str, Any]) -> str:
    """The report as Markdown, in the order the task names the tables."""
    names = report["runs"]
    baseline = report["baseline"]
    metrics = {metric["id"]: metric for metric in report["metrics"]}
    lines = [
        "# P4-21 metric tables",
        "",
        f"Source: {report['source']}",
        "",
        f"Baseline: `{baseline}`. Runs: {', '.join(f'`{name}`' for name in names)}.",
        "",
        "## 1. Algorithm metrics (SRS Table 6-1, AL-01..AL-07)",
        "",
        "Targets: AL-01 >= 0.75, AL-02 >= 0.45, AL-03 >= 0.75 per class, AL-04 >= +0.03, "
        "AL-05 >= 90 % of E0, AL-06 <= +20 % of E0, AL-07 <= 15 %.",
        "",
        "| Run | AL-01 mAP@0.5 | AL-02 mAP@0.5:0.95 | AL-03 recall (average) | "
        "AL-04 delta mAP@0.5 vs E0 | AL-05 FPS (share of E0) | AL-06 params M (share of E0) | "
        "AL-07 count deviation |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name in names:
        lines.append(
            f"| {name} | {_metric_cell(metrics['AL-01'], name)} | "
            f"{_metric_cell(metrics['AL-02'], name)} | "
            f"{_metric_cell(metrics['AL-03'], name)} | "
            f"{_metric_cell(metrics['AL-04'], name)} | "
            f"{metrics['AL-05']['absolute'][name]:.2f} "
            f"({metrics['AL-05']['values'][name] * 100:.1f} %) | "
            f"{metrics['AL-06']['absolute'][name]:.2f} "
            f"({metrics['AL-06']['values'][name] * 100:.1f} %) | not recorded |"
        )
    per_class_block = report["al03_per_class"]
    if per_class_block["status"] == "recorded":
        run = per_class_block["run"]
        lines += [
            "",
            f"AL-03 is judged on `{run}`'s delivered `metrics.json`; the other runs record one "
            "average. AL-07 has no column in `train_experiment`, so only the manual clip count "
            "of AC-33 can supply it.",
            "",
            "### 1.1 AL-03 per-class recall",
            "",
            "| Class | " + " | ".join(names) + " | AL-03 (>= 0.75) |",
            "|---" * (len(names) + 2) + "|",
        ]
        for code in CLASS_CODES:
            cells = " | ".join(
                f"{per_class_block['values'][code]:.4f}" if name == run else "missing"
                for name in names
            )
            verdict = "pass" if per_class_block["verdicts"][code] else "**miss**"
            lines.append(f"| {code} | {cells} | {verdict} |")
        average_cells = " | ".join(f"{metrics['AL-03']['values'][name]:.4f}" for name in names)
        lines.append(f"| Average (`recall_avg`, not per class) | {average_cells} | |")
        misses = [code for code, ok in per_class_block["verdicts"].items() if not ok]
        lines += [
            "",
            (
                f"AL-03 misses on {', '.join(misses)}: recall below 0.75 on the frozen test split."
                if misses
                else "AL-03 passes on all four classes."
            ),
            "",
            "## 2. Ablation against E0",
        ]
    else:
        lines += [
            "",
            "AL-03 records one average per run; its per-class split is in section 1.1. AL-07 has "
            "no column in `train_experiment`, so only the manual clip count of AC-33 can supply "
            "it.",
            "",
            "### 1.1 AL-03 per-class recall",
            "",
            "| Class | " + " | ".join(names) + " |",
            "|---" * (len(names) + 1) + "|",
        ]
        for code in CLASS_CODES:
            cells = " | ".join("missing" for _ in names)
            lines.append(f"| {code} | {cells} |")
        average_cells = " | ".join(f"{metrics['AL-03']['values'][name]:.4f}" for name in names)
        lines.append(f"| Average (`recall_avg`, not per class) | {average_cells} |")
        lines += [
            "",
            "The per-class split is missing: `train_experiment` records `recall_avg` only, so "
            "the average is not repeated as four class values and AL-03 cannot be judged from "
            "these rows.",
            "",
            "## 2. Ablation against E0",
        ]
    lines += [
        "",
        "| Run | Change | mAP@0.5 | Delta mAP@0.5 vs E0 | mAP@0.5:0.95 | "
        "Delta mAP@0.5:0.95 vs E0 | FPS ratio | Params ratio |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for item in report["ablation"]:
        lines.append(
            f"| {item['exp_name']} | {_cell(str(item.get('note') or ''))} | {item['map50']:.4f} | "
            f"{item['delta_map50']:+.4f} | {item['map50_95']:.4f} | "
            f"{item['delta_map50_95']:+.4f} | {item['fps_ratio']:.3f} | "
            f"{item['params_ratio']:.3f} |"
        )
    if not report["ablation"]:
        lines.append("| (none) | no improvement row is recorded yet | | | | | | |")
    lines += [
        "",
        "Ratios are against E0: AL-05 needs an FPS ratio of at least 0.90, AL-06 a parameter ratio "
        "of at most 1.20, and AL-04 a map50 delta of at least +0.03.",
        "",
        "## 3. Reproducibility (P4-08)",
        "",
    ]
    reproducibility = report["reproducibility"]
    if reproducibility["status"] == "not_measured":
        lines.append(f"Not measured: {reproducibility['reason']}.")
    else:
        lines += [
            f"Pair: `{baseline}` / `{reproducibility['pair'][1]}`. Tolerance: less than "
            f"{reproducibility['tolerance_percent']:g} % on every metric.",
            "",
            "| Metric | Baseline | Repeat | Difference | Difference % | Within tolerance |",
            "|---|---|---|---|---|---|",
        ]
        for item in reproducibility["metrics"]:
            digits = 2 if item["metric"] in ("fps", "params_m") else 4
            lines.append(
                f"| {item['metric']} | {item['baseline']:.{digits}f} | "
                f"{item['repeat']:.{digits}f} | {item['difference']:+.{digits}f} | "
                f"{item['percent']:.2f} % | {'yes' if item['within'] else 'no'} |"
            )
        if reproducibility["status"] == "failed":
            offenders = ", ".join(reproducibility["offenders"])
            verb = "differs" if len(reproducibility["offenders"]) == 1 else "differ"
            lines += [
                "",
                f"Result: NOT MET - {offenders} {verb} by "
                f"{reproducibility['tolerance_percent']:g} % or more.",
            ]
        else:
            lines += [
                "",
                f"Result: PASS - every metric differs by less than "
                f"{reproducibility['tolerance_percent']:g} %.",
            ]
    lines.append("")
    return "\n".join(lines)


def write_json(report: dict[str, Any], path: Path) -> None:
    """The machine-readable copy, stable key order and no timestamp."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--runs", type=Path, help="a JSON export of train_experiment rows")
    source.add_argument("--db", help="a database DSN; defaults to DB_DSN or the dev database")
    parser.add_argument(
        "--md",
        type=Path,
        help="write the Markdown here; without it the Markdown prints to stdout",
    )
    parser.add_argument("--json", dest="json_path", type=Path, help="write the JSON report here")
    parser.add_argument(
        "--per-class",
        type=Path,
        help="a delivered metrics.json whose per-class table supplies AL-03",
    )
    parser.add_argument(
        "--per-class-run",
        default=None,
        help="the train_experiment row the per-class file belongs to; defaults to its directory",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="RUN",
        help="drop a row by exp_name (e.g. a pre-campaign run); repeatable",
    )
    parser.add_argument(
        "--allow-reproducibility-miss",
        action="store_true",
        help="render a measured reproducibility miss with a NOT MET line instead of refusing",
    )
    args = parser.parse_args(argv)

    try:
        if args.runs is not None:
            rows = read_json(args.runs)
            source_label = f"`{args.runs.as_posix()}` (JSON export of `train_experiment` rows)"
        else:
            dsn = args.db or dsn_from_env()
            rows = read_database(dsn)
            source_label = f"`train_experiment` rows from `{dsn}`"
        if args.exclude:
            present = {row.get("exp_name") for row in rows}
            unknown = set(args.exclude) - present
            if unknown:
                raise Refusal(
                    f"--exclude names a run that is not in the report: {', '.join(sorted(unknown))}"
                )
            rows = [row for row in rows if row.get("exp_name") not in set(args.exclude)]
            if not rows:
                raise Refusal(f"--exclude removed every row ({', '.join(args.exclude)})")
        if args.per_class is None and args.per_class_run is not None:
            raise Refusal("--per-class-run needs --per-class; the run name alone does nothing")
        per_class = (
            read_per_class(args.per_class, run=args.per_class_run)
            if args.per_class is not None
            else None
        )
        report = build_report(
            rows,
            source=source_label,
            per_class=per_class,
            allow_miss=args.allow_reproducibility_miss,
        )
        markdown = render_markdown(report)
    except Refusal as refusal:
        print(f"refused: {refusal}", file=sys.stderr)
        return 1

    if args.json_path is not None:
        write_json(report, args.json_path)
        print(f"wrote {args.json_path.as_posix()}")
    if args.md is None:
        print(markdown)
    else:
        args.md.parent.mkdir(parents=True, exist_ok=True)
        args.md.write_text(markdown, encoding="utf-8")
        print(f"wrote {args.md.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
