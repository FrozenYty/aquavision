#!/usr/bin/env python3
"""Count detections on a negatives set: every box is a false positive (P0/P1).

The door-visible tank negatives are all background - no target animals - so a detector's output on
them is its false-positive rate, not a score. This prints, at a stated confidence threshold, the
number of frames with at least one box, the boxes per class, and the worst frame; the threshold is
an argument, printed in the output and never tuned here.

Usage:
    python scripts/training/evaluate_negatives.py --weights models/v8n-A3/best.pt \\
        --images data/tank-door-negatives/negatives/usb-tank-door/val
    python scripts/training/evaluate_negatives.py --weights ... --images ... --compare <baseline.json>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def summarise(per_image: dict[str, dict[str, int]], threshold: float, weights: str) -> dict:
    """The counts alone, so the aggregation can be tested without a model."""
    frames = len(per_image)
    with_boxes = sum(1 for counts in per_image.values() if sum(counts.values()) > 0)
    by_class: dict[str, int] = {}
    for counts in per_image.values():
        for code, number in counts.items():
            by_class[code] = by_class.get(code, 0) + number
    total = sum(by_class.values())
    worst = max(per_image.items(), key=lambda item: sum(item[1].values()), default=("", {}))
    return {
        "weights": weights,
        "confidence": threshold,
        "frames": frames,
        "frames_with_boxes": with_boxes,
        "boxes": total,
        "by_class": dict(sorted(by_class.items())),
        "worst_frame": {"name": worst[0], "boxes": sum(worst[1].values())},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--images", type=Path, required=True, help="a directory of images")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--device", default="0")
    parser.add_argument("--json", dest="json_path", type=Path, default=None)
    parser.add_argument(
        "--compare", type=Path, default=None, help="a previous output to print differences against"
    )
    args = parser.parse_args()

    images = sorted(
        path for path in args.images.iterdir() if path.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )
    if not images:
        raise SystemExit(f"refused: {args.images} holds no images")

    from ultralytics import YOLO

    model = YOLO(str(args.weights))
    per_image: dict[str, dict[str, int]] = {}
    for image in images:
        result = model.predict(
            str(image), imgsz=args.imgsz, conf=args.conf, device=args.device, verbose=False
        )[0]
        counts: dict[str, int] = {}
        names = result.names
        if result.boxes is not None:
            for class_index in result.boxes.cls.tolist():
                code = names[int(class_index)]
                counts[code] = counts.get(code, 0) + 1
        per_image[image.name] = counts

    summary = summarise(per_image, args.conf, str(args.weights))
    if args.compare is not None:
        previous = json.loads(args.compare.read_text(encoding="utf-8"))
        summary["compare"] = {
            "frames_with_boxes": summary["frames_with_boxes"]
            - int(previous.get("frames_with_boxes", 0)),
            "boxes": summary["boxes"] - int(previous.get("boxes", 0)),
        }
    print(json.dumps(summary, indent=2))
    if args.json_path is not None:
        args.json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
