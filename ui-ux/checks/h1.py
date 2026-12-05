"""Line H1: a hit area is 44 on a phone and 24 on a desktop tool.

Measures the smaller side of each thing a person can tap or click.
"""
from __future__ import annotations

from uiux_core import NOT_MEASURED, PASS, Finding, judge, number

LINE = "H1"
LIMITS = {"phone": 44, "desk": 24}
# Up to this many px short of the limit is near, not a fail (rounding, borders).
NEAR = 2

# Returns each visible tappable thing with its size. A link inside running
# text is left out (WCAG's inline exception); so is a visually hidden one
# (1 px or less, or moved off the page). A checkbox or radio counts the
# label that holds it.
MEASURE = r"""() => {
  const q = 'a[href], button, input:not([type=hidden]), select, textarea, summary, '
    + '[role=button], [role=link], [role=checkbox], [role=radio], [role=switch], '
    + '[role=tab], [role=menuitem], [onclick], [tabindex]:not([tabindex="-1"])';
  const out = [];
  for (const el of document.querySelectorAll(q)) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    let w = 0, h = 0;
    for (const box of [el, ...(el.labels || [])]) {
      const r = box.getBoundingClientRect();
      w = Math.max(w, r.width); h = Math.max(h, r.height);
    }
    if (w <= 1 || h <= 1) continue;
    const r0 = el.getBoundingClientRect();
    if (r0.right <= 0 || r0.bottom <= 0) continue;  // moved off the page, as a skip link
    const parent = el.parentElement;
    if (cs.display === 'inline' && parent &&
        (parent.innerText || '').trim().length > (el.innerText || '').trim().length) continue;
    let name = el.tagName.toLowerCase();
    if (el.id) name += '#' + el.id;
    else if (el.classList.length) name += '.' + [...el.classList].slice(0, 2).join('.');
    const text = (el.getAttribute('aria-label') || el.innerText || el.value || '')
      .trim().replace(/\s+/g, ' ').slice(0, 30);
    out.push({element: name, text, size: Math.min(w, h)});
  }
  return out;
}"""


def measure(page, run):
    limit = LIMITS.get(run.app)
    if limit is None:
        yield Finding(LINE, NOT_MEASURED, {"page": run.label},
                      note=f"no hit-area limit for app kind {run.app!r} (phone 44, desk 24)")
        return
    for item in page.evaluate(MEASURE):
        result = judge(item["size"], limit, NEAR)
        if result == PASS:
            continue
        element = item["element"] + (f' "{item["text"]}"' if item["text"] else "")
        yield Finding(LINE, result, {"page": run.label, "element": element},
                      f"{number(item['size'])} px", f"{limit} px")
