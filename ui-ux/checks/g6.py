"""Line G6, the probe half: each web font says how it loads.

Reads every font the page declares (document.fonts, which holds the
@font-face rules of every style sheet, other sites' too). A font whose
font-display is left at auto says nothing: it fails. Loading early and the
matched fallback are the scan half's.
"""
from __future__ import annotations

from uiux_core import FAIL, Finding

LINE = "G6"

FONTS = r"""() => {
  const out = new Map();
  for (const f of document.fonts) {
    const family = f.family.replace(/^["']|["']$/g, '');
    if (!out.has(family) || f.display === 'auto') out.set(family, f.display);
  }
  return [...out.entries()];
}"""


def measure(page, run):
    for family, display in page.evaluate(FONTS):
        if display == "auto":
            yield Finding(LINE, FAIL, {"page": run.label, "element": family},
                          "font-display auto", "font-display set")
