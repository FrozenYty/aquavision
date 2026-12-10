"""Tests for scripts/training/train_experiment.py (P4-01b).

The GPU parts are exercised by the runs; these tests pin what must not drift: the config digest, the
run manifest's pins, the parser that turns the ultralytics result into the per-class table, and the
dry run that must not import torch.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml
from app.db import engine_from_dsn
from app.models import TrainExperiment
from sqlalchemy import select
from sqlalchemy.orm import Session

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts" / "training"))
import train_experiment as harness  # noqa: E402

CONFIG = yaml.safe_load((REPO / "configs" / "experiments" / "E0.yaml").read_text(encoding="utf-8"))


def test_the_config_hash_and_manifest_pins(tmp_path: Path) -> None:
    assert harness.config_hash(CONFIG) == harness.config_hash(dict(reversed(list(CONFIG.items()))))
    assert harness.config_hash({**CONFIG, "seed": 43}) != harness.config_hash(CONFIG)
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(
        json.dumps(
            {"manifest": {"sha256": "a" * 64, "lines": 3}, "splits": {"train": {"images": 2}}}
        ),
        encoding="utf-8",
    )
    config = {**CONFIG, "snapshot_file": str(snapshot)}
    manifest = harness.run_manifest(config, git_commit="0" * 40, env={"torch": "x"})
    for key in ("config_sha256", "dataset_sha256", "git_commit", "seed", "epochs", "batch", "lr0"):
        assert key in manifest, key
    assert manifest["config_sha256"] == harness.config_hash(config)
    assert manifest["dataset_sha256"] == "a" * 64


def test_the_manifest_records_the_attention_block(tmp_path: Path) -> None:
    config = {**CONFIG, "snapshot_file": str(tmp_path / "missing.json")}
    assert harness.run_manifest(config, git_commit="0" * 40, env={})["attention"] == "none"
    ema = {**config, "attention": "ema"}
    assert harness.run_manifest(ema, git_commit="0" * 40, env={})["attention"] == "ema"


def test_the_manifest_records_the_box_loss(tmp_path: Path) -> None:
    config = {**CONFIG, "snapshot_file": str(tmp_path / "missing.json")}
    assert harness.run_manifest(config, git_commit="0" * 40, env={})["loss"] == "ciou"
    wiou = {**config, "loss": "wiou"}
    assert harness.run_manifest(wiou, git_commit="0" * 40, env={})["loss"] == "wiou"


def test_metrics_carry_per_class_recall_in_the_dictionary_order() -> None:
    names = {0: "holothurian", 1: "strongylocentrotus", 2: "chlamys", 3: "asterias"}
    box = SimpleNamespace(
        map50=0.7,
        map=0.5,
        mr=0.66,
        p=np.array([0.8, 0.75, 0.6, 0.9]),
        r=np.array([0.77, 0.71, 0.62, 0.81]),
        ap50=np.array([0.8, 0.7, 0.5, 0.9]),
        ap=np.array([0.6, 0.5, 0.4, 0.7]),
        ap_class_index=np.array([0, 1, 2, 3]),
    )
    metrics = harness.parse_metrics(
        SimpleNamespace(box=box, names=names, speed={"inference": 2.5}), params_m=3.14
    )
    assert metrics["map50"] == pytest.approx(0.7)
    assert metrics["fps"] == pytest.approx(400.0)
    assert metrics["per_class"]["chlamys"]["recall"] == pytest.approx(0.62)
    assert metrics["per_class"]["holothurian"]["map50"] == pytest.approx(0.8)


def test_a_dry_run_needs_no_torch(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        yaml.safe_dump({**CONFIG, "snapshot_file": str(tmp_path / "missing.json")}),
        encoding="utf-8",
    )
    completed = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "training" / "train_experiment.py"),
            "--dry-run",
            "--config",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert completed.returncode == 0, completed.stderr
    assert "config_sha256" in completed.stdout


def test_the_row_is_recorded_and_a_baseline_clears_the_old_flag(tmp_path: Path) -> None:
    dsn = f"sqlite:///{(tmp_path / 'runs.db').as_posix()}"
    manifest = {
        "config_sha256": "b" * 64,
        "git_commit": "c" * 40,
        "dataset": {"snapshot": "S", "sha256": "d" * 64},
    }
    metrics = {"map50": 0.7, "map50_95": 0.5, "recall_avg": 0.66, "fps": 400.0, "params_m": 3.14}
    harness.record_run(dsn, {**CONFIG, "experiment": "OLD", "baseline": True}, metrics, manifest)
    exp_id = harness.record_run(
        dsn, {**CONFIG, "experiment": "E0", "baseline": True}, metrics, manifest
    )
    engine = engine_from_dsn(dsn)
    with Session(engine) as session:
        rows = session.scalars(select(TrainExperiment).order_by(TrainExperiment.exp_id)).all()
        assert session.get(TrainExperiment, exp_id).exp_name == "E0"
        assert [row.is_baseline for row in rows] == [0, 1]
        assert rows[-1].dataset_snapshot == "S"


def test_delivery_writes_the_tracked_files_and_the_local_report(tmp_path: Path) -> None:
    run = tmp_path / "runs" / "E-test"
    (run / "weights").mkdir(parents=True)
    (run / "weights" / "best.pt").write_bytes(b"weights")
    (run / "results.csv").write_text("epoch,map50\n1,0.7\n", encoding="utf-8")
    labels = tmp_path / "labels.txt"
    labels.write_text("holothurian\nstrongylocentrotus\nchlamys\nasterias\n", encoding="utf-8")
    metrics = {"map50": 0.7, "map50_95": 0.5, "recall_avg": 0.66, "fps": 400.0, "params_m": 3.14}
    version_dir = tmp_path / "models" / "v8n-E-test"

    paths = harness.deliver(run, version_dir, labels, metrics, export=False)

    assert {path.name for path in paths} >= {"best.pt", "labels.txt", "metrics.json", "report.md"}
    assert (version_dir / "best.pt").read_bytes() == b"weights"
    delivered = json.loads((version_dir / "metrics.json").read_text(encoding="utf-8"))
    assert delivered["map50"] == 0.7
    assert delivered["weights"] == harness.portable_path(version_dir / "best.pt")
    assert delivered["weights"] != str(run / "weights" / "best.pt")
    assert "# Evaluation report" in (version_dir / "report.md").read_text(encoding="utf-8")


def test_deliver_only_copies_an_existing_run(tmp_path: Path) -> None:
    run = tmp_path / "run"
    (run / "weights").mkdir(parents=True)
    (run / "weights" / "best.pt").write_bytes(b"weights")
    (run / "metrics.json").write_text(
        json.dumps(
            {"map50": 0.7, "map50_95": 0.5, "recall_avg": 0.66, "fps": 400.0, "params_m": 3.14}
        ),
        encoding="utf-8",
    )
    labels = tmp_path / "labels.txt"
    labels.write_text("holothurian\nstrongylocentrotus\nchlamys\nasterias\n", encoding="utf-8")
    config = tmp_path / "config.yaml"
    config.write_text(
        yaml.safe_dump({**CONFIG, "version": "v8n-test", "labels": str(labels)}), encoding="utf-8"
    )
    version_dir = tmp_path / "models" / "v8n-test"

    result = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "training" / "train_experiment.py"),
            "--config",
            str(config),
            "--deliver-only",
            "--run",
            str(run),
            "--version-dir",
            str(version_dir),
            "--no-export",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert (version_dir / "best.pt").read_bytes() == b"weights"
    assert (version_dir / "metrics.json").is_file()
    assert (version_dir / "report.md").is_file()


def test_the_export_lands_beside_the_version_not_in_the_run(tmp_path: Path) -> None:
    torch = pytest.importorskip("torch")
    pytest.importorskip("ultralytics")
    from ultralytics import YOLO

    run = tmp_path / "run"
    (run / "weights").mkdir(parents=True)
    torch.save({"model": YOLO("yolov8n.yaml").model}, run / "weights" / "best.pt")
    labels = tmp_path / "labels.txt"
    labels.write_text("holothurian\nstrongylocentrotus\nchlamys\nasterias\n", encoding="utf-8")
    version_dir = tmp_path / "models" / "v8n-export-test"
    metrics = {"map50": 0.7, "map50_95": 0.5, "recall_avg": 0.66, "fps": 400.0, "params_m": 3.14}

    harness.deliver(run, version_dir, labels, metrics, export=True)

    assert (version_dir / "best.onnx").is_file()
    assert not (run / "weights" / "best.onnx").exists()
    delivered = json.loads((version_dir / "metrics.json").read_text(encoding="utf-8"))
    assert delivered["onnx"] == harness.portable_path(version_dir / "best.onnx")


def test_delivery_refuses_a_missing_weight(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exc:
        harness.deliver(
            tmp_path / "run", tmp_path / "models" / "v", tmp_path / "labels.txt", {}, export=False
        )
    assert "best.pt" in str(exc.value)
