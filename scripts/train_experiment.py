"""Train, evaluate and record one experiment from a YAML configuration (P4-01b).

One config, one run, one row: the config is hashed into the run manifest with the frozen snapshot's
digest, the commit and the environment; the test split is evaluated once. `--dry-run` prints the
manifest without torch.

Usage:
    python scripts/train_experiment.py --config configs/experiments/E0.yaml [--dry-run]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server"))

from app.db import Base, dsn_from_env, engine_from_dsn  # noqa: E402
from app.models import TrainExperiment  # noqa: E402
from sqlalchemy import update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

#: The four classes, in the order `labels.txt` and `species_dict` must agree on (data model 3.6).
CLASS_CODES = ("holothurian", "strongylocentrotus", "chlamys", "asterias")
REQUIRED = (
    "experiment",
    "version",
    "model",
    "data",
    "snapshot",
    "split_ratio",
    "imgsz",
    "epochs",
    "batch",
    "seed",
    "optimizer",
    "lr0",
    "device",
    "workers",
    "project",
    "name",
)
TRAIN_KEYS = (
    "epochs",
    "imgsz",
    "batch",
    "seed",
    "device",
    "workers",
    "optimizer",
    "lr0",
    "lrf",
    "momentum",
    "weight_decay",
    "patience",
)


def read_config(path: Path) -> dict:
    """The configuration as a dict, refusing a missing key by name."""
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise SystemExit(f"{path}: the configuration is not a mapping")
    missing = [key for key in REQUIRED if key not in config]
    if missing:
        raise SystemExit(f"{path}: missing {', '.join(missing)}")
    return config


def config_hash(config: dict) -> str:
    """SHA-256 of canonical JSON, so key order and whitespace do not change the identity."""
    canonical = json.dumps(config, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def env_versions(*, read_torch: bool = True) -> dict:
    """The stack; a dry run reads metadata only, so it never imports torch or ultralytics."""
    versions = {"python": platform.python_version(), "platform": platform.platform()}
    for name in ("torch", "ultralytics"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = "not installed"
    if read_torch:
        try:
            import torch

            versions.update(
                cuda=torch.version.cuda,
                cuda_available=bool(torch.cuda.is_available()),
                gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
            )
        except ImportError:
            versions["torch"] = "not installed"
    return versions


def run_manifest(config: dict, *, git_commit: str, env: dict) -> dict:
    """Everything a reader needs to repeat the run: the config, the dataset, the commit, the env."""
    path = Path(config.get("snapshot_file", "data/frozen/snapshot.json"))
    dataset = {"snapshot": config["snapshot"], "status": "missing", "path": path.as_posix()}
    if path.is_file():
        summary = json.loads(path.read_text(encoding="utf-8"))
        dataset = {
            "snapshot": summary.get("snapshot", config["snapshot"]),
            "sha256": summary["manifest"]["sha256"],
            "lines": summary["manifest"]["lines"],
            "status": "frozen",
        }
    return {
        "config_sha256": config_hash(config),
        "dataset_sha256": dataset.get("sha256"),
        "experiment": config["experiment"],
        "seed": config["seed"],
        "epochs": config["epochs"],
        "batch": config["batch"],
        "lr0": config["lr0"],
        "optimizer": config["optimizer"],
        "imgsz": config["imgsz"],
        "augment": config.get("augment", {}),
        "dataset": dataset,
        "git_commit": git_commit,
        "env": env,
    }


def parse_metrics(result, *, params_m: float) -> dict:
    """The five recorded metrics plus the per-class table, in the class order."""
    box, names = result.box, result.names
    per_class = {
        names[int(index)]: {
            "precision": float(box.p[position]),
            "recall": float(box.r[position]),
            "map50": float(box.ap50[position]),
            "map50_95": float(box.ap[position]),
        }
        for position, index in enumerate(box.ap_class_index)
    }
    inference_ms = float(result.speed.get("inference", 0.0))
    return {
        "map50": float(box.map50),
        "map50_95": float(box.map),
        "recall_avg": float(box.mr),
        "fps": 1000.0 / inference_ms if inference_ms else 0.0,
        "params_m": float(params_m),
        "inference_ms": inference_ms,
        "per_class": {code: per_class[code] for code in CLASS_CODES if code in per_class},
    }


def record_run(dsn: str, config: dict, metrics: dict, manifest: dict) -> int:
    """Insert the row; a baseline run clears the flag on every other row first."""
    engine = engine_from_dsn(dsn)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        if config.get("baseline"):
            session.execute(update(TrainExperiment).values(is_baseline=0))
        augment = {
            "augment": config.get("augment", {}),
            "imgsz": config["imgsz"],
            "optimizer": config["optimizer"],
            "config_sha256": manifest["config_sha256"],
            "dataset_sha256": manifest["dataset"].get("sha256"),
            "git_commit": manifest["git_commit"],
        }
        row = TrainExperiment(
            exp_name=config["experiment"],
            dataset_snapshot=manifest["dataset"].get("snapshot", config["snapshot"]),
            split_ratio=config["split_ratio"],
            seed=int(config["seed"]),
            epochs=int(config["epochs"]),
            batch_size=int(config["batch"]),
            lr=float(config["lr0"]),
            augment_json=json.dumps(augment, sort_keys=True),
            map50=metrics["map50"],
            map50_95=metrics["map50_95"],
            recall_avg=metrics["recall_avg"],
            fps=metrics["fps"],
            params_m=metrics["params_m"],
            is_baseline=1 if config.get("baseline") else 0,
            note=config.get("note", config["experiment"]),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return row.exp_id


def evaluate(model_path: Path, config: dict) -> dict:
    """Run the model on the frozen test split once; return the parsed metrics."""
    from ultralytics import YOLO

    model = YOLO(str(model_path))
    result = model.val(
        data=config["data"],
        split="test",
        imgsz=config["imgsz"],
        batch=config["batch"],
        device=config["device"],
        project=config["project"],
        name=f"{config['name']}-test",
        exist_ok=True,
    )
    metrics = parse_metrics(
        result, params_m=sum(p.numel() for p in model.model.parameters()) / 1_000_000
    )
    metrics.update(
        imgsz=config["imgsz"],
        epochs=config["epochs"],
        batch_size=config["batch"],
        seed=config["seed"],
        dataset_ref=config["snapshot"],
        weights=model_path.as_posix(),
    )
    return metrics


def train(config: dict) -> tuple[Path, dict]:
    """Train, then evaluate once on the test split; return the run directory and the metrics."""
    from ultralytics import YOLO

    model = YOLO(config["model"])
    train_args = {key: config[key] for key in TRAIN_KEYS if key in config}
    train_args.update(
        data=config["data"],
        project=config["project"],
        name=config["name"],
        exist_ok=True,
        pretrained=True,
        verbose=True,
    )
    for key, value in config.get("augment", {}).items():
        train_args.setdefault(key, value)
    model.train(**train_args)
    trainer = getattr(model, "trainer", None)
    run_dir = Path(trainer.save_dir) if trainer else Path(config["project"]) / config["name"]
    best = run_dir / "weights" / "best.pt"
    metrics = evaluate(best if best.is_file() else Path(config["model"]), config)
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return run_dir, metrics


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()

    config = read_config(args.config)
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "unknown"
    manifest = run_manifest(
        config, git_commit=commit, env=env_versions(read_torch=not args.dry_run)
    )
    if args.dry_run:
        print(json.dumps(manifest, indent=2))
        return 0

    run_dir, metrics = train(config)
    metrics.update(config_sha256=manifest["config_sha256"], git_commit=manifest["git_commit"])
    (run_dir / "run.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    metrics["exp_id"] = record_run(args.dsn or dsn_from_env(), config, metrics, manifest)
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
