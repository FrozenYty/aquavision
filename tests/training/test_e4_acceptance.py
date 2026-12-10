"""AC-30 against the version that serves: E4's fixed-set mAP clears both thresholds.

`test_a3_acceptance.py` keeps the previous delivery honest; this one pins the version registered
online on 12-10, so the weight the detector actually loads cannot drift below the SRS floor without a
red test. AC-31's per-class recall is reported in `docs/quality/training-report-en.md` and still
misses on chlamys (0.6222) - that miss is recorded, not asserted as a pass.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
CLASSES = {"holothurian", "strongylocentrotus", "chlamys", "asterias"}


def test_the_delivered_version_meets_the_map_thresholds() -> None:
    metrics = json.loads((REPO / "models" / "v8n-E4" / "metrics.json").read_text(encoding="utf-8"))

    assert metrics["map50"] >= 0.75
    assert metrics["map50_95"] >= 0.45
    assert set(metrics["per_class"]) == CLASSES
    for code in CLASSES:
        entry = metrics["per_class"][code]
        assert 0.0 <= entry["precision"] <= 1.0
        assert 0.0 <= entry["recall"] <= 1.0
