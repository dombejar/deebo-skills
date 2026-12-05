"""Line F12: a search waits a short time after the last key. One example: 300 ms.

The scan reads scripts and the scripts in pages. A key handler (an input, keyup
or keydown listener, React's onChange or onInput, Vue's @input) that belongs to
a search (search, query, filter, find or lookup is named nearby) and sends a
request (fetch, axios, XHR, a jQuery call, a route change) must wait for the
last key: a debounce, a throttle or a timer. A handler that names another
function is read through to that function. With no wait, the search is named;
a wait under 100 ms is named with its time.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, SCRIPTS, blank_comments, line_of
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "F12"
HOUSE = house_result(LINE)
FILES = SCRIPTS + MARKUP_FILES
LIMIT = "a wait after the last key, such as 300 ms"
SHORTEST_MS = 100
REACH = 700      # how far a handler's body is read
BEFORE = 300     # how far back a search's name is looked for

HANDLER = re.compile(
    r"""addEventListener\(\s*['"](?:input|keyup|keydown)['"]\s*,\s*(?P<a>[A-Za-z_$][\w$.]*)?"""
    r"""|\bon(?:Input|Change|KeyUp|KeyDown|ChangeText)\s*=\s*\{\s*(?P<b>[A-Za-z_$][\w$.]*)?"""
    r"""|(?:@|v-on:)(?:input|keyup|keydown|update:modelValue)\s*=\s*["']\s*(?P<c>[A-Za-z_$][\w$.]*)?"""
    r"""|\bon(?:input|keyup|keydown)\s*=\s*["']\s*(?P<d>[A-Za-z_$][\w$]*)?"""
    r"""|\.on(?:input|keyup|keydown)\s*=\s*(?P<e>[A-Za-z_$][\w$.]*)?""")
SEARCH = re.compile(r"search|query|filter|lookup|typeahead|autocomplete|\bfind", re.I)
SENDS = re.compile(r"\bfetch\s*\(|\baxios\b|XMLHttpRequest|\$\.(?:ajax|get|getJSON|post)\s*\(|\bhttp\.get\s*\("
                   r"|\buseSWR\b|router\.(?:push|replace)\s*\(|\bnavigate\s*\(|location\.search\s*=")
WAITS = re.compile(r"debounce|throttle|setTimeout|debounceTime|auditTime", re.I)
DELAY = re.compile(r"(?:debounce\w*|throttle\w*|setTimeout)\s*\((?:[^()]|\([^()]*\)|\((?:[^()]|\([^()]*\))*\))*?,\s*(\d+)\s*\)"
                   r"|(?:debounceTime|auditTime)\(\s*(\d+)\s*\)", re.S)
KEYWORDS = {"function", "async", "e", "event", "evt", "ev"}
CALLS_SKIPPED = {"addEventListener", "debounce", "throttle", "setTimeout", "useMemo", "useCallback", "function", "if", "for", "while", "fetch", "encodeURIComponent", "then", "String"}


def _body(text: str, name: str) -> str:
    """The text a named function holds, read from where it is made, or ""."""
    short = re.escape(name.split(".")[-1])
    m = re.search(r"(?:function\s+%s\s*\(|(?:const|let|var)\s+%s\s*=|\b%s\s*\([^()]*\)\s*\{|\b%s\s*:\s*(?:async\s*)?(?:function|\())"
                  % (short, short, short, short), text)
    return text[m.start():m.start() + REACH] if m else ""


def _delays(text: str) -> list[int]:
    return [int(a or b) for a, b in DELAY.findall(text)]


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for m in HANDLER.finditer(text):
        name = next((g for g in m.groups() if g), None)
        here = text[m.start():m.start() + REACH]
        body = here
        if name and name.split(".")[0] not in KEYWORDS and not WAITS.fullmatch(name):
            body = here[:200] + "\n" + _body(text, name)
        else:  # an inline handler: read through the functions it calls in its first words
            for called in dict.fromkeys(re.findall(r"([A-Za-z_$][\w$]*)\s*\(", here[:200])):
                if called not in CALLS_SKIPPED:
                    body += "\n" + _body(text, called)
        around = text[max(0, m.start() - BEFORE):m.start()] + here[:200] + body
        if not (SEARCH.search(around) and SENDS.search(body)):
            continue
        part = {"file": path, "line": line_of(text, m.start())}
        reach = body   # the handler and what it calls: a timer elsewhere on the page is not this search's wait
        if not WAITS.search(reach):
            yield Finding(LINE, FAIL, part, "a search that sends on each key, with no wait", LIMIT)
            continue
        short = [d for d in _delays(reach) if d < SHORTEST_MS]
        if short:
            yield Finding(LINE, FAIL, part, f"a search that waits only {short[0]} ms", LIMIT)
