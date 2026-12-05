"""Plain words for a brief, Tower text, or a report.

One idea per sentence, about 25 words. No excuse prose. The message names the next move.
A skill file is not checked. The hook is shared/hooks/plain_words.py. run.py uses this module,
and a remote builder gets this file with the other coordinate scripts.
"""
import json
import re

WORDS = 25
EXCUSE = re.compile(
    r"\b(?:unfortunately|i apologi[sz]e|i(?:['\u2019]m| am) sorry|"
    r"i was unable|i am unable|i could not|i couldn['\u2019]?t|as an ai|"
    r"it is important to note|it['\u2019]s worth noting|"
    r"delve|leverage|utilize|furthermore|moreover)\b",
    re.I,
)
# A report line that is a command or a path. Length does not apply; an excuse still does.
COMMAND_LINE = re.compile(
    r"^(Ticket|State|Branch/commit|Test|New tests|Entries ran|Charts|Range reviewed|Merge conflict|Feel|Older)\s*:",
    re.I,
)
TOWER_FIELDS = ("call", "recommendation", "evidence", "risk", "text", "item", "reason")


def kind_of(path):
    """brief, report, tower, or None. reports/old is a past report, so a new write there is not a new case."""
    parts = [p for p in re.split(r"[\\/]+", path or "") if p]
    if not parts:
        return None
    lower = [p.casefold() for p in parts]
    name = lower[-1]
    if any("brief" in p for p in lower):
        return "brief"
    if name.endswith(".md") and "reports" in lower:
        idx = len(lower) - 1 - lower[::-1].index("reports")
        if idx + 1 < len(lower) and lower[idx + 1] == "old":
            return None
        if idx == len(lower) - 2:
            return "report"
    if name in ("run-state.json", "page.html"):
        return "tower"
    return None


def sentences(text):
    out = []
    fence = False
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            fence = not fence
            continue
        if fence or not stripped or stripped.startswith("#"):
            continue
        stripped = re.sub(r"^[-*]\s+", "", stripped)
        for part in re.split(r"(?<=[.?!])\s+", stripped):
            part = part.strip()
            if part:
                out.append(part)
    return out


def problem(text, surface="tower"):
    """A one-line block message, or None. surface 'report' skips length on a command line."""
    if not isinstance(text, str) or not text.strip():
        return None
    if EXCUSE.search(text):
        return ("Blocked: excuse prose. Next: state the fact and the next move, in plain words, "
                "one idea per sentence. Excuse prose is the same block.")
    for sentence in sentences(text):
        if surface == "report" and COMMAND_LINE.match(sentence):
            continue
        if re.fullmatch(r"https?://\S+", sentence):
            continue
        n = len(sentence.split())
        if n > WORDS:
            return ("Blocked: %d words in one sentence. Next: split it into sentences of about %d words, "
                    "in plain words. A longer sentence is the same block." % (n, WORDS))
    return None


# A block on the Tower page. Inline tags stay in the sentence; these start a new one.
_BLOCK = re.compile(
    r"</?(?:p|div|li|h[1-6]|section|article|main|ul|ol|table|tr|br|title|text|tspan|span|figcaption|blockquote)\b[^>]*>",
    re.I,
)


def visible_html(text):
    """Page text with each block on its own line. A style or script block is not prose."""
    text = re.sub(r"<style[\s\S]*?</style>", "\n", text, flags=re.I)
    text = re.sub(r"<script[\s\S]*?</script>", "\n", text, flags=re.I)
    text = _BLOCK.sub("\n", text)
    return re.sub(r"<[^>]+>", " ", text)


def _collect(data, found):
    """Prose fields of a run-state document or of one edited object (a log line, a needs-you line)."""
    if isinstance(data, str):
        found.append(data)
    elif isinstance(data, list):
        for item in data:
            _collect(item, found)
    elif isinstance(data, dict):
        for field in ("right_now",) + TOWER_FIELDS:
            if isinstance(data.get(field), str):
                found.append(data[field])
        for key in ("tickets", "log", "needs_you", "parked", "limits"):
            if key in data:
                _collect(data[key], found)


def tower_strings(text):
    """Prose fields, or None when the text is not JSON. A one-object edit is checked, not only a whole file."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, (dict, list)):
        return None
    found = []
    _collect(data, found)
    return found


def pieces(path, text):
    """The strings to check for this path. A page's style block is not prose. A whole state file is its fields."""
    kind = kind_of(path)
    if kind != "tower":
        return kind, [text]
    name = re.split(r"[\\/]+", path)[-1].casefold()
    if name == "page.html":
        return kind, [visible_html(text)]
    fields = tower_strings(text)
    if fields is not None:
        return kind, fields
    return kind, [text]


def chunks(data):
    tool = data.get("tool_name") or ""
    inp = data.get("tool_input") or {}
    if tool not in ("Write", "Edit", "MultiEdit"):
        return []
    path = inp.get("file_path") or inp.get("path") or ""
    if tool == "Write":
        return [(path, inp.get("content") or "")]
    if tool == "Edit":
        return [(path, inp.get("new_string") or "")]
    out = []
    for edit in inp.get("edits") or []:
        if isinstance(edit, dict):
            out.append((edit.get("file_path") or edit.get("path") or path, edit.get("new_string") or edit.get("content") or ""))
    return out


def blocks(data):
    """The first block message for this tool call, or None."""
    for path, text in chunks(data):
        kind, parts = pieces(path, text)
        if kind is None:
            continue
        for part in parts:
            why = problem(part, surface=kind)
            if why:
                return why
    return None


def selftest():
    assert problem("Unfortunately I was unable to merge.")
    assert problem(" ".join(["word"] * 26))
    assert not problem(" ".join(["word"] * 25) + ".")
    assert not problem("The suite passed. Merge a-1.")
    long_test = "Test: " + " ".join(["pytest"] * 30)
    assert not problem(long_test, surface="report")
    long_charts = "Charts: unchanged, " + " ".join(["word"] * 30)
    assert not problem(long_charts, surface="report")
    assert problem(long_test, surface="brief")
    assert kind_of(r"runs\x\t-24-brief.md") == "brief"
    assert kind_of("reports/t-24.md") == "report"
    assert kind_of("reports/old/t-24.md") is None
    assert kind_of("SKILL.md") is None
    assert kind_of("run-state.json") == "tower"
    html = "<style>p { content: '" + " ".join(["word"] * 40) + "'; }</style><p class=\"now\">Building.</p>"
    assert not problem(visible_html(html), surface="tower")
    blocks_html = "<h1>Control Tower</h1><p>" + " ".join(["word"] * 10) + "</p><p>" + " ".join(["word"] * 10) + "</p>"
    assert not problem(visible_html(blocks_html), surface="tower")
    assert problem(visible_html("<p>" + " ".join(["word"] * 26) + "</p><p>Short.</p>"), surface="tower")
    excuse = '{"text":"Unfortunately I was unable to merge."}'
    assert blocks({"tool_name": "Edit", "tool_input": {"file_path": "run-state.json", "new_string": excuse}})
    plain = '{"call":"Merge a-1.","recommendation":"Yes.","evidence":"The suite passed.","risk":"A bad merge."}'
    assert not blocks({"tool_name": "Edit", "tool_input": {"file_path": "run-state.json", "new_string": plain}})
    print("ok")


