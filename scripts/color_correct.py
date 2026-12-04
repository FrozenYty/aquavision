"""Underwater colour correction (P4-02 E1, SRS AR-01).

Three deterministic operators, applied in this order: grey-world white balance, red-channel
compensation, and CLAHE on the LAB lightness channel. The same function runs on training images and
at evaluation time, so the experiment isolates the operator rather than a preprocessing accident.

Usage:
    python scripts/color_correct.py <input-dir> <output-dir>   # one directory of JPEGs
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

CLIP_LIMIT = 2.0
TILE_GRID = 8
RED_STRENGTH = 0.2
GREY_STRENGTH = 0.5


def grey_world(image: np.ndarray, strength: float = GREY_STRENGTH) -> np.ndarray:
    """Scale each BGR channel towards its mean, blended with the original to limit the cast.

    Full grey-world turns algae-covered rock magenta on this footage; blending keeps the correction
    visible without inventing colours the scene does not have.
    """
    values = image.astype(np.float32)
    means = values.reshape(-1, 3).mean(axis=0) + 1e-6
    scale = float(means.mean()) / means
    corrected = np.clip(values * scale, 0, 255)
    return (values * (1.0 - strength) + corrected * strength).astype(np.uint8)


def red_compensation(image: np.ndarray, strength: float = RED_STRENGTH) -> np.ndarray:
    """Add part of the green-red deficit back to red, where green exceeds red (water absorbs red)."""
    blue, green, red = cv2.split(image.astype(np.float32))
    red = red + strength * np.maximum(green - red, 0.0)
    return cv2.merge([blue, green, np.clip(red, 0, 255)]).astype(np.uint8)


def clahe(image: np.ndarray, clip: float = CLIP_LIMIT, grid: int = TILE_GRID) -> np.ndarray:
    """Contrast-limited adaptive histogram equalisation on the LAB lightness channel."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    lightness, a, b = cv2.split(lab)
    equalised = cv2.createCLAHE(clipLimit=clip, tileGridSize=(grid, grid)).apply(lightness)
    return cv2.cvtColor(cv2.merge([equalised, a, b]), cv2.COLOR_LAB2BGR)


def correct(image: np.ndarray) -> np.ndarray:
    """The full AR-01 operator; deterministic and shape-preserving."""
    return clahe(red_compensation(grey_world(image)))


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    target.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in sorted(source.glob("*.jpg")):
        image = cv2.imread(str(path))
        if image is None:
            raise SystemExit(f"cannot read {path}")
        cv2.imwrite(str(target / path.name), correct(image))
        count += 1
    print(f"corrected {count} images into {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
