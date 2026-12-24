"""Run-state helper: edit the run-state JSON safely, then rebuild the page.

    python run.py note   --state run-state.json --text "Merged t-24." [--time HH:MM] [--updated HH:MM] [--out page.html]
    python run.py progress --state run-state.json [--out page.html]
    python run.py check  --state run-state.json [--at "YYYY-MM-DD HH:MM"] [--out page.html]
    python run.py ticket --state run-state.json --id t-24 --state-value done [--owner x] [--reason y] [--override] [--out page.html]
        [--handover] [--size-note "1 h 40, 210 tool uses"] [--tokens 41000 --session builder-24] [--fix-round [--fresh-builder]] [--supersede] [--machine studio] [--mark small|hard|none] [--model opus --effort high [--role builder] [--model-reason z] [--doms-word] [--rules BUILD-RULES.md]]
    python run.py pick   --rules BUILD-RULES.md --model opus --effort high [--role builder] [--model-reason z] [--doms-word] [--brief brief.txt]
    python run.py picks  --state run-state.json
    python run.py numbers --state run-state.json
    python run.py report --file reports/t-24.md --rules BUILD-RULES.md [--design design/t-24.txt] [--diff ticket.diff] [--map FEATURE-MAP.md --diff ticket.diff] [--charts REPO --diff ticket.diff]
    python run.py older mark  --check check.json --diff ticket.diff --dir <run folder>/older --ticket t-24 --repo <worktree>
    python run.py older list  --dir <run folder>/older
    python run.py older filed --dir <run folder>/older --id older-1 --issue "#57"
    python run.py map check --map FEATURE-MAP.md
    python run.py map maintain --map FEATURE-MAP.md --was old-map.md --diff ticket.diff --source source.md --live live.md --app <app repo>
    python run.py digest --dir <run folder>/reports [--dir <run folder>/reports/old] [--file reports/t-24.md]
    python run.py reviewers --rules BUILD-RULES.md --dir <run folder>/reports [--dir <folder>] [--file reports/t-24.md]
    python run.py models --state run-state.json --card MODELS.md --today YYYY-MM-DD --ids <id,id,...> [--out page.html]
    python run.py needs  --state run-state.json --call "..." --recommendation "..." --evidence "..." --risk "..." (--still media/x.png | --link https://...) --reason merge [--ticket t-19] [--out page.html]
    python run.py needs  --state run-state.json --clear (--call "..." | --text "...") [--out page.html]
    python run.py park   --state run-state.json --item "..." --reason "..." [--out page.html]
    python run.py unpark --state run-state.json --item "..." [--out page.html]
    python run.py slot   --state run-state.json --machine m1 [--running "one suite"] [--waiting "suite"]... [--clear] [--out page.html]
    python run.py queue request --state run-state.json --machine machine-a --suite "t-24 full suite" [--into main] [--at "YYYY-MM-DD HH:MM"] [--machines <profiles folder>] [--out page.html]
    python run.py queue start   --state run-state.json --machine machine-a [--at "YYYY-MM-DD HH:MM"] [--machines <profiles folder>] [--out page.html]
    python run.py queue finish  --state run-state.json --machine machine-a [--at "YYYY-MM-DD HH:MM"] [--machines <profiles folder>] [--out page.html]
    python run.py live  --state run-state.json --target staging --url http://127.0.0.1:9/ok --expect "Widget ready" [--at "YYYY-MM-DD HH:MM"] [--waiting-on Pat --since "YYYY-MM-DD HH:MM"] [--still media/x.png | --link https://...] [--out page.html]
    python run.py catchup --state run-state.json
    python run.py gates --state run-state.json [--rules BUILD-RULES.md] [--today YYYY-MM-DD] [--out page.html]
    python run.py walk  --state run-state.json --result "Walk on made-up data: 5 of 5 steps passed. Model called: none shown. Privacy review: PASS." [--rules BUILD-RULES.md] [--time HH:MM] [--out page.html]
    python run.py size [--worktree <builder's worktree>] [--state run-state.json [--id t-24] [--out page.html]]
    python run.py worktrees --repo <code repo> --into <integration branch> --protect <path> [--protect <path>] [--remove]

The page goes to --out, else page.html next to the state file. Nothing is written if the new state fails page.py's checks.
check sets run.checked, the coordinator's last check, to the clock (or --at), and adds no log line.
report checks a builder's report against the shape in the run's BUILD-RULES.md, and writes nothing. A Design line names the picture size, whether the screen follows the design file, and the yes count (ticket 196).
    With the design reviewer's verdict (--design, or <run folder>/design/<ticket id>.txt beside reports/), the Design and Dom check lines must carry its size, design file answer, counts and marks. A "new" the builder moved to "older" is refused; the coordinator rules a mark with a "ruled:" line in the verdict.
    A Feel line (the last line of ui-ux/check.py) that shows a fail is refused unless each failed line is marked " | older (<lines>)".
    An older mark needs an Older line that lists each marked line with its file, line numbers and ticket. With --diff, an Older item in a file the diff changed is refused.
older mark reads ui-ux/check.py --json output and the ticket's diff (or git diff --name-only list). A line whose every fail is in a file the diff does not touch is older (ticket 197).
    It prints the report's Feel line with the older mark, its Older line, and the lines still failing. With --report, it also writes those two lines into the report in place of any there. With --base (the check's --json output on the integration branch), a fail that names no file is older when that line fails there too (HQ #225). The scanned folder comes from the check's own project field, read against --repo; run check.py and this command from the worktree.
    A --folder that is not that folder is refused, and so is an absolute file path or an older path that is not a file in --repo, so a wrong folder cannot pass a changed file as older. --ticket must be a plain id.
    The first time an older fault shows, it writes one ticket body, <dir>/older-<n>.md, and one ledger entry, <dir>/ledger.json. A later run names that ticket and writes nothing.
    An Older item ends ", new" until its ticket is filed. It calls no tracker. Builders share the ledger; a lock file guards each change.
older list prints a gh issue create --body-file command for each ticket not filed yet, or "nothing to file".
older filed records the tracker's number for a ticket, so later reports name it. A ticket is filed once.
    With --map and --diff, it also refuses a missing or empty Entries ran line when the diff touches a mapped entry. A map with no entries is "no map" and does not pass.
    An entry may name a path in a registered chart. Entries ran then also names the moves that path exercised. States and moves with no map entry and no test are listed, and that list is not a pass. Pass --charts with --map when the map names a path.
    With --charts and --diff, it refuses a missing or empty Charts line when the diff touches a covered file, and unchanged with no reason. The last-confirmed commit moves in that same change only when the line says the chart still describes the code.
map check reads a feature map and writes nothing. A map with no entries is "no map" and does not pass.
map maintain checks one source pass and one live pass against the map. It accepts at most one proved correction and writes nothing. A stale map fails.
digest prints each report's Ticket, State, Branch/commit, Merge conflict, Feel, Older, Design, Dom check, Severe and Needs Dom lines, and every item under Design, Dom check, Severe and Needs Dom, and how many bytes it left unread (HQ #87).
    It is how a coordinator reads reports: the summary stays in its window and the full file does not. It writes nothing. A file with none of those lines prints its first line.
reviewers prints, for each reviewer in that report shape, how often it ran, gave no verdict and found something (HQ #96). No verdict on more than one ticket is flagged by name. It also lists test layers that ran and caught nothing. It writes nothing. Every reviewer stays. A line marked reviewer or test layer after its placeholder is counted. A line whose placeholder says verdict, reviewer or stand-in counts as a reviewer too, so a later reviewer line is included.
pick checks one pick against the routing table, as ticket does, and writes nothing. With --brief it also refuses a brief with stray words. start-builder.ps1 calls it.
picks prints the tickets' picks, lowest model first, as a table block for the run sheet, and writes nothing.
numbers prints each ticket's size, peak size, handovers, tokens, fix rounds (and those a fresh builder took) and superseded reports, as a table block, and writes nothing (HQ #240).
models adds one needs_you line when the model card is over 30 days old or lacks a block for an id in --ids. A fresh, complete card writes nothing.
needs adds or clears one needs-you line. An added line opens with what waits and carries a recommendation, the evidence, the risk, and a still or a link.
    --reason is merge, money, messages, scope or phi. A line with no recommendation, or any other reason, is refused and nothing is written.
park and unpark edit the parked list. park requires the reason. slot sets one test machine's running line (one suite) and its waiting lines. --clear drops that machine.
queue request asks for a slot, start begins the next waiting suite, and finish records the end. The merge into main (--into main) waits ahead of a trial, then the order asked. One suite per machine. A machine with no profile, or whose live check did not pass, is refused and nothing is written. finish still records the end when that check no longer passes, so the panel can clear.
live fetches one page and records what, when and the result on the Tower. A page that errors or lacks the expected text is recorded as not live, with the status. --waiting-on and --since record who it waits on outside, and since when. The word live in a note, or in the current status, is refused unless a recorded pass is still fresh.
catchup prints the 2-hour note and writes nothing. The note opens with what waits, or says nothing does. Stills come before the recap. The recap stays under about 100 words.
gates reads the standing-gate table in the run's BUILD-RULES.md (## This run) and records it on the Tower. Each row names the gate, who ruled, the date and the source. A row with no ruling from Dom, a row whose only source is the coordinator, a yes or no, a question, or a date after --today, is refused and nothing is written. No table, or a table with no rows, records an empty list. The page shows the gates in force.
walk sets gate G2 from the batch walk's one-line result, and adds that line and the reason to the log. G2 passes only when every step passed and the privacy review says PASS, and one more thing holds.
    Either the line names the model that was called, or the App model line in the run's BUILD-RULES.md (## This run) says `none (<the rule file or ticket that says so>)`.
    No such line, a line with no source, any text after the closing bracket, a source that names no file (CLAUDE.md) and no ticket (t-3, #198, ticket 198), or a source that is only the coordinator, means the app calls a model. Then a walk with no model call fails G2, and the reply says to ask Dom. A result line in another shape, or one whose model is neither a name nor none shown (unknown, not shown), is refused and nothing is written.
ticket sets one ticket's state from house chart `ticket`. A move the chart does not allow is refused and nothing changes. The reply names the allowed moves.
Done needs reports/<id>.md beside the state file, and every blocker done. The same state is not a move.
--override with --reason does the move, records the reason, and adds the ticket to needs_you so Dom can answer from the Tower line alone.
An override with no reason is refused and nothing is written.
--tokens with --session records one builder session's total tokens on the ticket, for a builder with no transcript to read; the same session name again replaces it. --fix-round adds one fix round, and --fresh-builder with it also counts it as a fresh builder's.
--supersede moves reports/<id>.md to reports/old/<id>-<n>.md, the next number, and sets the ticket's superseded count from the old reports there. No report, or a move to done, is refused and nothing moves.
A bad edit changes nothing. A valid one rebuilds the page.
size prints this session's token counts from its own transcript, or with --worktree those of the newest session started there.
    It also prints limit, model and window. limit is half that model's context window (HQ #71). Only an exact known id has a window. Any other id prints limit=none. The builder size is still printed and, with --id, still recorded.
    --state adds over=ok|soft|hard against its builder_limits, whether or not the model is known; --id also records the size on that ticket. Otherwise it writes nothing.
    --id also keeps the ticket's peak size and that session's total tokens, by session, so a second measure or a handover loses and doubles nothing (HQ #240).
worktrees prints remove or keep, with the reason, for each worktree of the repo. Only --remove changes anything, and it never forces.
"""
import argparse
import datetime
import http.client
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

