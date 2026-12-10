"""AC-30's evidence: the delivered E0 meets the overall-accuracy targets (P4-01).

The claim is about a delivered artefact, not about code, so the test reads the version's
`metrics.json` and holds it to the SRS thresholds on the frozen test set. If the file is edited or
the baseline is replaced by a weaker one, AC-30 fails here instead of living only in a report.
"""

from __future__ import annotations

import json
from pathlib import Path

METRICS = Path(__file__).resolve().parent.parent.parent / "models" / "v8n-E0" / "metrics.json"


def test_the_delivered_baseline_meets_the_overall_accuracy_targets() -> None:
    metrics = json.loads(METRICS.read_text(encoding="utf-8"))
    assert metrics["map50"] >= 0.75, f"AL-01: mAP@0.5 {metrics['map50']:.4f} < 0.75"
    assert metrics["map50_95"] >= 0.45, f"AL-02: mAP@0.5:0.95 {metrics['map50_95']:.4f} < 0.45"
    assert metrics["dataset_ref"] == "DUO-85:15-frozen"
    assert metrics["epochs"] == 100 and metrics["seed"] == 42
    assert set(metrics["per_class"]) == {
        "holothurian",
        "strongylocentrotus",
        "chlamys",
        "asterias",
    }
