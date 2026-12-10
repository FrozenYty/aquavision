"""The tank's region of interest, as a normalised polygon (P0/P1).

The camera sees more than the tank: the door and the room beyond it are in frame, and the detector
occasionally finds an urchin in a reflection there. The tank is a fixed shape in the picture, so
the deployment says where it is once - `AV_TANK_ROI="x1,y1 x2,y2 ..."`, normalised like a stored
box - and every path that produces boxes drops the ones outside it.

**A box is kept when its centre is inside the polygon, not when it is wholly inside.** A urchin at
the tank wall has part of its box outside the polygon; requiring containment would delete exactly
the near-wall animals the count is for.

An empty value is the full frame, so existing installations see no change. Boxes arrive normalised,
so the same polygon filters a live frame, a queued batch job and a rig capture.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

Point = tuple[float, float]

#: Three collinear points are a line; a filter that drops every box is worse than a start-up error.
MIN_AREA = 1e-6


@dataclass(frozen=True)
class Roi:
    """A polygon in the image's own 0-1 coordinates; no points means the whole frame."""

    points: tuple[Point, ...] = ()

    @classmethod
    def parse(cls, text: str) -> Roi:
        """Read `AV_TANK_ROI` - points `x,y`, separated by whitespace or semicolons - or refuse it.

        Both separators are accepted: a value typed by hand tends to grow semicolons.
        """
        raw = text.strip()
        if not raw:
            return cls()
        points: list[Point] = []
        for token in raw.replace(";", " ").split():
            parts = token.split(",")
            if len(parts) != 2:
                raise ValueError(f"AV_TANK_ROI 的每个点应写成 x,y，收到 {token!r}")
            try:
                x, y = float(parts[0]), float(parts[1])
            except ValueError:
                raise ValueError(f"AV_TANK_ROI 的坐标不是数字：{token!r}") from None
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise ValueError(f"AV_TANK_ROI 的坐标应在 0-1 之间：{token!r}")
            points.append((x, y))
        if len(points) < 3:
            raise ValueError("AV_TANK_ROI 至少需要 3 个点")
        if abs(_area(points)) < MIN_AREA:
            raise ValueError("AV_TANK_ROI 的多边形面积为 0，请检查点的顺序")
        return cls(tuple(points))

    @property
    def full_frame(self) -> bool:
        """True when nothing is configured: every box is kept."""
        return not self.points

    def keeps(self, box: dict[str, Any]) -> bool:
        """Whether one normalised box (`x`, `y`, `w`, `h`) belongs to the tank."""
        if not self.points:
            return True
        try:
            centre_x = float(box["x"]) + float(box["w"]) / 2
            centre_y = float(box["y"]) + float(box["h"]) / 2
        except (KeyError, TypeError, ValueError):
            # A box without the four normalised fields is not one this filter can judge; keeping it
            # is the honest answer - the filter exists to drop boxes it can place, not to hide a
            # malformed one.
            return True
        return _inside(self.points, centre_x, centre_y)

    def filter(self, boxes: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        """The boxes whose centre is in the polygon, in their original order."""
        if not self.points:
            return list(boxes)
        return [box for box in boxes if self.keeps(box)]


#: The default: no polygon, every box kept. One shared instance so callers compare nothing.
FULL_FRAME = Roi()


def _area(points: Sequence[Point]) -> float:
    """The signed shoelace area; only its magnitude is used."""
    total = 0.0
    count = len(points)
    for index in range(count):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % count]
        total += x1 * y2 - x2 * y1
    return total / 2


def _inside(points: Sequence[Point], x: float, y: float) -> bool:
    """Even-odd ray casting: count the edges a ray to the right of the point crosses."""
    inside = False
    previous = len(points) - 1
    for current in range(len(points)):
        x1, y1 = points[current]
        x2, y2 = points[previous]
        if (y1 > y) != (y2 > y):
            crossing = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < crossing:
                inside = not inside
        previous = current
    return inside