def _load_hq_paths():
    import importlib.util
    here = Path(__file__).resolve().parent
    for folder in (here, *here.parents):
        cand = folder / "hq_paths.py"
        if cand.is_file():
            spec = importlib.util.spec_from_file_location("hq_paths", cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("hq_paths.py is missing; keep it in the plugin skills/ folder, or copy it beside this script")


hq_paths = _load_hq_paths()

sys.path.insert(0, str(Path(__file__).parent))
import featuremap  # noqa: E402
import older  # noqa: E402
import page  # noqa: E402

TOKEN_FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
MODELS = page.MODELS  # lowest first
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Half the running model's window (HQ #71). Supersedes the old fixed handover cap.
HANDOVER_FRACTION = 0.5
WINDOW_1M = 1_000_000
WINDOW_200K = 200_000
# Dateless ids with a 1M window, plus the Anthropic API aliases from the model card.
# Source: platform.claude.com context-windows, 2026-12-01; the 5.6 ids from the models overview, 2026-12-21.
# Only an exact id in this set has that window.
# shortcut: Claude Mythos Preview's id is not in the model list, so it has no window. Add the id when a transcript shows it.
CONTEXT_1M = frozenset({
    "haiku", "sonnet", "opus", "fable",
    "claude-haiku-5-5",
    "claude-sonnet-4-6", "claude-sonnet-5", "claude-sonnet-5-5", "claude-sonnet-5-6",
    "claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8", "claude-opus-5", "claude-opus-5-5", "claude-opus-5-6",
    "claude-fable-5", "claude-fable-5-1", "claude-fable-5-2",
    "claude-mythos-5", "claude-mythos-5-1", "claude-mythos-5-2",
})
# Exact pre-4.6 ids left at 200k. A dated snapshot is a different id and is unknown.
# Source: platform.claude.com context-windows, 2026-12-01.
CONTEXT_200K = frozenset({
    "claude-haiku-4-5",
    "claude-sonnet-4-5",
    "claude-opus-4-5",
})


def routing(rules):
    """The routing table in the run's BUILD-RULES.md: role -> (floor, default, ceiling), each a (model, effort) pair."""
    text = Path(rules).read_text(encoding="utf-8-sig")
    sec = re.search(r"^## This run *$(.*?)(?=^## |\Z)", text, re.M | re.S)  # an example table elsewhere in the file must not count
    found = re.findall(r"^\| *Role *\| *Floor *\| *Default *\| *Ceiling *\| *\n\|[-|: ]+\| *\n((?:\|.*\n?)+)", sec.group(1) if sec else "", re.M)
    if len(found) != 1:
        raise ValueError("%s has %d routing tables (Role | Floor | Default | Ceiling) in its '## This run' section; it needs exactly 1" % (rules, len(found)))
    table = {}
    for line in found[0].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        picks = [tuple(c.split()) for c in cells[1:]]
        if len(cells) != 4 or any(len(p) != 2 or p[0] not in MODELS or p[1] not in EFFORTS for p in picks):
            raise ValueError("%s: routing table row %r is not <role> | <model> <effort> x3" % (rules, line.strip()))
        table[cells[0]] = picks
    return table


def standing_rows(rules):
    """The standing-gate table in ## This run. No table means none are in force."""
    text = Path(rules).read_text(encoding="utf-8-sig")
    sec = re.search(r"^## This run *$(.*?)(?=^## |\Z)", text, re.M | re.S)
    body = sec.group(1) if sec else ""
    found = re.findall(
        r"^\| *Gate *\| *Ruled by *\| *Date *\| *Source *\| *\n\|[-|: ]+\| *\n((?:\|.*\n?)*)",
        body,
        re.M,
    )
    if len(found) > 1:
        raise ValueError("%s has %d standing-gate tables in its '## This run' section; it needs one" % (rules, len(found)))
    if not found:
        # a table left outside ## This run must not be read as "no gates", or the next call would clear the Tower
        if re.search(r"^\| *Gate *\| *Ruled by *\| *Date *\| *Source *\|", text, re.M):
            raise ValueError("%s: the standing-gate table has to be in '## This run', or the gates in force would be cleared" % rules)
        return []
    rows = []
    for line in found[0].splitlines():
        if not line.strip():
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not any(cells):
            continue
        if len(cells) != 4:
            raise ValueError("%s: standing gate row %r is not Gate | Ruled by | Date | Source" % (rules, line.strip()))
        rows.append({"gate": cells[0], "by": cells[1], "date": cells[2], "source": cells[3]})
    return rows


# a file name (CLAUDE.md), or a ticket (t-3, #198, ticket 198)
SOURCE_NAME = re.compile(r"(?i)[\w-]{2,}\.[a-z]{2,}\b|#\d+|\b[a-z]+-\d+\b|\bticket \d+")


def no_model_source(rules):
    """Where the project says the app calls no model, from the App model line in ## This run. None means the app calls a model."""
    try:
        text = Path(rules).read_text(encoding="utf-8-sig")
    except OSError:
        return None  # no rules file is no such line
    sec = re.search(r"^## This run *$(.*?)(?=^## |\Z)", text, re.M | re.S)  # a line elsewhere in the file must not count
    lines = re.findall(r"(?im)^- App model:(.*)$", sec.group(1) if sec else "")
    if len(lines) != 1:  # two lines can disagree, so neither counts
        return None
    # one pair of brackets, and nothing after it: "none (CLAUDE.md) for the UI; a-model for search (t-12)" names a model
    found = re.fullmatch(r"(?i)none *\(([^()]+)\)", lines[0].strip().strip("`").strip())
    source = found.group(1).strip() if found else ""
    if "<" in source or ">" in source or page.coordinator_only(source):
        return None  # the coordinator's own word is not the project's rule
    if not SOURCE_NAME.search(source):
        return None  # "me" or "I checked, 2 times" names no file and no ticket
    return source


WALK_LINE = re.compile(r"Walk on made-up data: (\d+) of (\d+) steps passed\. Model called: (\S.*?)\. Privacy review: (PASS|FIX|not run)\.")


NOT_A_MODEL = re.compile(r"(?i)\b(?:none|no|not|n/?a|unknown|nothing|nil|null|shown|tbd)\b|^\W*$"
                         r"|(?<![\w-])(?:unclear|unspecified|missing|unconfirmed)(?![\w-])")


def walk_verdict(result, rules):
    """(status, why, label) for gate G2, from the batch walk's one-line result and the run's build rules."""
    found = WALK_LINE.fullmatch(result)
    if not found:
        raise ValueError('--result is not the walk\'s line: "Walk on made-up data: <passed> of <total> steps passed. '
                         'Model called: <name, or none shown>. Privacy review: PASS, FIX or not run."')
    passed, total, model, privacy = int(found.group(1)), int(found.group(2)), found.group(3).strip(), found.group(4)
    if passed > total:
        raise ValueError("--result says %d of %d steps passed" % (passed, total))
    called = not re.fullmatch(r"(?i)none(?: shown)?", model)
    # "unknown" or "not shown" is no model's name, and must not pass as a model call
    if "<" in model or ">" in model or (called and NOT_A_MODEL.search(model)):
        raise ValueError("--result needs the model's name after Model called, or none shown: %r is neither" % model)
    if total == 0 or passed < total:
        return "failed", "%d of %d steps passed." % (passed, total), None
    if privacy != "PASS":
        return "failed", "Privacy review: %s." % privacy, None
    if called:
        return "passed", "A model call was shown: %s." % model, "walk: model call shown"
    source = no_model_source(rules)
    if source:
        return "passed", "The build rules say the app calls no model. Source: %s." % source.rstrip("."), "walk: app calls no model"
    return "failed", "No model call was shown, and the build rules do not say the app calls no model.", None


def check_pick(table, role, model, effort, reason, doms_word):
    """Refuse a pick the routing table does not allow. A pick is above another when its model is higher, or the same model at a higher effort."""
    if model not in MODELS:
        raise ValueError("model %r is not one of %s" % (model, ", ".join(MODELS)))
    if effort not in EFFORTS:
        raise ValueError("effort %r is not one of %s" % (effort, ", ".join(EFFORTS)))
    if role not in table:
        raise ValueError("role %r is not in the routing table (%s)" % (role, ", ".join(table)))
    rank = lambda p: (MODELS.index(p[0]), EFFORTS.index(p[1]))
    floor, default, ceiling = table[role]
    if rank((model, effort)) < rank(floor):
        raise ValueError("%s %s is below the %s floor (%s %s)" % (model, effort, role, *floor))
    if effort in ("xhigh", "max") and not doms_word:
        raise ValueError("effort %s needs Dom's word: add --doms-word once he has given it" % effort)
    if rank((model, effort)) > rank(default) and not reason:
        raise ValueError("%s %s is above the %s default (%s %s), so it needs --model-reason" % (model, effort, role, *default))
    if rank((model, effort)) > rank(ceiling) and model != "fable" and not doms_word:  # Dom 11/11: fable on the coordinator's judgement; anything else needs his word
        raise ValueError("%s %s is above the %s ceiling (%s %s); only fable may go above it, with a reason, or add --doms-word once he has given it" % (model, effort, role, *ceiling))


def stray_words(text):
    """Stray words a brief or a brief template must not hold (HQ #225: a template line read "Run every other 纪律 line
    here" and was copied into about ten briefs). A letter from a script other than Latin is refused, with its line."""
    import unicodedata
    probs = []
    for n, line in enumerate(text.splitlines(), 1):
        odd = sorted({ch for ch in line if unicodedata.category(ch).startswith("L") and ord(ch) > 0x24F
                      and not unicodedata.name(ch, "").startswith("LATIN")})
        if odd:
            probs.append("line %d holds letters that are not English: %s" % (n, " ".join(odd)))
    return probs


def check_brief(text):
    """The brief's text, or ValueError naming its stray words, so nothing starts on a bad brief."""
    probs = stray_words(text)
    if probs:
        raise ValueError("the brief is refused: " + "; ".join(probs[:5]))
    return text


def _shape_kind(line):
    """required, screen (leave the whole group out), mapped, or covered (only when a ticket touches one), or older
    (only when the Feel line marks older)."""
    if "when Feel marks older" in line:
        return "older"
    if "screen changes only" in line:
        return "screen"
    if "mapped feature" in line:
        return "mapped"
    if "covered file" in line:
        return "covered"
    return "required"


CHARTS_LINE = re.compile(r"^Charts\s*:")


def take_top_line(text, pattern):
    """Pull top-level lines that match. Returns (first value or None, the text without them, how many)."""
    found, kept = [], []
    for line in text.splitlines(keepends=True):
        if pattern.match(line):
            found.append(line.split(":", 1)[1])
        else:
            kept.append(line)
    return (found[0] if found else None), "".join(kept), len(found)


# Worst last, as ORDER in ui-ux/uiux_core.py. warn comes with the project file (ticket 184).
FEEL_RESULTS = ("pass", "near", "warn", "not measured", "fail")
FEEL_SHAPE = ("Feel is not the last line of ui-ux/check.py: a result (pass, near, warn, not measured or fail), "
              "then its parts split on \" | \", with scan, probe, fail, near and not measured parts, "
              "its first word the worst result its counts show")
FEEL_LINE = re.compile(r"^Feel\s*:")
OLDER_LINE = re.compile(r"^Older\s*:")
FEEL_IDS = r"[A-Z]\d+(?:, [A-Z]\d+)*"  # check.py joins the line numbers with ", "
_COUNT = r"(0|[1-9]\d*)"
FEEL_PARTS = {
    "scan": re.compile(r"scan (?:yes|no)"),
    "probe": re.compile(r"probe (?:yes|no)"),
    "fail": re.compile(r"fail %s(?: \((%s)\))?" % (_COUNT, FEEL_IDS)),
    "near": re.compile(r"near %s" % _COUNT),
    "not measured": re.compile(r"not measured %s" % _COUNT),
    "warn": re.compile(r"warn %s(?: \((%s)\))?" % (_COUNT, FEEL_IDS)),
}
FEEL_NEEDS = ("scan", "probe", "fail", "near", "not measured")  # warn and the project part came later, so they may be absent
FEEL_WORDS = re.compile(r"(?:scan|probe|fail|near|not measured|warn|older)\b")


def _ids(text):
    return [x.strip() for x in text.split(",") if x.strip()]


def _counted(m):
    """(count, ids) of a fail or warn part, or None when they disagree."""
    count, ids = int(m.group(1)), _ids(m.group(2) or "")
    return (count, ids) if len(ids) == count and len(set(ids)) == count else None


def feel_problems(value):
    """What is wrong with a Feel line (ticket 183), which holds UI and UX line T6. It must be the last line of ui-ux/check.py, as it printed: one line,
    split on " | ", each known part once, other parts (such as the project part) free. Its first word is the worst result
    its counts show. A fail is refused unless each failed line is marked " | older (<lines>)"."""
    line = value.strip()
    if not value.startswith(" ") or value[1:2].isspace() or "\n" in line:
        return [FEEL_SHAPE]
    parts = line.split(" | ")
    if parts[0] not in FEEL_RESULTS:
        return [FEEL_SHAPE]
    found, older = {}, None
    for part in parts[1:]:
        if part.startswith("older"):
            m = re.fullmatch(r"older \(([^()]*)\)", part)
            if not m or older is not None:
                return [FEEL_SHAPE]
            older = _ids(m.group(1))
            if not older or len(set(older)) != len(older):
                return ["Feel's older mark must name each line once, as \" | older (<lines>)\""]
            continue
        key = next((k for k, rx in FEEL_PARTS.items() if rx.fullmatch(part)), None)
        if key is None:
            if not part or part != part.strip() or FEEL_WORDS.match(part):
                return [FEEL_SHAPE]  # a known part written wrong, or spaced wrong
        elif key in found:
            return [FEEL_SHAPE]
        else:
            found[key] = FEEL_PARTS[key].fullmatch(part)
    if any(k not in found for k in FEEL_NEEDS):
        return [FEEL_SHAPE]
    fail = _counted(found["fail"])
    warn = _counted(found["warn"]) if "warn" in found else (0, [])
    if fail is None or warn is None:
        return [FEEL_SHAPE]
    (fails, failed), warns = fail, warn[0]
    nears, unmeasured = int(found["near"].group(1)), int(found["not measured"].group(1))
    worst = "fail" if fails else "not measured" if unmeasured else "warn" if warns else "near" if nears else "pass"
    if parts[0] != worst:
        return [FEEL_SHAPE]
    problems, marked = [], older or []
    stray = [x for x in marked if x not in failed]
    if stray:
        problems.append("Feel marks older on a line that did not fail: %s" % ", ".join(stray))
    left = [x for x in failed if x not in marked]
    if left:
        problems.append("Feel shows a fail: %s. Fix it, or mark a fault in a part this ticket did not change "
                        "by adding \" | older (%s)\"" % (", ".join(left), ", ".join(left)))
    return problems


DESIGN_LINE = re.compile(r"(\d{2,4})[x×](\d{2,4}) \| (design file follows|design file does not follow \(.+?\)|no design file)"
                         r" \| (\d+)/(\d+) yes(?=$|[;,(\s])", re.S)
DOM_OFF = re.compile(r"(?:not the Tower|off)(?=$|[;,.\s])")
MARK_WORDS = ("new", "older", "report-only")
QID = r"[A-Z]{1,2}\d+"
VERDICT_LINE = re.compile(r"(?:size: (\d{2,4})[x×](\d{2,4})|design file: (follows|does not follow: .+|none)"
                          r"|(%s): (yes|no, (new|older|report-only)(?:, .+)?)"
                          r"|ruled: (%s) (older|report-only|new): .+)" % (QID, QID), re.I)
BRIEF_QUESTION = re.compile(r"(%s): .*?( \(report-only\))?" % QID)


def read_verdict(text):
    """The design reviewer's verdict file (ticket 196): size, design file, and each answer with its mark, after
    any ruling by the coordinator. A heading, a capital or a full stop at the end is fine.
    Raises ValueError on a line it cannot read, an answer given twice, or a ruling before its answer."""
    v = {"size": None, "design": None, "answers": {}, "brief": None}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = VERDICT_LINE.fullmatch(line.rstrip("."))
        if not m:
            raise ValueError("the design verdict's line %d is not one the reviewer writes: %r" % (n, line[:80]))
        if m.group(1):
            v["size"] = "%sx%s" % (m.group(1), m.group(2))
        elif m.group(3):
            v["design"] = m.group(3).split(":")[0].lower()
        elif m.group(4):
            qid = m.group(4).upper()
            if qid in v["answers"]:
                raise ValueError("the design verdict answers %s twice (line %d)" % (qid, n))
            v["answers"][qid] = (m.group(6) or "yes").lower()
        else:
            qid = m.group(7).upper()
            if qid not in v["answers"]:
                raise ValueError("the design verdict's line %d, ruled: %s, comes before the reviewer's answer to %s"
                                 % (n, qid, qid))
            if v["answers"][qid] == "yes":
                raise ValueError("the design verdict's line %d rules %s, but the reviewer answered it yes" % (n, qid))
            v["answers"][qid] = m.group(8).lower()
    return v


def read_brief(text):
    """The design review brief review.py wrote: its size, whether it names a design file, and its questions."""
    size = re.search(r"^Size: \w+, (\d{2,4})[x×](\d{2,4})", text, re.M)
    design = re.search(r"^Design file: (.+?)\s*$", text, re.M)
    asks = text.split("\n## Questions", 1)
    if not size or not design or len(asks) < 2:
        raise ValueError("the design brief is not one review.py writes: it needs its Size, Design file and Questions lines")
    ids, report_only = [], set()
    for line in asks[1].splitlines():
        m = BRIEF_QUESTION.fullmatch(line.strip())
        if m:
            ids.append(m.group(1))
            if m.group(2):
                report_only.add(m.group(1))
    return {"size": "%sx%s" % size.groups(), "design": design.group(1).lower() != "none", "ids": ids,
            "report_only": report_only}


def brief_problems(verdict, brief):
    """The verdict must answer the brief it was given: the same size, design file and questions."""
    problems = []
    if verdict["size"] != brief["size"]:
        problems.append("the reviewer's verdict says size %s, but its brief says %s" % (verdict["size"] or "nothing", brief["size"]))
    if verdict["design"] is None:
        problems.append("the reviewer's verdict has no design file line")
    elif (verdict["design"] == "none") == brief["design"]:
        problems.append("the reviewer's verdict says design file %s, but its brief %s" % (
            verdict["design"], "names one" if brief["design"] else "has no design file"))
    missing = [k for k in brief["ids"] if k not in verdict["answers"]]
    extra = [k for k in verdict["answers"] if k not in brief["ids"]]
    if missing:
        problems.append("the reviewer's verdict does not answer %s" % ", ".join(missing))
    if extra:
        problems.append("the reviewer's verdict answers %s, which its brief does not ask" % ", ".join(extra))
    wrong = [k for k, mark in verdict["answers"].items() if mark == "report-only" and k not in brief["report_only"]]
    if wrong:
        problems.append("%s is marked report-only, but its brief does not mark that question (report-only)" % ", ".join(wrong))
    return problems


def _no_items(value):
    """Each "<id> no (...)" in a report line, as (id, its marks). A screen name may hold brackets of its own.
    Every mark word anywhere in the bracket counts, in any case, so "now older" or "older (I2)" is still older."""
    out = []
    for m in re.finditer(r"(?<![\w-])(%s) no \(" % QID, value):
        depth, inside = 1, ""
        for ch in value[m.end():]:
            depth += {"(": 1, ")": -1}.get(ch, 0)
            if depth == 0:
                break
            inside += ch
        words = [w.lower() for w in re.findall(r"(?<![\w-])(new|older|report-only)(?![\w-])", inside, re.I)]
        out.append((m.group(1), list(dict.fromkeys(words))))
    return out


def design_problems(design, dom, verdict=None):
    """The Design and Dom check lines of a screen change (ticket 196). Design names the picture size, whether the
    screen follows the design file, and the yes count. With the reviewer's verdict, the lines must carry its size,
    its design file answer, its counts, and each new "no" as new: only the reviewer or the coordinator moves a mark.
    With no verdict, a mark other than new is refused: only the reviewer gives it.
    This holds UI and UX line T2: a second agent judges, and the builder cannot overrule it (older.py files the
    one ticket an older "no" gets)."""
    problems = []
    first = (design or "").strip()
    dom = (dom or "").strip()
    m = DESIGN_LINE.match(first)
    if not m:
        return ["Design must start with the picture size, whether the screen follows the design file, and the yes count, "
                "as \"375x812 | design file follows | 60/62 yes\" (or \"design file does not follow (<what>)\", "
                "or \"no design file\")"]
    size, follows, yes, asked = "%sx%s" % (m.group(1), m.group(2)), m.group(3), int(m.group(4)), int(m.group(5))
    if yes > asked:
        problems.append("Design says %d/%d yes: more yes than questions" % (yes, asked))
    items = {"Design": _no_items(first), "Dom check": _no_items(dom)}
    named = {}
    for line_name, found in items.items():
        for qid, _ in found:
            if qid in named:
                problems.append("%s names %s twice" % (line_name, qid))
            named[qid] = line_name
    marks = {qid: got for found in items.values() for qid, got in found}
    if verdict is None:
        for qid, got in marks.items():
            moved = [w for w in got if w != "new"]
            if moved:
                problems.append("%s no is marked %s, but there is no design verdict: only the reviewer marks a no "
                                "older or report-only, in <run folder>/design/<ticket id>.txt" % (qid, " ".join(moved)))
        return problems
    if verdict["size"] and verdict["size"] != size:
        problems.append("Design names %s, but the reviewer saw pictures at %s" % (size, verdict["size"]))
    said = {"design file follows": "follows", "no design file": "none"}.get(follows, "does not follow")
    if verdict["design"] and verdict["design"] != said:
        problems.append("Design says the screen %s the design file, but the reviewer said %s"
                        % ({"follows": "follows", "none": "has no", "does not follow": "does not follow"}[said], verdict["design"]))
    for line_name, value, ids in (("Design", first, [k for k in verdict["answers"] if not k.startswith("DC")]),
                                  ("Dom check", dom, [k for k in verdict["answers"] if k.startswith("DC")])):
        if line_name == "Dom check":
            off = DOM_OFF.match(value)
            if ids and off:
                problems.append("Dom check says %s, but the reviewer answered the Dom check questions" % off.group(0))
                continue
            if not ids:
                if not off:
                    problems.append("Dom check: the reviewer had no Dom check questions, so write \"not the Tower\"")
                continue
        yes_n = sum(1 for k in ids if verdict["answers"][k] == "yes")
        count = (yes, asked) if line_name == "Design" else None
        if line_name == "Dom check":
            dc = re.match(r"(\d+)/(\d+) yes", value)
            count = (int(dc.group(1)), int(dc.group(2))) if dc else None
            if count is None:
                problems.append("Dom check must start with the yes count, as \"%d/%d yes\"" % (yes_n, len(ids)))
        if count is not None and count != (yes_n, len(ids)):
            problems.append("%s says %d/%d yes, but the reviewer answered %d/%d yes" % (line_name, count[0], count[1], yes_n, len(ids)))
        for k in ids:
            mark = verdict["answers"][k]
            if mark == "yes":
                continue
            got = marks.get(k) if named.get(k) == line_name else None
            if got is None:
                problems.append("%s leaves out %s, which the reviewer marked no, %s" % (line_name, k, mark))
            elif mark not in got or set(got) - {"new", mark}:
                problems.append("%s marks %s %s, but the reviewer marked it %s. Only the reviewer or the coordinator "
                                "can change that" % (line_name, k, " ".join(got) or "with no mark", mark))
    return problems


def report_problems(text, rules, feature_map=None, diff=None, charts=None, registered=None, test_texts=None, verdict=None):
    """The lines a report lacks, leaves empty, repeats or puts out of order. Lines marked "screen changes only" may be left out, but not left empty. A mapped-feature line may be left out until a map and a diff say the ticket touches one. A covered-file line may be left out until charts and a diff say the ticket touches one."""
    shape = re.search(r"^## Report$.*?^```\n(.*?)^```", rules.read_text(encoding="utf-8"), re.S | re.M)
    if not shape:
        raise ValueError("%s has no report shape" % rules)
    keys = {s.split(":")[0]: _shape_kind(s) for s in shape.group(1).splitlines()}
    holes = {s.split(":")[0]: re.findall(r"<[^<>]*>", s) for s in shape.group(1).splitlines()}
    # an old run copy of the rules has no Entries ran line, so pull it out before the shape swallows it
    pulled, pulled_n = None, 0
    pulled_charts, pulled_charts_n = None, 0
    body = text
    if feature_map is not None and "Entries ran" not in keys:
        pulled, body, pulled_n = featuremap.take_entries_line(body)
    # an old run copy of the rules has no Charts line, so pull it out before the shape swallows it
    if charts is not None and "Charts" not in keys:
        pulled_charts, body, pulled_charts_n = take_top_line(body, CHARTS_LINE)
    # an old run copy of the rules has no Feel line, so pull it out and still check it
    pulled_feel, pulled_feel_n = None, 0
    if "Feel" not in keys:
        pulled_feel, body, pulled_feel_n = take_top_line(body, FEEL_LINE)
    # an old run copy of the rules has no Older line either, so pull one a builder wrote and still check it
    pulled_older, pulled_older_n = None, 0
    if "Older" not in keys:
        pulled_older, body, pulled_older_n = take_top_line(body, OLDER_LINE)
    found = re.split(r"^(%s):" % "|".join(re.escape(k) for k in keys), body, flags=re.M)
    pairs = list(zip(found[1::2], found[2::2]))  # a value runs to the next key, so a list under a key counts
    order = [list(keys).index(k) for k, _ in pairs]
    problems = ["%s is missing" % k for k, kind in keys.items() if kind == "required" and k not in dict(pairs)]
    screen = [k for k, kind in keys.items() if kind == "screen"]
    if any(k in dict(pairs) for k in screen):  # a screen change carries all of these lines, so one alone is a report cut short
        problems += ["%s is missing" % k for k in screen if k not in dict(pairs)]
    problems += ["%s is empty" % k for k, v in pairs if not v.strip()]
    # honest reports write <worktree> inside a line as shorthand, so there only the shape's own words count; a line that is all placeholder counts too
    # shortcut: a reworded placeholder inside a line passes, tighten it if one ever gets through
    problems += ["%s still holds a placeholder" % k for k, v in pairs
                 if v.strip().startswith("<") or re.search(r"^\s*(- )?<[^<>\n]*>\s*$", v, re.M) or any(h in v for h in holes[k])]
    if any(a >= b for a, b in zip(order, order[1:])):
        problems.append("lines are out of order or repeated (a list line starts with \"- \")")
    if found[0].strip():
        problems.append("there is text before the first line")
    if re.search(r"^Feel[ \t]+:", text, re.M):
        problems.append("write the Feel line as \"Feel:\", with no space before the colon (it says \"Feel :\")")
    feel = dict(pairs).get("Feel", pulled_feel)
    if pulled_feel_n > 1:
        problems.append("Feel is repeated")
    if pulled_feel_n and not (pulled_feel or "").strip():
        problems.append("Feel is empty")
    if feel is not None and feel.strip():
        problems += feel_problems(feel)
    # the Older line lists each fault Feel marks older (ticket 197); an old run copy of the rules has none, so skip it
    have_older = dict(pairs).get("Older") if "Older" in keys else pulled_older
    if pulled_older_n > 1:
        problems.append("Older is repeated")
    if ("Older" in keys or pulled_older_n) and (have_older is None or have_older.strip()):
        changed = older.changed_files(diff) if diff is not None else None
        problems += older.report_problems(feel, have_older, changed)
    elif pulled_older_n:
        problems.append("Older is empty")
    why = page.prose.problem(text, surface="report")
    if why:
        problems.append(why)
    # a reason may wrap or carry a list. A run copy of the rules from before <reason> keeps its bare stuck.
    state = r"done|stuck \(.*\S.*\).*" if "<reason>" in holes.get("State", ()) else r"done|stuck( \(.*\S.*\).*)?"
    if not re.fullmatch(state, dict(pairs).get("State", "done").strip(), re.S):
        problems.append("State is not done or stuck (reason)")
    # the design check fits the app (ticket 196); a run copy of the rules from before it keeps its old Design line
    design_shape = next((s for s in shape.group(1).splitlines() if s.startswith("Design:")), "")
    if "picture size" in design_shape and dict(pairs).get("Design", "").strip():
        problems += design_problems(dict(pairs)["Design"], dict(pairs).get("Dom check"), verdict)
        if verdict is not None and verdict.get("brief") is not None:
            problems += brief_problems(verdict, verdict["brief"])
    if "picture size" in design_shape and verdict is not None and "Design" not in dict(pairs):
        problems.append("the reviewer wrote a design verdict for this ticket, but the report has no Design line")
    if "picture size" not in design_shape and dict(pairs).get("Design", "").strip():
        print("run.py: note: the Design and Dom check lines were not checked against the design verdict: this run's "
              "rules copy is from before ticket 196", file=sys.stderr)
    if feature_map is not None:
        have = dict(pairs)
        if pulled_n:
            have["Entries ran"] = pulled if pulled is not None else ""
        extra = featuremap.report_line_problems(
            have, feature_map, diff if diff is not None else "", registered, test_texts)
        if pulled_n > 1:
            extra.append("Entries ran is repeated")
        if pulled and (pulled.strip().startswith("<") or "<entries that ran, or none>" in pulled):
            extra.append("Entries ran still holds a placeholder")
        for item in extra:
            if item not in problems:
                problems.append(item)
    if charts is not None:
        import chartline
        have = dict(pairs)
        if pulled_charts_n:
            have["Charts"] = pulled_charts if pulled_charts is not None else ""
        extra = chartline.line_problems(have, charts, diff if diff is not None else "")
        if pulled_charts_n > 1:
            extra.append("Charts is repeated")
        if pulled_charts and (pulled_charts.strip().startswith("<") or "<unchanged, updated, or none touched>" in pulled_charts):
            extra.append("Charts still holds a placeholder")
        for item in extra:
            if item not in problems:
                problems.append(item)
    return problems


def day(text, what):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text or ""):
        raise ValueError("%s %r is not YYYY-MM-DD" % (what, text))
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError("%s %r is not a real date" % (what, text))


