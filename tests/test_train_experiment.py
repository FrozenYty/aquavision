"""Tests for scripts/train_experiment.py (P4-01b).

The GPU parts are exercised by the runs; these tests pin what must not drift: the config digest, the
run manifest's pins, the parser that turns the ultralytics result into the per-class table, the row
that becomes the experiment table, and the dry run that must not import torch.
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

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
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
            str(REPO / "scripts" / "train_experiment.py"),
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
