"""Line F12: a search waits a short time after the last key. One example: 300 ms.

The scan reads scripts and the scripts in pages. A key handler (an input, keyup
or keydown listener, React's onChange or onInput, Vue's @input) that belongs to
a search (search, query, filter, find or lookup is named nearby) and sends a
request (fetch, axios, XHR, a jQuery call, a route change) must wait for the
last key: a debounce, a throttle or a timer. A handler that names another
function is read through to that function; an inline one is read to its own
end. A handler on a select, a checkbox or a radio runs on a pick, not a key,
and is left out. With no wait, the search is named;
a wait under 100 ms is named with its time.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, SCRIPTS, blank_comments, line_of, matching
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
    if not m:
        return ""
    line_end = text.find("\n", m.end())
    line_end = len(text) if line_end < 0 else line_end
    brace = text.find("{", m.end(), line_end)   # a body opened on the same line
    if brace >= 0:
        end = matching(text, brace) + 1   # the function's own body, not the code after it
    else:
        end = line_end   # an arrow written on one line
    return text[m.start():min(end, m.start() + REACH)]


def _inline(text: str, m) -> str:
    """An inline handler's own text: to the bracket or quote that closes it, at most REACH long."""
    start = m.end()
    opener = text.rfind("(", m.start(), m.end()) if text[m.start():m.end()].startswith("addEventListener") else -1
    if opener < 0:
        opener = max(text.rfind("{", m.start(), m.end()), -1)
    if opener >= 0:
        end = matching(text, opener)
    else:   # a Vue or HTML attribute: to its closing quote
        quote = text.rfind('"', m.start(), m.end()), text.rfind("'", m.start(), m.end())
        q = max(quote)
        end = text.find(text[q], q + 1) if q >= 0 else start + REACH
        end = start + REACH if end < 0 else end
    return text[start:min(end, start + REACH)]


def _not_keys(text: str, m) -> bool:
    """A handler written on a select, a checkbox or a radio: it runs on a pick, not on a key."""
    if text[m.start():m.end()].startswith(("addEventListener", ".on")):
        return False
    tag = text.rfind("<", 0, m.start())
    head = text[tag:m.start()]
    return bool(re.match(r"<select\b", head, re.I)
                or re.match(r"<input\b", head, re.I) and re.search(r"type\s*=\s*[\"'](?:checkbox|radio|range|color|file)", head, re.I))


def _delays(text: str) -> list[int]:
    return [int(a or b) for a, b in DELAY.findall(text)]


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for m in HANDLER.finditer(text):
        if _not_keys(text, m):
            continue
        name = next((g for g in m.groups() if g), None)
        here = text[m.start():m.end()] + _inline(text, m)
        body = here
        if name and name.split(".")[0] not in KEYWORDS and not WAITS.fullmatch(name):
            body = here[:200] + "\n" + _body(text, name)
        else:  # an inline handler: read through the functions it calls in its first words
            named = re.findall(r"([A-Za-z_$][\w$]*)\s*\(", here[:200])
            named += re.findall(r"(?:debounce|throttle)\w*\(\s*([A-Za-z_$][\w$]*)\s*,", here[:200])  # debounce(lookUp, 20)
            for called in dict.fromkeys(named):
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