def card_line(card, today, ids):
    """The needs_you line for a model card that is over 30 days old or lacks a block for an id, else None."""
    text = Path(card).read_text(encoding="utf-8-sig")
    head = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]  # the file's own Checked: line sits above the first block
    found = re.search(r"^Checked: *(\S*) *$", head, re.M)
    if not found:
        raise ValueError("%s has no 'Checked: YYYY-MM-DD' line above its first block" % card)
    checked, today = day(found.group(1), "%s Checked:" % card), day(today, "--today")
    if checked > today:
        raise ValueError("%s Checked: %s is after --today %s" % (card, checked, today))
    ids = [i.strip() for i in ids.split(",") if i.strip()]
    if not ids:
        raise ValueError("--ids is empty: give the ids from the claude-api skill's Current Models table")
    have = set(re.findall(r"^- Id: `([^`]+)`", text[len(head):], re.M))  # only a block's own Id line counts
    problems = []
    if (today - checked).days > 30:
        problems.append("it was checked on %s, %d days ago (the limit is 30)" % (checked, (today - checked).days))
    missing = [i for i in ids if i not in have]
    if missing:
        problems.append("it has no block for %s" % ", ".join(missing))
    if problems:
        return "The model card (skills/coordinate/MODELS.md) is out of date: %s. An HQ ticket refreshes the card." % "; ".join(problems)
    return None


