"""Line L7: a color ramp has steps with set jobs: background, hover, pressed,
quiet border, border of a control, strong border and focus ring.

Each job needs a step of its own, and the steps go one way. The scan reads
the color ramps in the project's CSS: custom properties with a shared name
and a step number (--gray-1 to --gray-12, --blue-100 to --blue-900), five
steps or more; only hex and rgb() colors are read, so a ramp in hsl() or
oklch() is left out. A step that turns back (lighter after darker, or darker
after lighter) is named. The probe reads the borders on the page in the
order of their jobs: a quiet border (a divider, a card's edge), a control's
border, and the focus ring. Each must stand out more than the one before
it. A hover or pressed step is left to L8.
"""
from __future__ import annotations

import re

from probelib import block_writes, looks, ratio_text
from scanlib import STYLE_FILES, blank_comments, css_rules, house_result, line_of
from uiux_core import FAIL, Finding

LINE = "L7"
HOUSE = house_result(LINE)
FILES = STYLE_FILES
MIN_STEPS = 5
_STEP = re.compile(r"^--([a-z][\w-]*?)-(\d{1,3})$", re.I)
_HEX = re.compile(r"#([0-9a-f]{3}|[0-9a-f]{6})\b", re.I)
_RGB = re.compile(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", re.I)


def _light(value: str) -> float | None:
    """Relative brightness 0 to 1 of a hex or rgb() color; None for anything else."""
    m = _HEX.fullmatch(value.strip())
    if m:
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    else:
        m = _RGB.match(value.strip())
        if not m:
            return None
        rgb = [int(v) for v in m.groups()]

    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2])


def _many_hues(values: list[str], spread: float = 60) -> bool:
    """True when the colored steps' hues lie more than `spread` degrees apart."""
    import colorsys
    hues = []
    for v in values:
        m = _HEX.fullmatch(v.strip())
        if not m:
            continue
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        hue, light, sat = colorsys.rgb_to_hls(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        if sat >= 0.25 and 0.1 < light < 0.9:
            hues.append(hue * 360)
    return any(min(abs(a - b), 360 - abs(a - b)) > spread for a in hues for b in hues)


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for rule in css_rules(path, text):
        if rule.is_at:
            continue
        ramps: dict[str, list[tuple[int, float, str, int]]] = {}
        for prop, value, pos in rule.decls():
            m = _STEP.match(prop)
            light = _light(value) if m else None
            if light is not None:
                ramps.setdefault(m.group(1), []).append((int(m.group(2)), light, value.strip(), pos))
        for name, steps in ramps.items():
            if len(steps) < MIN_STEPS or _many_hues([s[2] for s in steps]):
                continue  # too short, or a set of different colors (a chart's series), not a ramp
            steps.sort()
            way = 1 if steps[-1][1] > steps[0][1] else -1
            for (n0, l0, v0, _), (n1, l1, v1, pos) in zip(steps, steps[1:]):
                if (l1 - l0) * way < 0:
                    turn = "lighter" if l1 > l0 else "darker"
                    yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                                  f"--{name}-{n1} {v1} is {turn} than --{name}-{n0} {v0}",
                                  "a ramp's steps go one way")
                    break


# The strongest border of each job, by its contrast with what is beside it.
JOBS = r"""() => {
  const L = __looks, best = {quiet: null, control: null, ring: null};
  const keep = (job, el, c, around) => {
    const r = L.contrast(L.over(c, around), around);
    if (!best[job] || r > best[job].ratio) best[job] = {name: L.name(el), ratio: r, hex: L.hex(L.over(c, around))};
  };
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 2000) break;
    if (!L.shown(el)) continue;
    const around = L.bg(el, false);
    if (!around) continue;
    const isControl = el.matches('input:not([type=checkbox]):not([type=radio]):not([type=range]), select, textarea');
    let c = L.border(el);
    if (el.tagName === 'HR' && !c) c = L.rgba(getComputedStyle(el).backgroundColor);
    if (!c || c[3] === 0) continue;
    c = [c[0], c[1], c[2], c[3] * L.opacity(el)];  // a faded rule is quieter
    if (isControl) keep('control', el, c, around);
    else if (!el.matches('button, [role=button], a')) keep('quiet', el, c, around);
  }
  for (const el of L.controls().slice(0, 24)) {
    const around = L.bg(el, false);
    if (!around) continue;
    const rest = getComputedStyle(el).boxShadow;
    el.focus({preventScroll: true});
    const drawn = document.activeElement === el ? L.ring(el, rest) : null;
    if (drawn) keep('ring', el, drawn, around);
    el.blur();
  }
  return best;
}"""
ORDER = [("quiet", "quiet border"), ("control", "border of a control"), ("ring", "focus ring")]


def measure(page, run):
    block_writes(page)   # it focuses parts; a focus handler could save
    looks(page)
    best = page.evaluate(JOBS)
    shown = [(label, best[job]) for job, label in ORDER if best[job]]
    for (lo_label, lo), (hi_label, hi) in zip(shown, shown[1:]):
        if hi["ratio"] > lo["ratio"]:
            continue
        yield Finding(LINE, FAIL, {"page": run.label, "element": hi["name"]},
                      f"{hi_label} {ratio_text(hi['ratio'])} ({hi['hex']}), no stronger than the {lo_label} "
                      f"{lo['name']} at {ratio_text(lo['ratio'])}",
                      "quiet border < border of a control < focus ring")
