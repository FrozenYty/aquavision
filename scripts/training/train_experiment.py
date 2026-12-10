"""Train, evaluate and record one experiment from a YAML configuration (P4-01b).

One config, one run, one row: the config is hashed into the run manifest with the frozen snapshot's
digest, the commit and the environment; the test split is evaluated once. `--dry-run` prints the
manifest without torch.

Usage:
    python scripts/training/train_experiment.py --config configs/experiments/E0.yaml [--dry-run]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent.parent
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
        "attention": config.get("attention", "none"),
        "loss": config.get("loss", "ciou"),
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


def render_report(metrics: dict) -> str:
    """The evaluation report: totals, then one row per class from the same evaluation."""
    lines = [
        "# Evaluation report",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| mAP@0.5 | {metrics['map50']:.4f} |",
        f"| mAP@0.5:0.95 | {metrics['map50_95']:.4f} |",
        f"| Recall (average) | {metrics['recall_avg']:.4f} |",
        f"| FPS | {metrics['fps']:.2f} |",
        f"| Parameters (M) | {metrics['params_m']:.3f} |",
        "",
        "| Class | Precision | Recall | mAP@0.5 | mAP@0.5:0.95 |",
        "|---|---|---|---|---|",
    ]
    for code, row in metrics.get("per_class", {}).items():
        lines.append(
            f"| {code} | {row['precision']:.4f} | {row['recall']:.4f} | "
            f"{row['map50']:.4f} | {row['map50_95']:.4f} |"
        )
    return "\n".join(lines) + "\n"


def portable_path(path: Path) -> str:
    """A file inside the repository is stored relative to its root; anything else as it was given."""
    try:
        return path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return str(path)


def deliver(run_dir: Path, version_dir: Path, labels: Path, metrics: dict, *, export: bool) -> list:
    """Copy the delivered set into `models/<version>/`; three files are tracked, the rest are local.

    The delivered `metrics.json` names the delivered weight (and the ONNX export) rather than the
    run directory it came from, so a reader of `models/<version>/` is not sent back into `runs/`.
    """
    best = run_dir / "weights" / "best.pt"
    if not best.is_file():
        raise SystemExit(f"{run_dir}: best.pt is missing, so there is nothing to deliver")
    version_dir.mkdir(parents=True, exist_ok=True)
    metrics = dict(metrics)
    metrics["weights"] = portable_path(version_dir / "best.pt")
    written = [version_dir / "best.pt", version_dir / "labels.txt"]
    shutil.copy2(best, written[0])
    shutil.copy2(labels, written[1])
    if (log := run_dir / "results.csv").is_file():
        shutil.copy2(log, version_dir / "results.csv")
        written.append(version_dir / "results.csv")
    if export:
        import tempfile

        from ultralytics import YOLO

        # Export from a temporary copy: ultralytics writes the .onnx beside the weights it is
        # given, and the run directory must stay exactly as the run left it.
        with tempfile.TemporaryDirectory() as workspace:
            source = Path(workspace) / "best.pt"
            shutil.copy2(best, source)
            onnx = Path(YOLO(str(source)).export(format="onnx", imgsz=metrics.get("imgsz", 640)))
            shutil.copy2(onnx, version_dir / onnx.name)
        metrics["onnx"] = portable_path(version_dir / onnx.name)
        written.append(version_dir / onnx.name)
    (version_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    written.append(version_dir / "metrics.json")
    (version_dir / "report.md").write_text(render_report(metrics), encoding="utf-8")
    written.append(version_dir / "report.md")
    return written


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
    trainer = None
    if config.get("attention") == "ema":
        from ema import trainer_class

        trainer = trainer_class()
    if config.get("loss") == "wiou":
        from wiou import call_count
        from wiou import patch as patch_loss

        patch_loss()

        def check_loss(run) -> None:
            if call_count() == 0:
                raise RuntimeError("wiou: the patched box loss never ran")

        model.add_callback("on_train_epoch_end", check_loss)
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
    model.train(trainer=trainer, **train_args)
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
    parser.add_argument("--evaluate-only", action="store_true")
    parser.add_argument("--weights", type=Path, default=None)
    parser.add_argument("--deliver", action="store_true")
    parser.add_argument("--deliver-only", action="store_true")
    parser.add_argument("--run", type=Path, default=None)
    parser.add_argument("--version-dir", type=Path, default=None)
    parser.add_argument("--no-export", action="store_true")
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

    if args.deliver_only:
        if args.run is None:
            parser.error("--deliver-only needs --run <run directory>")
        run_dir = args.run
        metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
        version_dir = args.version_dir or REPO / "models" / config["version"]
        labels = REPO / config.get("labels", "models/v8n-E0-exploratory/labels.txt")
        for path in deliver(run_dir, version_dir, labels, metrics, export=not args.no_export):
            print(f"delivered: {portable_path(path)}")
        return 0

    if args.evaluate_only:
        weights = args.weights or (REPO / "models" / config["version"] / "best.pt")
        metrics = evaluate(weights, config)
        metrics.update(config_sha256=manifest["config_sha256"], git_commit=manifest["git_commit"])
        (weights.parent / "metrics.json").write_text(
            json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
        )
        (weights.parent / "report.md").write_text(render_report(metrics), encoding="utf-8")
        print(json.dumps(metrics, indent=2))
        return 0

    run_dir, metrics = train(config)
    metrics.update(config_sha256=manifest["config_sha256"], git_commit=manifest["git_commit"])
    (run_dir / "run.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    metrics["exp_id"] = record_run(args.dsn or dsn_from_env(), config, metrics, manifest)
    print(json.dumps(metrics, indent=2))
    if args.deliver:
        labels = REPO / config.get("labels", "models/v8n-E0-exploratory/labels.txt")
        written = deliver(
            run_dir, REPO / "models" / config["version"], labels, metrics, export=True
        )
        for path in written:
            print(f"delivered: {path.relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