def transcript(worktree=None):
    """This session's transcript, or with a worktree the newest session started there (a builder from start-builder.ps1)."""
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    if worktree is not None:
        # Claude Code names a project folder after its path, each character that is not a letter or digit as "-"
        folder = base / "projects" / re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(worktree))
        found = sorted(folder.glob("*.jsonl"), key=os.path.getmtime)  # a handover's fresh builder is newer than the old one
        if not found:
            raise ValueError("no transcript for a session in %s under %s" % (worktree, folder))
        return found[-1]
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not sid:
        raise ValueError("CLAUDE_CODE_SESSION_ID is not set")
    found = sorted(base.glob("projects/*/%s.jsonl" % sid), key=os.path.getsize)  # a bulk copy can leave a newer partial file, so the largest wins
    if not found:
        raise ValueError("no transcript for session %s under %s" % (sid, base))
    return found[-1]


def context_window(model):
    """The running model's context window, in tokens, or None when the id is not an exact known id."""
    if model in CONTEXT_1M:
        return WINDOW_1M
    if model in CONTEXT_200K:
        return WINDOW_200K
    return None


def handover_limit(model):
    """Half the model's window, as a whole number of tokens, and the window. (None, None) when the id is unknown."""
    window = context_window(model)
    if window is None:
        return None, None
    limit = window * HANDOVER_FRACTION
    whole = int(limit)
    if limit != whole:
        raise ValueError("the handover limit for model %r is not a whole number of tokens" % model)
    return whole, window


def session_size(path):
    """One session's main window: tokens in the window now, all tokens used, all tokens less cache reads, and the model of that last reply."""
    usages, last, last_model = {}, None, None
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            row = json.loads(line)
            if row.get("type") != "assistant" or row.get("isSidechain"):
                continue
            message = row.get("message") or {}
            usage = message.get("usage")
            if usage is None:
                continue
            missing = [k for k in TOKEN_FIELDS if usage.get(k) is None]
            if missing:  # a low count could fake a fall in the per-ticket comparison, so give no number
                raise ValueError("a transcript row has no %s" % missing[0])
            if any(usage[k] for k in TOKEN_FIELDS):  # a row of zeros must not become the context
                usages[message.get("id") or i] = last = usage  # a streamed reply repeats its id, and its last row is final
                last_model = message.get("model")
    if not usages:
        raise ValueError("the transcript has no token counts yet")
    total = sum(u[k] for u in usages.values() for k in TOKEN_FIELDS)
    return sum(last[k] for k in TOKEN_FIELDS), total, total - sum(u["cache_read_input_tokens"] for u in usages.values()), last_model


def size_line(sizes, over=None):
    """context, total, fresh, then the handover limit and the model window it was taken from. An unknown id prints limit=none."""
    context, total, fresh, model = sizes
    shown = model if isinstance(model, str) and model and not any(ch.isspace() for ch in model) else "none"
    limit, window = handover_limit(shown if shown != "none" else None)
    if limit is None:
        line = "context=%d total=%d fresh=%d limit=none model=%s" % (context, total, fresh, shown)
    else:
        line = "context=%d total=%d fresh=%d limit=%d model=%s window=%d" % (context, total, fresh, limit, shown, window)
    if over is not None:
        line += " over=%s" % over
    return line


def git(where, *args):
    # no stdin: on Windows git can stop and ask about a locked file, and a hidden coordinator cannot answer
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)


def worktree_plan(repo, into, protect):
    """Each worktree of the repo as (path, why it stays), with None for one to remove. Anything unclear stays."""
    key = lambda p: os.path.normcase(os.path.realpath(p))
    # an exact match only: int^0 or INT can still resolve, and then the run's own worktree shows as merged and goes
    if git(repo, "for-each-ref", "--format=%(refname)", "refs/heads/" + into).stdout.splitlines() != ["refs/heads/" + into]:
        raise ValueError("%s has no local branch %r" % (repo, into))
    listed = git(repo, "worktree", "list", "--porcelain")
    if listed.returncode:
        raise ValueError(listed.stderr.strip())
    blocks = [dict(s.partition(" ")[::2] for s in b.split("\n")) for b in listed.stdout.strip().split("\n\n")]  # not splitlines: a path may hold U+2028
    paths = {key(b["worktree"]) for b in blocks}
    wrong = [p for p in protect if not p.strip() or key(p) not in paths]
    if wrong:  # a typo here would leave the real worktree open to removal
        raise ValueError("--protect %r is not a worktree of %s, so nothing changed" % (wrong[0], repo))
    protected = {key(p) for p in protect} | {key(repo)}  # removing the folder we run git from would fail the rest
    plan = []
    for i, b in enumerate(blocks):
        path, branch = b["worktree"], b.get("branch", "")
        if i == 0:  # git lists the main checkout first
            why = "main checkout"
        elif key(path) in protected:
            why = "protected"
        elif any(k.startswith(key(path) + os.sep) for k in paths):  # git deletes the whole folder, and a worktree inside it
            why = "holds another worktree"
        elif "locked" in b:
            why = "locked"
        elif not branch:
            why = "no branch"
        elif branch == "refs/heads/" + into:
            why = "the run's own worktree"
        else:
            # shortcut: git counts ignored files as clean so they go with the worktree, check them too if real work is ever lost that way
            status = git(path, "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none")
            merged = git(repo, "merge-base", "--is-ancestor", branch, "refs/heads/" + into).returncode
            if status.returncode or merged not in (0, 1):
                why = "could not check"
            elif status.stdout.strip():
                why = "uncommitted work"
            else:
                why = "branch not merged into %s" % into if merged else None
        plan.append((path, why))
    return plan


def as_list(state, key):
    val = state.get(key)
    if val is None:
        return []
    if not isinstance(val, list):
        raise ValueError("%s must be a list" % key)
    return val


def _s(v):
    return v.strip() if isinstance(v, str) else ""


def need_matches(item, key):
    if isinstance(item, str):
        return item.strip() == key
    if isinstance(item, dict):
        return _s(item.get("call")) == key or _s(item.get("text")) == key
    return False


def known_ticket(state, tid):
    if tid is None:
        return None
    if not isinstance(tid, str) or not tid.strip():
        raise ValueError("--ticket is empty")
    tid = tid.strip()
    ids = [t.get("id") for t in state.get("tickets") or [] if isinstance(t, dict)]
    if tid not in ids:
        raise ValueError("no ticket with id %r" % tid)
    return tid


def edit_needs(state, a):
    """Add or clear one needs-you line. Returns the text to print after the page is written."""
    needs = as_list(state, "needs_you")
    if a.clear:
        if any(getattr(a, name) for name in ("recommendation", "evidence", "risk", "still", "link", "reason", "ticket")):
            raise ValueError("a clear takes one of --call or --text")
        keys = [s.strip() for s in (a.call, a.text) if isinstance(s, str) and s.strip()]
        if len(keys) != 1:
            raise ValueError("a clear takes one of --call or --text")
        kept = [n for n in needs if not need_matches(n, keys[0])]
        if len(kept) == len(needs):
            raise ValueError("not in needs_you: %s" % keys[0])
        state["needs_you"] = kept
        return "cleared"
    if a.text:
        raise ValueError("a needs-you line uses --call, not --text (--text is for --clear)")
    item = {"call": a.call, "recommendation": a.recommendation, "evidence": a.evidence, "risk": a.risk,
            "still": a.still, "link": a.link, "reason": a.reason}
    tid = known_ticket(state, a.ticket)
    if tid:
        item["ticket"] = tid
    item = page.check_need(item)
    if any(need_matches(n, item["call"]) for n in needs):
        raise ValueError("already in needs_you: %s" % item["call"])
    needs.append(item)
    state["needs_you"] = needs
    return page.needs_line(item)


def edit_park(state, a):
    item, reason = (a.item or "").strip(), (a.reason or "").strip()
    if not item:
        raise ValueError("a parked item needs a name (--item)")
    if not reason:
        raise ValueError("a parked item needs its reason (--reason)")
    why = page.prose.problem(item, surface="tower") or page.prose.problem(reason, surface="tower")
    if why:
        raise ValueError(why)
    parked = as_list(state, "parked")
    for p in parked:
        if isinstance(p, dict) and isinstance(p.get("item"), str) and p["item"].strip() == item:
            p["item"], p["reason"] = item, reason
            state["parked"] = parked
            return "parked: %s" % item
    parked.append({"item": item, "reason": reason})
    state["parked"] = parked
    return "parked: %s" % item


def edit_unpark(state, a):
    item = (a.item or "").strip()
    if not item:
        raise ValueError("a parked item needs a name (--item)")
    parked = as_list(state, "parked")
    kept = [p for p in parked if not (isinstance(p, dict) and isinstance(p.get("item"), str) and p["item"].strip() == item)]
    if len(kept) == len(parked):
        raise ValueError("not parked: %s" % item)
    state["parked"] = kept
    return "unparked: %s" % item


def edit_slot(state, a):
    machine = (a.machine or "").strip()
    if not machine:
        raise ValueError("a test machine needs a name (--machine)")
    slots = as_list(state, "slots")
    idx = next((i for i, s in enumerate(slots) if isinstance(s, dict) and str(s.get("machine", "")).strip() == machine), None)
    if a.clear:
        if a.running is not None or a.waiting is not None:
            raise ValueError("a clear drops the machine; leave out --running and --waiting")
        if idx is None:
            raise ValueError("no slot named %r" % machine)
        del slots[idx]
        state["slots"] = slots
        return "slot cleared: %s" % machine
    if a.running is None and a.waiting is None:
        raise ValueError("set --running or --waiting, or --clear to drop the machine")
    if a.running is not None and len(a.running) > 1:
        raise ValueError("%s runs one suite at a time; put the others in --waiting" % machine)
    if idx is None:
        row = {"machine": machine, "running": [], "waiting": []}
        slots.append(row)
    else:
        row = slots[idx]
        if not isinstance(row, dict):
            raise ValueError("slots must be a list of objects, each with a machine")
        row["machine"] = machine
    if a.running is not None:
        row["running"] = [r.strip() for r in a.running if r.strip()]
    if a.waiting is not None:
        row["waiting"] = [w.strip() for w in a.waiting if w.strip()]
    state["slots"] = slots
    running = ", ".join(page.suite_label(x) for x in (row.get("running") or [])) or "idle"
    waiting = ", ".join(page.suite_label(x) for x in (row.get("waiting") or [])) or "none"
    return "slot %s: running=%s waiting=%s" % (machine, running, waiting)


def queue_at(at):
    if at is None:
        return time.strftime("%Y-%m-%d %H:%M")
    at = at.strip()
    try:
        page.clock_time(at, "time")
    except ValueError:
        raise ValueError("time %r is not a real YYYY-MM-DD HH:MM" % at) from None
    return at


def queue_machine(name):
    name = (name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", name):
        raise ValueError("a test machine needs a name like machine-a (--machine)")
    return name


def suite_of(item):
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, dict) and isinstance(item.get("suite"), str):
        return item["suite"].strip()
    return ""


