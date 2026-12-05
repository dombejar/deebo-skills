"""Line M3: all shadows fall the same way.

The scan reads each box-shadow a project types in CSS, each variable read
through, layer by layer. The first layer that drops sets the way: down or
up, and left or right when it moves sideways. A later layer that falls up
when the first falls down (or down when it falls up), or to the other side,
is named. A layer with no sideways move agrees with any side. Left out: an
inset layer, a layer with no drop (a glow or a ring) and a layer with no
blur (a hard line, such as a border drawn with a shadow).
"""
from __future__ import annotations

from scanlib import house_result, typed_shadows
from uiux_core import FAIL, Finding

LINE = "M3"
HOUSE = house_result(LINE)
MOST = 12


def way(x: float, y: float) -> str:
    return ("down" if y > 0 else "up") + ("-right" if x > 0 else "-left" if x < 0 else "")


def scan_project(files):
    first = None   # (y sign, x sign, way, where)
    found, seen = 0, set()
    for site, layers in typed_shadows(files):
        if (site.path, site.line) in seen:
            continue
        for layer in layers:
            if layer.inset or not layer.y or not layer.blur:
                continue
            ys, xs = (layer.y > 0) - (layer.y < 0), (layer.x > 0) - (layer.x < 0)
            if first is None:
                first = (ys, xs, way(layer.x, layer.y), f"{site.path}:{site.line}")
                continue
            if ys == first[0] and (not xs or not first[1] or xs == first[1]):
                if xs and not first[1]:
                    first = (first[0], xs, way(layer.x, layer.y), first[3])
                continue
            seen.add((site.path, site.line))
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": site.path, "line": site.line},
                          f"falls {way(layer.x, layer.y)}, while the shadow at {first[3]} falls {first[2]}",
                          "all shadows fall the same way")
            break
