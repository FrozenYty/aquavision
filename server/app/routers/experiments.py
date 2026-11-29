"""Training experiments and the baseline comparison (FR-M6-03, AC-25).

The list is real: `train_experiment` records what was run, with which snapshot and which metrics, and
the comparison table is a projection of those rows. The per-frame comparison runs the process's online
baseline and one registered improved version on the same stored frame and returns both box sets; a
version that cannot run is refused, never replaced by the other one.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import serializers
from app.deps import SessionDep, SettingsDep, get_current_user
from app.detector import CONF_THRESHOLD, job_thresholds, keep_above_class_floors, load_version
from app.envelope import BAD_PARAM, INTERNAL, NOT_FOUND, NOT_IMPLEMENTED, ApiError, ok
from app.models import MediaAsset, ModelVersion, TrainExperiment

router = APIRouter(prefix="/api", tags=["models"], dependencies=[Depends(get_current_user)])


@router.get("/experiments")
def list_experiments(db: SessionDep) -> dict[str, object]:
    rows = db.scalars(select(TrainExperiment).order_by(TrainExperiment.exp_id)).all()
    baseline = next((row for row in rows if row.is_baseline), None)
    base_map = float(baseline.map50) if baseline and baseline.map50 is not None else None

    items = []
    for row in rows:
        map50 = float(row.map50) if row.map50 is not None else None
        items.append(
            {
                "exp_id": row.exp_id,
                "exp_name": row.exp_name,
                "dataset_snapshot": row.dataset_snapshot,
                "split_ratio": row.split_ratio,
                "seed": row.seed,
                "epochs": row.epochs,
                "map50": map50,
                "map50_95": float(row.map50_95) if row.map50_95 is not None else None,
                "recall_avg": float(row.recall_avg) if row.recall_avg is not None else None,
                "fps": float(row.fps) if row.fps is not None else None,
                "is_baseline": bool(row.is_baseline),
                # The delta against the baseline is what the comparison table is for; computed here
                # so the frontend never has to guess which row is the reference.
                "delta_map50": round(map50 - base_map, 4)
                if map50 is not None and base_map
                else None,
                "created_at": serializers.iso(row.created_at),
            }
        )
    return ok(
        {"items": items, "baseline": baseline.exp_name if baseline else None, "total": len(items)}
    )


class CompareBody(BaseModel):
    """The improved version to compare against the online baseline.

    Omitted only while exactly one non-baseline version is registered: with none the route answers
    `50100`, and with several `40002` naming this field. Guessing which improved model to compare
    would report a comparison nobody asked for.
    """

    improved_model_id: int | None = Field(default=None, ge=1)


def _counts(boxes: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for box in boxes:
        code = str(box["class_code"])
        counts[code] = counts.get(code, 0) + 1
    return counts


def _improved_version(db, baseline_id: int, requested: int | None) -> ModelVersion:
    """The version the caller named, or the only other one registered."""
    if requested is not None:
        row = db.get(ModelVersion, requested)
        if row is None:
            raise ApiError(NOT_FOUND, f"模型版本 {requested} 不存在，请先注册改进模型")
        return row
    candidates = list(
        db.scalars(
            select(ModelVersion)
            .where(ModelVersion.model_id != baseline_id)
            .order_by(ModelVersion.model_id)
        )
    )
    if not candidates:
        raise ApiError(
            NOT_IMPLEMENTED,
            "同帧对比不可用：没有已注册的改进模型版本，请先注册一个非基线版本",
        )
    if len(candidates) > 1:
        names = ", ".join(row.version_name for row in candidates)
        raise ApiError(
            BAD_PARAM,
            f"共有 {len(candidates)} 个非基线模型版本（{names}），请指定 improved_model_id",
        )
    return candidates[0]


@router.post("/compare/frames/{frame_id}")
def compare_frame(
    frame_id: str,
    request: Request,
    db: SessionDep,
    settings: SettingsDep,
    body: CompareBody | None = None,
) -> dict[str, object]:
    """Run the online baseline and one improved version on the same frame (FR-M6-03, P4-10).

    Nothing is written: a comparison is an observation, not a result set. Every failure is an error
    code, never a comparison that ran one model and called it two.
    """
    asset = db.scalar(select(MediaAsset).where(MediaAsset.frame_id == frame_id))
    if asset is None:
        raise ApiError(NOT_FOUND, f"帧 {frame_id} 不存在或未经采集入库")

    baseline = getattr(request.app.state, "detector", None)
    if baseline is None:
        reason = getattr(request.app.state, "detector_error", None) or "在线模型权重未注册"
        raise ApiError(NOT_IMPLEMENTED, f"同帧对比不可用：基线模型无法加载：{reason}")
    baseline_row = db.get(ModelVersion, baseline.model_version_id)
    if baseline_row is None:
        raise ApiError(
            NOT_IMPLEMENTED,
            f"同帧对比不可用：基线模型 {baseline.version_name} 没有登记的 model_version 行",
        )

    requested = body.improved_model_id if body is not None else None
    improved_row = _improved_version(db, baseline.model_version_id, requested)
    if improved_row.model_id == baseline.model_version_id:
        raise ApiError(
            BAD_PARAM,
            f"改进模型必须与基线不同：improved_model_id={improved_row.model_id} 正是在线基线 "
            f"{baseline.version_name}",
        )
    loader = getattr(request.app.state, "model_loader", load_version)
    improved, reason = loader(request.app.state.session_factory, settings, improved_row.model_id)
    if improved is None:
        raise ApiError(
            NOT_IMPLEMENTED,
            f"同帧对比不可用：改进模型 {improved_row.version_name} 无法加载：{reason}",
        )

    # The same floors the single-frame route uses (AC-26): both models are asked for the lowest class
    # floor, and each box is then held to its own class's value.
    floor, floors = job_thresholds(request.app.state.session_factory, CONF_THRESHOLD)

    sides: dict[str, dict[str, object]] = {}
    runs = (
        ("baseline", "基线", baseline, baseline_row),
        ("improved", "改进", improved, improved_row),
    )
    for key, label, detector, row in runs:
        started = time.perf_counter()
        try:
            boxes = keep_above_class_floors(detector.predict(asset, floor), floors, floor)
        except Exception as exc:  # noqa: BLE001 - the reason goes into the response
            raise ApiError(
                INTERNAL, f"同帧对比失败：{label}模型 {detector.version_name} 识别出错：{exc}"
            ) from exc
        sides[key] = {
            "model_version_id": row.model_id,
            "version_name": detector.version_name,
            "map50": float(row.map50) if row.map50 is not None else None,
            "fps": float(row.fps) if row.fps is not None else None,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "boxes": boxes,
            "counts": _counts(boxes),
        }

    return ok(
        {
            "frame_id": frame_id,
            "conf_threshold": floor,
            "baseline": sides["baseline"],
            "improved": sides["improved"],
        }
    )