def waiting_rank(pair):
    """Merge into main first, then the order asked. A line with no asked time was already waiting."""
    index, item = pair
    into, asked = "trial", ""
    if isinstance(item, dict):
        into = item.get("into") or "trial"
        asked = item.get("asked") or ""
    return (0 if into == "main" else 1, 1 if asked else 0, asked, index)


def lines_of(row, key):
    val = row.get(key) or []
    if not isinstance(val, list):
        raise ValueError("slots %s must be a list" % key)
    return list(val)


def profile_ok(name, machines, live):
    """Refuse a machine with no profile. request and start also refuse a live check that did not pass."""
    root = Path(machines).resolve()
    profile = (root / ("%s.md" % name)).resolve()
    if profile.parent != root or not profile.is_file():
        raise ValueError("no profile for %s" % name)
    if not live:
        return
    try:
        checker = hq_paths.hq_script("machines", "check.py", vendored=hq_paths.vendored_machines_check())
    except hq_paths.HQPathError as err:
        raise ValueError(str(err)) from None
    if not checker.is_file():
        raise ValueError("no live check script (machines/check.py); %s" % hq_paths.HQ_ROOT_HINT)
    r = subprocess.run(
        [sys.executable, "-I", str(checker), "live", name, "--root", str(root)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode == 0:
        return
    status = "fail"
    found = re.match(re.escape(name) + r": (fail|offline|refused)\b", (r.stdout or "").strip())
    if found:
        status = found.group(1)
    raise ValueError("%s's live check did not pass (%s)" % (name, status))


def find_slot(state, machine):
    for row in as_list(state, "slots"):
        if isinstance(row, dict) and str(row.get("machine", "")).strip() == machine:
            return row
    return None


def edit_queue(state, a):
    """Request, start or finish one suite. Returns the sentence to print. A refusal writes nothing."""
    machine = queue_machine(a.machine)
    at = queue_at(a.at)
    if a.action == "request":
        suite = (a.suite or "").strip()
        if not suite:
            raise ValueError("a suite needs a name (--suite)")
        into = (a.into or "trial").strip()
        if into not in ("main", "trial"):
            raise ValueError("--into is main or trial")
    elif a.suite or a.into:
        raise ValueError("start and finish take a machine; leave out --suite and --into")
    try:
        machines = a.machines or str(hq_paths.hq_subdir("machines"))
    except hq_paths.HQPathError as err:
        raise ValueError(str(err)) from None
    profile_ok(machine, machines, live=a.action != "finish")
    row = find_slot(state, machine)
    created = row is None
    if created:
        if a.action == "finish":
            raise ValueError("nothing is running on %s" % machine)
        if a.action == "start":
            raise ValueError("nothing is waiting on %s" % machine)
        row = {"machine": machine, "running": [], "waiting": []}
    running, waiting = lines_of(row, "running"), lines_of(row, "waiting")
    if a.action == "finish":
        if not running:
            raise ValueError("nothing is running on %s" % machine)
        item = running[0]
        done = {"suite": item.strip()} if isinstance(item, str) else dict(item)
        if not suite_of(done):
            raise ValueError("nothing is running on %s" % machine)
        done["finished"] = at
        fin = row.get("finished")
        if fin is None:
            fin = []
        elif not isinstance(fin, list):
            raise ValueError("finished must be a list")
        row["running"] = []
        row["finished"] = fin + [done]
        msg = "finished %s on %s at %s" % (suite_of(done), machine, at)
    elif a.action == "start":
        if running:
            raise ValueError("%s already has a suite running" % machine)
        waiting = [it for _, it in sorted(enumerate(waiting), key=waiting_rank)]
        if not waiting:
            raise ValueError("nothing is waiting on %s" % machine)
        item = waiting.pop(0)
        if isinstance(item, str):
            item = {"suite": item.strip(), "into": "trial", "asked": at}
        else:
            item = dict(item)
        item["started"] = at
        row["running"] = [item]
        row["waiting"] = waiting
        msg = "started %s on %s at %s" % (suite_of(item), machine, at)
    else:
        if suite in [suite_of(x) for x in running + waiting]:
            raise ValueError("%s is already on %s" % (suite, machine))
        item = {"suite": suite, "into": into, "asked": at}
        if not running and not waiting:
            item["started"] = at
            row["running"] = [item]
            msg = "started %s on %s at %s" % (suite, machine, at)
        else:
            waiting.append(item)
            row["waiting"] = [it for _, it in sorted(enumerate(waiting), key=waiting_rank)]
            msg = "waiting %s on %s" % (suite, machine)
    if created:
        slots = as_list(state, "slots")
        slots.append(row)
        state["slots"] = slots
    return msg


def _read_body(resp):
    """The body, or None when the response is cut off. A cut-off page is not a pass."""
    try:
        # shortcut: a stand-in page over 1 MB is cut off; raise the cap if a real page is larger
        return resp.read(1_000_000)
    except http.client.HTTPException:
        return None


def fetch_page(url):
    """(status, body) from one GET. status is None when the page did not answer, or 'interrupted' when the body stopped."""
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = _read_body(resp)
            if raw is None:
                return "interrupted", ""
            charset = resp.headers.get_content_charset() or "utf-8"
            return str(resp.status), raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as e:
        raw = _read_body(e)
        text = "" if raw is None else raw.decode("utf-8", errors="replace")
        return str(e.code), text
    except http.client.HTTPException:
        return "interrupted", ""
    except (urllib.error.URLError, TimeoutError, OSError):
        return None, ""


def judge_page(code, body, expect):
    """A pass is a 2xx page that holds the expected text. An error or the wrong text is not live."""
    if code is None:
        return "not live", "could not open"
    if not str(code).startswith("2"):
        return "not live", str(code)
    if expect in body:
        return "live", str(code)
    return "not live", "%s, wrong text" % code


def edit_gates(state, a, sp):
    """Record the standing gates from the run's build rules. A bad row changes nothing."""
    rules = a.rules or str(sp.with_name("BUILD-RULES.md"))
    today = day(a.today, "--today") if a.today else datetime.date.today()
    rows = standing_rows(rules)
    for i, row in enumerate(rows):
        page.check_standing(row, "row %d" % (i + 1), today=today)
    state["standing"] = rows
    if not rows:
        return "no standing gates"
    return "\n".join("%s: %s, %s" % (r["gate"], r["by"], r["date"]) for r in rows)


def edit_walk(state, a, sp):
    """Set gate G2 from the batch walk's result line, and log the line with the reason. A bad line changes nothing."""
    result = (a.result or "").strip()
    rules = a.rules or str(sp.with_name("BUILD-RULES.md"))
    status, why, label = walk_verdict(result, rules)
    if a.time is not None and not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", a.time):
        raise ValueError("time %r is not HH:MM (00:00 to 23:59)" % a.time)
    text = "%s Gate G2 %s. %s" % (result, status, why)
    problem = page.prose.problem(text, surface="tower")
    if problem:
        raise ValueError(problem)
    gate = {"id": "G2", "status": status, "why": why}
    if label:
        gate["label"] = label
    gates = as_list(state, "gates")
    at = next((i for i, g in enumerate(gates) if isinstance(g, dict) and g.get("id") == "G2"), len(gates))
    state["gates"] = gates[:at] + [gate] + [g for g in gates[at:] if not (isinstance(g, dict) and g.get("id") == "G2")]
    state.setdefault("log", []).append({"time": a.time or time.strftime("%H:%M"), "text": text})
    msg = "G2 %s: %s" % (status, why)
    if status == "failed" and why.startswith("No model call"):
        msg += "\nThe merge holds. Ask Dom through run.py needs, or add the App model line to %s if the project's rules say the app calls no model." % rules
    return msg


def edit_live(state, a):
    """Check one page and record the result. A bad argument writes nothing. A miss is still recorded."""
    target = (a.target or "").strip()
    url = (a.url or "").strip()
    expect = a.expect.strip() if isinstance(a.expect, str) else ""
    if not target or any(c in target for c in "\n\r"):
        raise ValueError("a page check needs a target (--target)")
    if not expect:
        raise ValueError("a page check needs the expected text (--expect)")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("a page check needs an http or https url with no password (--url)")
    at = queue_at(a.at)
    who = (a.waiting_on or "").strip()
    since = (a.since or "").strip()
    if bool(who) != bool(since):
        raise ValueError("waiting on someone outside needs both --waiting-on and --since")
    if who:
        if any(c in who for c in "\n\r"):
            raise ValueError("waiting on someone outside needs a name (--waiting-on)")
        try:
            page.clock_time(since, "since")
        except ValueError:
            raise ValueError("since %r is not a real YYYY-MM-DD HH:MM" % since) from None
        why = page.prose.problem(who, surface="tower")
        if why:
            raise ValueError(why)
    still = page.rel_url(a.still, "still") if a.still else ""
    link = (a.link or "").strip()
    if link and not re.fullmatch(r"https?://\S+", link):
        raise ValueError("a link starts with http:// or https://")
    result, status = judge_page(*fetch_page(url), expect)
    record = {"target": target, "url": url, "expect": expect, "at": at, "result": result, "status": status}
    if who:
        record["waiting_on"] = who
        record["since"] = since
    if still:
        record["still"] = still
    if link:
        record["link"] = link
    page.check_live(record, "live")
    kept = [r for r in as_list(state, "live") if not (isinstance(r, dict) and str(r.get("target", "")).strip() == target)]
    kept.append(record)
    state["live"] = kept
    page.release_live_claims(state)  # a miss drops the pass, so a status that said live can be saved as not live
    msg = "%s: %s at %s (%s)" % (target, result, at, status)
    if who:
        msg += ". Waiting on %s since %s" % (who, since)
    return msg


# Field names in BUILD-RULES-template.md's report shape. A shown list runs up to the next one of these.
REPORT_KEYS = (
    "Ticket", "State", "Branch/commit", "Test", "New tests", "Entries ran", "Charts", "Range reviewed",
    "Merge conflict", "Standards+Spec", "Codex", "Browser", "Feel", "Older", "Design", "Dom check",
    "Acceptance", "Severe", "Known limits", "Needs Dom",
)
# Design and Dom check carry a new "no" (SKILL.md section 2: look at the screenshots, and reject one left with no ticket).
DIGEST_KEYS = ("Ticket", "State", "Branch/commit", "Merge conflict", "Feel", "Older", "Design", "Dom check", "Severe", "Needs Dom")
ITEM_KEYS = ("Design", "Dom check", "Severe", "Needs Dom")  # a list under one of these is shown, up to 5 items


def _list_items(lines, start, to_next_key):
    """Bullets after a field line. to_next_key reads the whole field, through blanks and notes, up to the next report line."""
    items = []
    for nxt in lines[start:]:
        head = nxt.split(":", 1)[0]
        if ":" in nxt and not nxt.startswith("- ") and head in REPORT_KEYS:
            break
        if nxt.startswith("- "):
            items.append(nxt)
        elif not to_next_key:
            break
    return items


def report_digest(text):
    """The summary lines of one report (HQ #87): the keys in DIGEST_KEYS, each cut to 200 characters. A list under Design, Dom check, Severe or Needs Dom is read up to the next report line and shown (5 items at most, and a line says how many more); under any other key it is only counted."""
    lines = text.lstrip("\ufeff").splitlines()
    out = []
    for i, line in enumerate(lines):
        key = line.split(":", 1)[0]
        if key not in DIGEST_KEYS or ":" not in line:
            continue
        value = line.split(":", 1)[1].strip()
        items = _list_items(lines, i + 1, key in ITEM_KEYS)
        out.append(("%s: %s" % (key, value))[:200] + ("" if key in ITEM_KEYS or not items else " (+%d items under it)" % len(items)))
        if key in ITEM_KEYS:  # a new "no", what is severe, and what waits on Dom, must not be summed up as a count
            out.extend(it[:200] for it in items[:5])
            if len(items) > 5:
                out.append("- (+%d more items in the file)" % (len(items) - 5))
    if not out:
        first = next((ln.strip() for ln in lines if ln.strip()), "")
        out.append(first[:200] or "(empty file)")
    return out


def digest_files(dirs, files):
    """Each report file in the folders (the .md files directly in each, sorted) and the named files, as (path, bytes, summary lines)."""
    paths = [p for d in dirs for p in sorted(Path(d).glob("*.md"))] + [Path(f) for f in files]
    found = []
    for p in paths:
        text = p.read_text(encoding="utf-8-sig")
        found.append((p, len(text.encode("utf-8")), report_digest(text)))
    return found


# The report shape named these before the marks. A run's own copy of the rules may still lack the marks.
KNOWN_REVIEWERS = {"Standards+Spec", "Codex", "Design", "Dom check"}
KNOWN_LAYERS = {"Test", "New tests", "Browser"}


def report_shape(rules):
    """(key, kind) from the report fence. kind is reviewer, test or None.

    A mark after the placeholder decides. A placeholder that says verdict, reviewer or stand-in
    is a reviewer too, so a line added later is counted. The names above cover a copy with no marks.
    """
    text = Path(rules).read_text(encoding="utf-8-sig")
    shape = re.search(r"^## Report$.*?^```\n(.*?)^```", text, re.S | re.M)
    if not shape:
        raise ValueError("%s has no report shape" % rules)
    rows, seen = [], set()
    for line in shape.group(1).splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        key = key.strip()
        if not key:
            continue
        if key in seen:
            raise ValueError("%s is repeated in the report shape" % key)
        seen.add(key)
        outside = re.sub(r"<[^<>]*>", " ", rest)
        marked_reviewer = bool(re.search(r"(?i)\breviewer\b", outside))
        marked_test = bool(re.search(r"(?i)\btest layer\b", outside))
        says_review = bool(re.search(r"(?i)\b(?:verdict|reviewer|stand-in)\b", rest))
        if marked_test and marked_reviewer:
            raise ValueError("%s is both a reviewer and a test layer" % key)
        if marked_test and says_review and key not in KNOWN_LAYERS:
            raise ValueError("%s is both a reviewer and a test layer" % key)
        if marked_reviewer:
            kind = "reviewer"
        elif marked_test:
            kind = "test"
        elif says_review or key in KNOWN_REVIEWERS:
            kind = "reviewer"
        elif key in KNOWN_LAYERS:
            kind = "test"
        else:
            kind = None
        rows.append((key, kind))
    return rows


def _report_paths(dirs, files):
    """The .md files directly in each folder, then the named files. A path is read once. A missing path is refused."""
    paths, seen = [], set()
    for folder in dirs:
        d = Path(folder)
        if not d.is_dir():
            raise ValueError("%s is not a folder" % folder)
        for p in sorted(d.glob("*.md")):
            if not p.is_file():
                continue
            key = p.resolve()
            if key not in seen:
                seen.add(key)
                paths.append(p)
    for name in files:
        p = Path(name)
        if not p.is_file():
            raise ValueError("%s is not a file" % name)
        key = p.resolve()
        if key not in seen:
            seen.add(key)
            paths.append(p)
    return paths


def _one_clean(part):
    if re.fullmatch(r"(?i)(?:pass|passed|clean|none|ok|no bugs|no findings|nothing|nothing found|all yes)", part):
        return True
    match = re.fullmatch(r"(?i)(\d+)/(\d+) yes", part)
    return bool(match and match.group(1) == match.group(2))


def _parts(text):
    return [re.sub(r"\s+", " ", p.strip().rstrip(".")) for p in re.split(r",|\band\b", text) if p.strip()]


def _bare_clean(text):
    parts = _parts(text)
    return bool(parts) and all(_one_clean(p) for p in parts)


def _explicit_finding(text):
    """A "no", a bug, or a failed check. A clean pass is not one, even when it says "no bugs" or "nothing found"."""
    if _bare_clean(text):
        return False
    if re.search(r"(?i)\b(?:bugs?|findings?|found|fails?|failed|failures?)\b", text):
        return True
    if re.search(r"(?i)\bno\b", text) and not re.search(r"(?i)\bno (?:bugs|findings|verdict)\b", text):
        return True
    match = re.search(r"(?i)(\d+)/(\d+) yes", text)
    return bool(match and match.group(1) != match.group(2))


def _is_clean(text):
    # a finding kept in parentheses still counts: "9/9 yes (Q4 no, fixed)" found something
    if any(_explicit_finding(note) for note in re.findall(r"\(([^)]*)\)", text)):
        return False
    return _bare_clean(re.sub(r"\([^)]*\)", " ", text))


def _clause_verdict(rest):
    """skip, no verdict, clean, found, or aside. An empty clause named a reviewer and said nothing.

    shortcut: words that are not a pass, a "no", a bug, or a failure are an aside. They do not count as a finding.
    """
    text = rest.strip()
    if not text:
        return "no verdict"
    if re.fullmatch(r"(?i)off\.?", text) or re.match(r"(?i)not run\b", text):
        return "skip"
    if re.search(r"(?i)\bno verdict\b|\bgave none\b", text):
        return "no verdict"
    # An unresolved count is not a verdict. It must not turn "no verdict" into a pass.
    if re.fullmatch(r"(?i)unresolved\s*:?\s*\d+", text):
        return "aside"
    labeled = re.fullmatch(r"(?i)findings\s*:\s*(.*)", text)
    if labeled:
        value = labeled.group(1).strip().rstrip(".")
        if not value or _bare_clean(value):
            return "clean"
        return "found"
    if _explicit_finding(text):
        return "found"
    if _is_clean(text):
        return "clean"
    return "aside"


def _clause_subject(clause, line_key, reviewers):
    # A screen label such as "Settings:" stays on the line's reviewer. Only a reviewer name, or stand-in, splits off.
    text = clause.strip()
    match = re.match(r"(?i)(?:claude\s+)?stand-in\b\s*:?\s*(.*)$", text)
    if match:
        rest = re.sub(r"(?i)^ran,?\s+", "", match.group(1).strip())
        return "Claude stand-in", rest
    match = re.match(r"^([A-Z][A-Za-z+ ]{0,40}?):\s*(.*)$", text)
    if match and match.group(1).strip():
        name = reviewers.get(match.group(1).strip().casefold())
        if name:
            return name, match.group(2).strip()
    return line_key, text


def _fold(old, new):
    """A reason after "no verdict" stays a no verdict. A later pass or a real finding is a verdict and replaces it."""
    if old is None or old == "aside":
        return new
    if new == "aside":
        return old
    if old == "found" or new == "found":
        return "found"
    if new == "no verdict":
        return "no verdict"
    if new == "clean" and old == "no verdict":
        return "clean"
    return old


_VERDICT_RANK = {"aside": 0, "clean": 1, "no verdict": 2, "found": 3}


def _reviewer_hits(value, line_key, reviewers):
    """name -> outcome for one reviewer line. A blank line ran nothing. One report counts a reviewer once."""
    text = value.strip()
    if not text:
        return {}
    design = DESIGN_LINE.match(text) if line_key == "Design" else None
    if design:  # the size and a followed or absent design file are not findings; a design file not followed is
        text = ("found: design file not followed; " if "does not follow" in design.group(3) else "") + text[design.start(4):]
    hits = {}
    for clause in re.split(r"\s*;\s*|\n+|(?<=\.)\s+", text):
        clause = re.sub(r"^-\s+", "", clause).strip()
        if not clause:
            continue
        name, rest = _clause_subject(clause, line_key, reviewers)
        outcome = _clause_verdict(rest)
        if outcome == "skip":
            continue
        hits[name] = _fold(hits.get(name), outcome)
    return hits


def _layer_outcome(value):
    """caught, nothing, or None when the layer did not run.

    shortcut: a failure with neither a number nor fail/error counts as caught nothing. Widen this if a suite hides a failure.
    """
    text = value.strip()
    if not text or re.fullmatch(r"(?i)none\.?", text) or re.match(r"(?i)not run\b", text):
        return None
    nums = [int(n) for n in re.findall(r"(?i)(\d+)\s*(?:FAIL|failed|failures|errors?)\b", text)]
    if nums:
        return "caught" if any(n > 0 for n in nums) else "nothing"
    if re.search(r"(?i)\b(?:fail(?:ed|ure|ures)?|errors?)\b", text):
        return "caught"
    return "nothing"


def _pairs(text, keys):
    if not keys:
        return []
    found = re.split(r"^(%s):" % "|".join(re.escape(k) for k in keys), text.lstrip("\ufeff"), flags=re.M)
    return list(zip(found[1::2], found[2::2]))


def _ticket_id(pairs, path):
    for key, value in pairs:
        if key == "Ticket":
            token = value.strip().split()
            if token:
                return token[0]
    return Path(path).stem


def reviewer_lines(dirs, files, rules):
    """The printed table. Shape reviewers are listed even at zero. A name that only appears in a value is listed once it runs."""
    rows = report_shape(rules)
    keys = [key for key, _ in rows]
    kind_of = dict(rows)
    reviewers = [key for key, kind in rows if kind == "reviewer"]
    reviewer_names = {key.casefold(): key for key in reviewers}
    layers = [key for key, kind in rows if kind == "test"]
    counts = {name: {"ran": 0, "no verdict": 0, "found": 0, "tickets": set()} for name in reviewers}
    extra = []
    layer_ran = {name: False for name in layers}
    layer_caught = {name: False for name in layers}
    for path in _report_paths(dirs, files):
        pairs = _pairs(path.read_text(encoding="utf-8-sig"), keys)
        tid = _ticket_id(pairs, path)
        seen = {}
        for key, value in pairs:
            kind = kind_of.get(key)
            if kind == "reviewer":
                for name, outcome in _reviewer_hits(value, key, reviewer_names).items():
                    old = seen.get(name)
                    if old is None or _VERDICT_RANK[outcome] > _VERDICT_RANK[old]:
                        seen[name] = outcome
            elif kind == "test":
                outcome = _layer_outcome(value)
                if outcome is None:
                    continue
                layer_ran[key] = True
                if outcome == "caught":
                    layer_caught[key] = True
        for name, outcome in seen.items():
            if name not in counts:
                counts[name] = {"ran": 0, "no verdict": 0, "found": 0, "tickets": set()}
                extra.append(name)
            counts[name]["ran"] += 1
            if outcome == "no verdict":
                counts[name]["no verdict"] += 1
                counts[name]["tickets"].add(tid)
            elif outcome == "found":
                counts[name]["found"] += 1
    order = reviewers + extra
    lines = ["Reviewers: none"] if not order else [
        "%s: ran %d, no verdict %d, found something %d" % (name, counts[name]["ran"], counts[name]["no verdict"], counts[name]["found"])
        for name in order
    ]
    flags = ["Flag: %s gave no verdict on %s" % (name, ", ".join(sorted(counts[name]["tickets"])))
             for name in order if len(counts[name]["tickets"]) >= 2]
    lines.extend(flags or ["Flag: none"])
    quiet = [name for name in layers if layer_ran[name] and not layer_caught[name]]
    lines.append("Test layers that caught nothing: %s" % (", ".join(quiet) if quiet else "none"))
    return lines


def ticket_chart():
    """House chart `ticket`, the moves the ticket command allows."""
    path = page.house_chart("ticket")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise ValueError("house chart ticket cannot be read") from None
    states = data.get("states") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("id") != "ticket" or not isinstance(states, dict):
        raise ValueError("house chart ticket has no states")
    return data


def add_tokens(ticket, name, total):
    """HQ #240: one builder session's total tokens, by name. The same name again replaces, so a second measure never counts twice."""
    sessions = dict(ticket.get("token_sessions") or {})
    sessions[name] = total
    ticket["token_sessions"] = sessions
    ticket["tokens"] = sum(sessions.values())


def ticket_counts(ticket, a):
    """HQ #240: --tokens with --session, and --fix-round with --fresh-builder. A bad pair raises, and nothing is written."""
    if (a.tokens is None) != (a.session is None):
        raise ValueError("--tokens needs --session" if a.session is None else "--session needs --tokens")
    if a.fresh_builder and not a.fix_round:
        raise ValueError("--fresh-builder needs --fix-round")
    if a.tokens is not None:
        if not re.fullmatch(r"[0-9]+", a.tokens.strip()):
            raise ValueError("--tokens must be a whole number, 0 or more: one builder session's total tokens")
        if not a.session.strip():
            raise ValueError("--session must name the builder session")
        add_tokens(ticket, a.session.strip(), int(a.tokens.strip()))
    if a.fix_round:
        ticket["fix_rounds"] = ticket.get("fix_rounds", 0) + 1
        if a.fresh_builder:  # HQ #240, audit R8: a round a fresh builder took, a cold start
            ticket["fix_rounds_fresh"] = ticket.get("fix_rounds_fresh", 0) + 1


def supersede_move(ticket, state_path, new_state):
    """(report, its place in reports/old/) for --supersede, with the ticket's count set from the old reports on disk."""
    if new_state == "done":
        raise ValueError("--supersede moves the report away, and done needs it: supersede it with a move to building")
    src = report_file(state_path, ticket.get("id"))
    if src is None:
        raise ValueError("ticket id %r is not a file name, so it has no report" % ticket.get("id"))
    if not src.is_file():
        raise ValueError("no report to supersede: %s is not there" % src)
    pattern = re.compile(r"%s-([0-9]+)\.md" % re.escape(src.stem))
    old = src.parent / "old"
    taken = [int(m.group(1)) for m in (pattern.fullmatch(f.name) for f in (old.iterdir() if old.is_dir() else ())) if m]
    ticket["superseded"] = len(taken) + 1  # from the disk, so a move made by hand before this still counts
    return src, old / ("%s-%d.md" % (src.stem, max(taken, default=0) + 1))


def numbers_table(tickets):
    """HQ #240: each ticket's size, peak, handovers, tokens, fix rounds and superseded reports, as a run sheet table block."""
    unread = "not measured"
    rows = [[str(t.get("id")), str(t.get("size", t.get("size_note") or unread)), str(t.get("size_peak", unread)),
             str(t.get("handovers", 0)), str(t.get("tokens", unread)), str(t.get("fix_rounds", 0)),
             str(t.get("fix_rounds_fresh", 0)), str(t.get("superseded", 0))] for t in tickets]
    return {"kind": "table", "heads": ["Ticket", "Size", "Peak", "Handovers", "Tokens", "Fix rounds", "By a fresh builder", "Superseded reports"],
            "rows": rows}


def report_file(state_path, ticket_id):
    """reports/<id>.md beside the state file, or None when the id is not a file name."""
    name = "%s.md" % ticket_id
    if not isinstance(ticket_id, str) or Path(name).name != name:
        return None
    return Path(state_path).resolve().parent / "reports" / name


def open_blockers(state, ticket):
    """Blocker ids that are not done. No blockers is an empty list."""
    bb = ticket.get("blocked_by")
    if bb is None or bb == "":
        ids = []
    elif isinstance(bb, str):
        ids = [bb]
    elif isinstance(bb, list):
        ids = [b for b in bb if b != ""]
    else:
        raise ValueError("blocked_by must be an id or a list of ids")
    by_id = {}
    for other in state.get("tickets") or []:
        if isinstance(other, dict):
            by_id[other.get("id")] = other.get("state")
    return [b for b in ids if by_id.get(b) != "done"]


def guard_why(guard, state, ticket, state_path):
    """Why a chart guard fails, for the checks this command can see. A guard it cannot see stays open."""
    # shortcut: a gate, a rung, or a usage limit is not checked here, name the event when the command grows one
    g = guard.lower() if isinstance(guard, str) else ""
    why = []
    if "report" in g and "exist" in g:
        path = report_file(state_path, ticket.get("id"))
        if path is None or not path.is_file():
            why.append("there is no report")
    if "blocker" in g and "done" in g:
        pending = open_blockers(state, ticket)
        if len(pending) == 1:
            why.append("blocker %s is not done" % pending[0])
        elif pending:
            why.append("blockers %s are not done" % ", ".join(str(b) for b in pending))
    return why


def move_label(move):
    target, desc = move.get("target"), move.get("description")
    if desc:
        return "%s (%s)" % (target, desc)
    return str(target)


def move_refusal(chart, state, ticket, state_path, new):
    """One sentence, or None when the chart allows the move. The same state is not a move."""
    # shortcut: a same-state write is not checked against a self-loop guard, name the event when the command grows one
    current = ticket.get("state")
    if new == current:
        return None
    states = chart.get("states") if isinstance(chart.get("states"), dict) else {}
    if new not in states:
        return None  # page.build names a value the chart does not have
    on = (states.get(current) or {}).get("on") or {}
    moves = [m for m in on.values() if isinstance(m, dict)] if isinstance(on, dict) else []
    open_moves, hit_why, saw = [], [], False
    for move in moves:
        why = guard_why(move.get("guard"), state, ticket, state_path)
        if not why:
            open_moves.append(move)
        if move.get("target") == new:
            saw = True
            if why:
                hit_why.extend(why)
            else:
                return None
    named = "; ".join(move_label(m) for m in open_moves) or "none"
    if saw:
        because = ", and ".join(dict.fromkeys(hit_why))
        return "%s cannot move from %s to %s because %s, and the allowed moves are %s." % (ticket.get("id"), current, new, because, named)
    return "%s cannot move from %s to %s, and the allowed moves are %s." % (ticket.get("id"), current, new, named)


def override_line(ticket_id, old, new, reason):
    """The Tower line for an override. It holds the move, the recommendation, the reason, and the risk."""
    reason = reason.strip()
    if reason[-1:] not in ".?!":
        reason += "."
    text = "Rule on %s. It moved from %s to %s. Keep this move. %s The chart does not allow it." % (ticket_id, old, new, reason)
    why = page.prose.problem(text, surface="tower")
    if why:
        raise ValueError(why)
    return text


def add_override(state, ticket_id, text):
    needs = as_list(state, "needs_you")
    if not any(isinstance(n, dict) and n.get("ticket") == ticket_id and n.get("text") == text for n in needs):
        needs.append({"ticket": ticket_id, "text": text})
    state["needs_you"] = needs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    z = sub.add_parser("size")
    z.add_argument("--worktree")
    z.add_argument("--state")
    z.add_argument("--id")
    z.add_argument("--out")
    sub.add_parser("picks").add_argument("--state", required=True)
    k = sub.add_parser("pick")
    k.add_argument("--rules", required=True)
    k.add_argument("--role", default="builder")
    k.add_argument("--model", required=True)
    k.add_argument("--effort", required=True)
    k.add_argument("--model-reason")
    k.add_argument("--doms-word", action="store_true")
    k.add_argument("--brief")
    w = sub.add_parser("worktrees")
    w.add_argument("--repo", required=True)
    w.add_argument("--into", required=True)
    w.add_argument("--protect", required=True, action="append")
    w.add_argument("--remove", action="store_true")
    r = sub.add_parser("report")
    r.add_argument("--file", required=True)
    r.add_argument("--rules", required=True)
    r.add_argument("--map")
    r.add_argument("--charts", help="the project repo whose charts cover the diff")
    r.add_argument("--diff")
    r.add_argument("--design", help="the design reviewer's verdict file; default: <run folder>/design/<ticket id>.txt")
    od = sub.add_parser("older")
    os_ = od.add_subparsers(dest="older_cmd", required=True)
    om = os_.add_parser("mark")
    om.add_argument("--check", required=True, help="ui-ux/check.py --json output")
    om.add_argument("--diff", required=True, help="the ticket's diff, or its git diff --name-only list")
    om.add_argument("--dir", required=True, help="<run folder>/older: the ledger and the ticket bodies")
    om.add_argument("--ticket", required=True, help="the ticket whose report this is")
    om.add_argument("--folder", default="", help="optional: refused unless it is the folder the check scanned, its project field")
    om.add_argument("--repo", required=True, help="the repo root (your worktree); an older path must be a file in it")
    om.add_argument("--base", help="ui-ux/check.py --json output on the integration branch, same pages: a fail that names no file is older when it fails there too (HQ #225)")
    om.add_argument("--report", help="your report file: the Feel and Older lines are written into it in place of any there (HQ #225)")
    os_.add_parser("list").add_argument("--dir", required=True)
    of = os_.add_parser("filed")
    of.add_argument("--dir", required=True)
    of.add_argument("--id", required=True)
    of.add_argument("--issue", required=True, help="the tracker's number or link, such as #57")
    mp = sub.add_parser("map")
    ms = mp.add_subparsers(dest="map_cmd", required=True)
    ms.add_parser("check").add_argument("--map", required=True)
    mn = ms.add_parser("maintain")
    mn.add_argument("--map", required=True)
    mn.add_argument("--was", required=True)
    mn.add_argument("--diff", required=True)
    mn.add_argument("--source", required=True)
    mn.add_argument("--live", required=True)
    mn.add_argument("--app", required=True)
    g = sub.add_parser("digest")
    g.add_argument("--dir", action="append", default=[])
    g.add_argument("--file", action="append", default=[])
    y = sub.add_parser("reviewers")
    y.add_argument("--dir", action="append", default=[])
    y.add_argument("--file", action="append", default=[])
    y.add_argument("--rules", required=True)
    for name in ("note", "ticket", "progress", "models", "check", "needs", "park", "unpark", "slot"):
        p = sub.add_parser(name)
        p.add_argument("--state", required=True)
        p.add_argument("--out")
    n = sub.choices["needs"]
    n.add_argument("--clear", action="store_true")
    n.add_argument("--call")
    n.add_argument("--text")
    n.add_argument("--recommendation")
    n.add_argument("--evidence")
    n.add_argument("--risk")
    n.add_argument("--still")
    n.add_argument("--link")
    n.add_argument("--reason")
    n.add_argument("--ticket")
    sub.choices["park"].add_argument("--item")
    sub.choices["park"].add_argument("--reason")
    sub.choices["unpark"].add_argument("--item")
    sl = sub.choices["slot"]
    sl.add_argument("--machine")
    sl.add_argument("--running", action="append")
    sl.add_argument("--waiting", action="append")
    sl.add_argument("--clear", action="store_true")
    q = sub.add_parser("queue")
    q.add_argument("action", choices=("request", "start", "finish"))
    q.add_argument("--state", required=True)
    q.add_argument("--out")
    q.add_argument("--machine")
    q.add_argument("--suite")
    q.add_argument("--into")
    q.add_argument("--at")
    q.add_argument("--machines")
    v = sub.add_parser("live")
    v.add_argument("--state", required=True)
    v.add_argument("--out")
    v.add_argument("--target")
    v.add_argument("--url")
    v.add_argument("--expect")
    v.add_argument("--at")
    v.add_argument("--waiting-on")
    v.add_argument("--since")
    v.add_argument("--still")
    v.add_argument("--link")
    sub.add_parser("catchup").add_argument("--state", required=True)
    gts = sub.add_parser("gates")
    gts.add_argument("--state", required=True)
    gts.add_argument("--out")
    gts.add_argument("--rules")
    gts.add_argument("--today")
    wk = sub.add_parser("walk")
    wk.add_argument("--state", required=True)
    wk.add_argument("--out")
    wk.add_argument("--result", required=True)
    wk.add_argument("--rules")
    wk.add_argument("--time")
    sub.choices["note"].add_argument("--text", required=True)
    sub.choices["note"].add_argument("--time")
    sub.choices["note"].add_argument("--updated")
    sub.choices["check"].add_argument("--at")
    sub.choices["check"].add_argument("--session")
    m = sub.choices["models"]
    m.add_argument("--card", required=True)
    m.add_argument("--today", required=True)
    m.add_argument("--ids", required=True)
    t = sub.choices["ticket"]
    t.add_argument("--id", required=True)
    t.add_argument("--state-value", required=True)
    t.add_argument("--owner")
    t.add_argument("--reason")
    t.add_argument("--override", action="store_true", help="do a refused move, record the reason, and add the ticket to Dom's list")
    t.add_argument("--mark", choices=page.MARKS + ("none",))
    t.add_argument("--model")
    t.add_argument("--effort")
    t.add_argument("--role")
    t.add_argument("--model-reason")
    t.add_argument("--doms-word", action="store_true")
    t.add_argument("--rules")
    t.add_argument("--handover", action="store_true")
    t.add_argument("--size-note")
    t.add_argument("--machine")
    t.add_argument("--tokens")
    t.add_argument("--session")
    t.add_argument("--fix-round", action="store_true")
    t.add_argument("--fresh-builder", action="store_true")
    t.add_argument("--supersede", action="store_true")
    sub.add_parser("numbers").add_argument("--state", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "size":
        try:
            if a.id and not a.state:
                raise ValueError("--id needs --state")
            path = transcript(a.worktree)
            sizes = session_size(path)
            if not a.state:
                print(size_line(sizes))
                return
            sp = Path(a.state)
            state = json.loads(sp.read_text(encoding="utf-8"))
            soft, hard = page.builder_limits(state)
            over = "hard" if sizes[0] > hard else "soft" if sizes[0] > soft else "ok"
            if a.id:  # HQ #23: record it for the Tower's ticket row
                found = [x for x in state.get("tickets") or [] if x.get("id") == a.id]
                if not found:
                    raise ValueError("no ticket with id %r" % a.id)
                found[0]["size"] = sizes[0]
                found[0].pop("size_note", None)  # a real number replaces the stand-in
                found[0]["size_peak"] = max(found[0].get("size_peak", 0), sizes[0])  # HQ #240: kept across handovers
                add_tokens(found[0], path.stem, sizes[1])  # the transcript's name is its session id
                write(state, sp, a.out)
            print(size_line(sizes, over))
        except (OSError, ValueError, AttributeError, KeyError, TypeError) as e:
            raise SystemExit("run.py: %s" % e)
        return
    if a.cmd == "pick":
        try:
            check_pick(routing(a.rules), a.role, a.model, a.effort, (a.model_reason or "").strip(), a.doms_word)
            if a.brief:
                check_brief(Path(a.brief).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise SystemExit("run.py: %s" % e)
        print("pick ok")
        return
    if a.cmd == "picks":
        try:
            tickets = json.loads(Path(a.state).read_text(encoding="utf-8")).get("tickets") or []
            rank = lambda x: MODELS.index(x["model"]) if x.get("model") in MODELS else len(MODELS)  # no model, or a hand-typed one, goes last
            rows = [[str(x.get("model") or "no model"), str(x.get("effort") or ""), str(x.get("id")),
                     str(x.get("model_reason") or ("marked %s" % x["mark"] if x.get("mark") else ""))] for x in sorted(tickets, key=rank)]
        except (OSError, ValueError, AttributeError, TypeError) as e:
            raise SystemExit("run.py: %s" % e)
        print(json.dumps({"kind": "table", "heads": ["Model", "Effort", "Ticket", "Why"], "rows": rows}, indent=2, ensure_ascii=False))
        return
    if a.cmd == "numbers":
        try:
            tickets = json.loads(Path(a.state).read_text(encoding="utf-8")).get("tickets") or []
            print(json.dumps(numbers_table(tickets), indent=2, ensure_ascii=False))
        except (OSError, ValueError, AttributeError, TypeError) as e:
            raise SystemExit("run.py: %s" % e)
        return
    if a.cmd == "digest":
        sys.stdout.reconfigure(errors="replace")
        if not a.dir and not a.file:
            raise SystemExit("run.py: digest needs --dir or --file")
        try:
            found = digest_files(a.dir, a.file)
        except OSError as e:
            raise SystemExit("run.py: %s" % e)
        shown = 0
        for path, size, lines in found:
            print("== %s" % path.name)
            for line in lines:
                print(line)
                shown += len(line.encode("utf-8")) + 1
        total = sum(size for _, size, _ in found)
        print("digest: %d reports, %d bytes in them, %d bytes shown, %d bytes left unread" % (len(found), total, shown, max(total - shown, 0)))
        return
    if a.cmd == "reviewers":
        if not a.dir and not a.file:
            raise SystemExit("run.py: reviewers needs --dir or --file")
        try:
            for line in reviewer_lines(a.dir, a.file, a.rules):
                print(line)
        except (OSError, ValueError) as e:
            raise SystemExit("run.py: %s" % e)
        return
    if a.cmd == "catchup":
        try:
            state = json.loads(Path(a.state).read_text(encoding="utf-8"))
            page.build(state)  # a bad state prints nothing
        except (OSError, ValueError, AttributeError, KeyError, TypeError) as e:
            raise SystemExit("run.py: %s" % e)
        sys.stdout.write(page.catchup_note(state))
        return
    if a.cmd == "map":
        try:
            if a.map_cmd == "check":
                msg = featuremap.check_text(Path(a.map).read_text(encoding="utf-8-sig"))
                if msg == "no map":
                    raise ValueError("no map")
                print(msg)
                return
            msg = featuremap.maintain(
                Path(a.map).read_text(encoding="utf-8-sig"), Path(a.was).read_text(encoding="utf-8-sig"),
                Path(a.diff).read_text(encoding="utf-8-sig"), Path(a.source).read_text(encoding="utf-8-sig"),
                Path(a.live).read_text(encoding="utf-8-sig"), a.app)
        except (OSError, ValueError) as e:
            raise SystemExit("run.py: %s" % e)
        print(msg)
        return
    if a.cmd == "older":
        try:
            if a.older_cmd == "filed":
                hit = older.filed(a.dir, a.id, a.issue)
                print("%s filed as %s" % (hit["id"], hit["issue"]))
                return
            if a.older_cmd == "list":
                rows = older.to_file(a.dir)
                for tid, title, f in rows:
                    print('%s: gh issue create --title "%s" --body-file "%s"' % (tid, title, f))
                if not rows:
                    print("nothing to file")
                return
            check = json.loads(Path(a.check).read_text(encoding="utf-8-sig"))
            changed = older.changed_files(Path(a.diff).read_text(encoding="utf-8-sig"))
            base = json.loads(Path(a.base).read_text(encoding="utf-8-sig")) if a.base else None
            feel, line, still, new = older.mark(check, changed, a.dir, a.ticket, a.folder, a.repo, base)
            if a.report:
                older.write_report(a.report, feel, line)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise SystemExit("run.py: %s" % e)
        print(feel)
        print(line)
        if still:
            print("still failing: %s" % ", ".join(still))
        for tid, title, f in new:
            print('new ticket %s: gh issue create --title "%s" --body-file "%s"' % (tid, title, f))
        return
    if a.cmd == "report":
        try:
            if a.map and not a.diff:
                raise ValueError("report takes --map and --diff together")
            if a.charts and not a.diff:
                raise ValueError("report takes --charts and --diff together")
            feature_map = Path(a.map).read_text(encoding="utf-8-sig") if a.map else None  # PowerShell's Out-File adds a BOM
            diff = Path(a.diff).read_text(encoding="utf-8-sig") if a.diff else None
            charts = None
            if a.charts:
                import chartline
                charts = chartline.load_charts(a.charts)
            registered, reg_problems, test_texts = None, [], None
            if a.charts and feature_map is not None:
                registered, reg_problems = featuremap.registered_charts(a.charts, charts)
                test_texts = featuremap.read_tests(a.charts)
            text = Path(a.file).read_text(encoding="utf-8-sig")
            verdict_file = Path(a.design) if a.design else None
            ticket = re.match(r"Ticket:\s*(\S+)", text)
            if verdict_file is None and ticket and re.fullmatch(r"[\w.#-]+", ticket.group(1)):
                # reports/t-24.md, or a report moved to reports/old/: look a few folders up for design/<ticket>.txt
                want = (ticket.group(1) + ".txt").lower()
                for up in Path(a.file).resolve().parents[1:4]:
                    named = [f for f in sorted((up / "design").glob("*.txt")) if f.name.lower() == want] \
                        if (up / "design").is_dir() else []
                    if named:
                        verdict_file = named[0]
                        break
            verdict = None
            if verdict_file:
                verdict = read_verdict(verdict_file.read_text(encoding="utf-8-sig"))
                brief_file = verdict_file.with_name(verdict_file.stem + ".brief.md")
                if not brief_file.is_file():
                    raise ValueError("the design verdict %s has no brief beside it: %s, as review.py --out wrote it"
                                     % (verdict_file, brief_file.name))
                verdict["brief"] = read_brief(brief_file.read_text(encoding="utf-8-sig"))
            problems = reg_problems + report_problems(
                text, Path(a.rules), feature_map, diff, charts, registered, test_texts, verdict)
        except (OSError, ValueError) as e:
            raise SystemExit("run.py: %s" % e)
        if problems:
            raise SystemExit("run.py: report refused: %s" % "; ".join(problems))
        print("report ok")
        return
    if a.cmd == "worktrees":
        sys.stdout.reconfigure(errors="replace")  # a path the console cannot print must not stop a clearing halfway
        try:
            failed = 0
            for path, why in worktree_plan(a.repo, a.into, a.protect):
                if why:
                    print("keep %s: %s" % (path, why))
                elif not a.remove:
                    print("remove %s: merged into %s" % (path, a.into))
                else:
                    gone = git(a.repo, "worktree", "remove", path)  # never --force: git's own check for changes stays on
                    failed += bool(gone.returncode)
                    print("failed %s: may be partly deleted, check by hand: %s" % (path, gone.stderr.strip()) if gone.returncode else "removed %s" % path)
        except (OSError, ValueError) as e:
            raise SystemExit("run.py: %s" % e)
        if failed:
            raise SystemExit("run.py: %d worktree(s) not removed" % failed)
        return
    sp = Path(a.state)
    try:
        state = json.loads(sp.read_text(encoding="utf-8"))
        msg, move = None, None
        if a.cmd == "note":
            text = a.text.strip()
            if not text:
                raise ValueError("note text is empty")
            why = page.prose.problem(text, surface="tower")
            if why:
                raise ValueError(why)
            if page.claims_live(text) and not page.fresh_pass(state):
                raise ValueError('cannot write "live" without a recorded check')
            for t in (a.time, a.updated):
                if t is not None and not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", t):
                    raise ValueError("time %r is not HH:MM (00:00 to 23:59)" % t)
            state.setdefault("log", []).append({"time": a.time or time.strftime("%H:%M"), "text": text})
            if a.updated:
                state.setdefault("run", {})["updated"] = a.updated
        elif a.cmd == "check":  # page.build checks the value, so a bad --at changes nothing
            state.setdefault("run", {})["checked"] = time.strftime("%Y-%m-%d %H:%M") if a.at is None else a.at
            # a builder sends its last message to the name in this file, so a bad name must change nothing (HQ #50)
            if a.session is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", a.session):
                raise ValueError("--session %r is not a session name like hq-4c: copy it from the first line of the session list" % a.session)
        elif a.cmd == "models":
            line = card_line(a.card, a.today, a.ids)
            if not line:
                print("model card ok")
                return
            if line in (state.get("needs_you") or []):  # a second check on the same day must not add it again
                print("already in needs_you: " + line)
                return
            state.setdefault("needs_you", []).append(line)
        elif a.cmd == "needs":
            msg = edit_needs(state, a)
        elif a.cmd == "park":
            msg = edit_park(state, a)
        elif a.cmd == "unpark":
            msg = edit_unpark(state, a)
        elif a.cmd == "slot":
            msg = edit_slot(state, a)
        elif a.cmd == "queue":
            msg = edit_queue(state, a)
        elif a.cmd == "live":
            msg = edit_live(state, a)
        elif a.cmd == "gates":
            msg = edit_gates(state, a, sp)
        elif a.cmd == "walk":
            msg = edit_walk(state, a, sp)
        elif a.cmd == "progress":
            pr = state.setdefault("progress", {})
            mine = sum(1 for x in state.get("tickets") or [] if x.get("state") == "done")
            if not isinstance(pr.get("base_done"), int):  # done before this run, kept so the first call never changes done
                pr["base_done"] = max(0, pr.get("done", 0) - mine)
            pr["done"] = pr["base_done"] + mine
            pr.setdefault("total", len(state.get("tickets") or []))
            label = (state.get("run") or {}).get("updated") or time.strftime("%H:%M")  # the check-in time
            if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", str(label)):
                raise ValueError("run.updated %r is not HH:MM (00:00 to 23:59)" % label)
            pr.setdefault("scope_history", []).append({"label": label, "done": pr["done"], "total": pr["total"]})
        else:
            found = [x for x in state.get("tickets") or [] if x.get("id") == a.id]
            if not found:
                raise ValueError("no ticket with id %r" % a.id)
            if a.override and not (a.reason or "").strip():
                raise ValueError("an override needs a reason")
            blocked = move_refusal(ticket_chart(), state, found[0], sp, a.state_value)
            if blocked and not a.override:
                raise ValueError(blocked)
            override_text = override_line(a.id, found[0].get("state"), a.state_value, a.reason) if blocked and a.override else None
            if a.state_value != "stuck":
                found[0].pop("reason", None)  # a reason belongs to stuck only
            found[0]["state"] = a.state_value
            for key in ("owner", "reason"):
                if getattr(a, key) is not None:
                    if key == "reason" and a.override and a.state_value != "stuck":
                        continue  # an override reason lives on Dom's list, not on a ticket that is not stuck
                    if key == "reason":
                        why = page.prose.problem(str(getattr(a, key)).strip(), surface="tower")
                        if why:
                            raise ValueError(why)
                    found[0][key] = getattr(a, key)
            if a.machine is not None:  # HQ #40: where a remote builder runs; "" brings it back to this machine
                found[0].pop("machine", None)
                if a.machine.strip():
                    found[0]["machine"] = a.machine.strip()
            ticket_counts(found[0], a)
            if a.supersede:
                move = supersede_move(found[0], sp, a.state_value)
            if a.handover:  # HQ #23: a fresh builder takes over, so the old window's size no longer holds
                found[0]["handovers"] = found[0].get("handovers", 0) + 1
                found[0].pop("size", None)
                found[0].pop("size_note", None)
            if a.size_note is not None:  # the stand-in where no token count can be read: time and tool uses
                found[0].pop("size", None)
                found[0].pop("size_note", None)
                if a.size_note.strip():
                    found[0]["size_note"] = a.size_note.strip()
            if a.mark:
                found[0].pop("mark", None)
                if a.mark != "none":
                    found[0]["mark"] = a.mark
            if a.mark == "hard" and a.model is None and found[0].get("model") and found[0].get("role") != "builder-hard":
                raise ValueError("ticket %r holds a pick on the %r row, so marking it hard needs a new pick: add --model and --effort" % (a.id, found[0].get("role")))
            if a.model is not None or a.effort is not None:
                if a.model is None or a.effort is None:
                    raise ValueError("a model pick needs both --model and --effort")
                hard = found[0].get("mark") == "hard"
                role, reason = a.role or ("builder-hard" if hard else "builder"), (a.model_reason or "").strip()
                if hard and role != "builder-hard":
                    raise ValueError("ticket %r is marked hard, so its pick uses the builder-hard row, not %r" % (a.id, role))
                # one copy of the table: the run's BUILD-RULES.md, beside the state unless --rules names another
                table = routing(a.rules or sp.with_name("BUILD-RULES.md"))
                check_pick(table, role, a.model, a.effort, reason, a.doms_word)
                old = found[0].get("model")
                # a move up to the row's floor model is the table's, not a step up (haiku to opus when a ticket is marked hard)
                if old in MODELS and MODELS.index(a.model) > MODELS.index(old) + 1 and a.model != table[role][0][0] and not a.doms_word:
                    raise ValueError("a step up the model ladder moves one rung at a time: %s to %s skips %s (or add --doms-word once Dom has given it)"
                                     % (old, a.model, ", ".join(MODELS[MODELS.index(old) + 1:MODELS.index(a.model)])))
                found[0].update(model=a.model, effort=a.effort, role=role)
                found[0].pop("model_reason", None)  # an old reason does not carry over to a new pick
                if reason:
                    why = page.prose.problem(reason, surface="tower")
                    if why:
                        raise ValueError(why)
                    found[0]["model_reason"] = reason
            elif a.role is not None or a.model_reason is not None or a.doms_word:
                raise ValueError("--role, --model-reason and --doms-word need --model and --effort")
            limit = page.wip_limits(state)
            if a.state_value == "building" and isinstance(limit, dict):
                model = found[0].get("model")
                if model not in MODELS:  # else a Fable ticket with no pick, or a hand-typed "Fable", would slip past its limit
                    raise ValueError("wip_limit has one limit per model, so a building ticket needs its model (%r is not one): add --model and --effort" % model)
                others = [x.get("id") for x in state["tickets"] if x is not found[0] and x.get("state") == "building" and x.get("model") == model]
                if model in limit and len(others) >= limit[model]:
                    raise ValueError("%s is at its limit: %d of %d building (%s). Move one out of building first"
                                     % (model, len(others), limit[model], ", ".join(map(str, others))))
            if override_text:
                add_override(state, a.id, override_text)
                msg = override_text
        if a.cmd == "check" and a.session is not None:  # before the state, so a failed write leaves the state as it was
            page.build(state)  # validates: a bad state must change nothing, coordinator.txt too
            tmp = sp.with_name("coordinator.txt.tmp")  # a builder that reads mid-write must never see half a name
            tmp.write_text(a.session + "\n", encoding="utf-8", newline="\n")
            os.replace(tmp, sp.with_name("coordinator.txt"))
        write(state, sp, a.out)  # validates first: a refused state moves nothing
        if move:  # after the state: a failed write leaves the report where it was, and the state names the move before the file moves
            move[1].parent.mkdir(parents=True, exist_ok=True)
            os.replace(move[0], move[1])
        if msg:
            print(msg)
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as e:
        raise SystemExit("run.py: %s" % e)


def write(state, sp, out):
    """Validate the state, then write it and its page (--out, else page.html beside it). A bad state changes nothing."""
    html = page.build(state)
    out = Path(out) if out else sp.with_name("page.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = sp.with_name(sp.name + ".tmp")  # state is the source of truth: write it before the page, atomically
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, sp)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)


if __name__ == "__main__":
    main()
