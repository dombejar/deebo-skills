"""Line H7: Double tap does not zoom. Controls do not select as text. The tap flash is set on purpose.

Runs only when the project has controls: a <button> tag, a role="button" tag,
or a CSS selector naming button, .btn, .button or [role=button]. Then asks for
touch-action: manipulation (or Tailwind touch-manipulation), user-select: none
on the controls (or Tailwind select-none on a control tag), and a
-webkit-tap-highlight-color. Each missing piece is one finding, at the first
control. An inline style or JSX style object that sets one of them also counts.
Leaves out: inputs as controls, and whether the rule really reaches every control.
"""
from __future__ import annotations

import re

from scanlib import (ALL_FILES, MARKUP_FILES, STYLE_FILES, blank_comments, css_rules,
                     house_result, line_of, split_list, tags)
from uiux_core import FAIL, Finding

LINE = "H7"
HOUSE = house_result(LINE)
LIMIT = "touch-action manipulation, user-select none on controls, tap flash set"
FILES = ALL_FILES

CONTROL_SEL = re.compile(r"(?<![\w.#=\-\"'])button(?![\w-])|\.btn(?![\w-])|\.button(?![\w-])"
                         r"|\[role=[\"']?button[\"']?\]", re.I)
INPUT_SEL = re.compile(r"input\[type=[\"']?(?:button|submit)[\"']?\]", re.I)
TOUCH = re.compile(r"touch-action\s*:\s*manipulation|touchAction\s*:\s*['\"]manipulation|"
                   r"(?<![\w-])touch-manipulation(?![\w-])", re.I)
TAP = re.compile(r"-webkit-tap-highlight-color|WebkitTapHighlightColor", re.I)


def scan_project(files):
    files = [(p, blank_comments(p, t)) for p, t in sorted(files) if p.lower().endswith(ALL_FILES)]
    first_button = first_role = first_rule = None
    control_tags = []   # (path, tag)
    rules = []          # (path, text, rule)
    for path, text in files:
        low = path.lower()
        if low.endswith(MARKUP_FILES):
            for tag in tags(text, sorted(set(re.findall(r"<([A-Za-z][\w-]*)", text)))):
                is_button = tag.name.lower() == "button"
                is_role = (tag.attr("role") or "").strip("'\" ").lower() == "button"
                if is_button or is_role:
                    control_tags.append((path, tag))
                    where = {"file": path, "line": line_of(text, tag.start)}
                    if is_button and first_button is None:
                        first_button = where
                    if is_role and first_role is None:
                        first_role = where
        if low.endswith(STYLE_FILES):
            for r in css_rules(path, text):
                rules.append((path, text, r))
                if not r.is_at and first_rule is None and CONTROL_SEL.search(r.selector):
                    first_rule = {"file": path, "line": line_of(text, r.start)}
    part = first_button or first_role or first_rule
    if part is None:
        return

    def any_text(rx):
        return any(rx.search(t) for _, t in files)

    def any_decl(prop):
        return any(not r.is_at and r.get(prop) is not None for _, _, r in rules)

    if not (any_text(TOUCH) or any((r.get("touch-action") or "").strip().lower() == "manipulation"
                                   for _, _, r in rules if not r.is_at)):
        yield Finding(LINE, FAIL, part, "no touch-action: manipulation", LIMIT)

    select_rule = False
    for _, _, r in rules:
        if r.is_at or not (CONTROL_SEL.search(r.selector) or INPUT_SEL.search(r.selector)):
            continue
        for prop in ("user-select", "-webkit-user-select"):
            if (r.get(prop) or "").strip().lower() == "none":
                select_rule = True
    select_class = any("select-none" in tag.classes() or
                       any(c.endswith(":select-none") for c in tag.classes())
                       for _, tag in control_tags)
    if not (select_rule or select_class):
        yield Finding(LINE, FAIL, part, "no user-select: none on controls", LIMIT)

    if not (any_text(TAP) or any_decl("-webkit-tap-highlight-color")):
        yield Finding(LINE, FAIL, part, "no -webkit-tap-highlight-color", LIMIT)
