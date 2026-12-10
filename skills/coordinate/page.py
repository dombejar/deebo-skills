"""Page builder for the coordinator skill: run-state JSON in, one Artifact-ready HTML page out.

    python page.py build --state run-state.json --out page.html

The output follows the claude.ai Artifact page contract (no doctype/html/head/body; <title>, viewport meta,
<style>, then content). Same state gives byte-identical output: nothing here reads the clock.
All state text is untrusted and is escaped. See STATE.md for the input shape.
"""
import argparse
import datetime
import json
import re
import sys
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

sys.path.insert(0, str(Path(__file__).parent))  # so `python -I page.py` finds kit and prose
from kit import esc, render, rel_url, KitError, WHATIF_JS, ZOOM_HTML, _stage
import prose  # beside this file, so a remote copy of the scripts has the same check

PHASES = ["Spec", "Tickets", "Build", "Review", "Walk", "Merged"]
OLD_WALK = "Video"  # a live run may still hold this phases.current; it draws as Walk
GATES = {  # id -> (label, label anchor)
    "G1": ("spec approved?", "middle"),
    "G2": ("walk passes?", "end"),
    "G3": ("merge go?", "start"),
}


def house_chart(chart_id):
    """charts/<id>.chart.json from $CHARTS_HOME, $HQ_ROOT/charts, or a cwd walk-up to an HQ checkout.

    A copy beside this file is a last resort for a builder on another machine.
    """
    name = chart_id + ".chart.json"
    try:
        return hq_paths.charts_file(name)
    except hq_paths.HQPathError as err:
        beside = Path(__file__).resolve().with_name(name)
        if beside.is_file():
            return beside
        raise ValueError(str(err)) from None


def load_states(chart_id):
    """State ids of one house chart, in file order."""
    path = house_chart(chart_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise ValueError("house chart %s cannot be read" % chart_id) from None
    states = data.get("states") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("id") != chart_id or not isinstance(states, dict) or not states:
        raise ValueError("house chart %s has no states" % chart_id)
    return list(states)


# The ticket columns. The only list is house chart `ticket`.
# Loaded on first use so --help and commands that do not need the chart can run
# without HQ_ROOT. Importing this module does not walk from this file's path.
_STATES = None


def ticket_states():
    """State ids of house chart `ticket`, resolved via HQ_ROOT / CHARTS_HOME / cwd."""
    global _STATES
    if _STATES is None:
        _STATES = load_states("ticket")
    return _STATES


def reset_ticket_states():
    """Test helper: drop the cached chart so the next call resolves again."""
    global _STATES
    _STATES = None


def column_title(state_id):
    """The board heading: the state id, with spaces for underscores and a capital first letter."""
    text = state_id.replace("_", " ")
    return text[:1].upper() + text[1:]


def state_word(state_id):
    """The short word under a stop on the roadmap."""
    if state_id == "review":
        return "in review"  # the id alone would read as the column, and the map has no room for the chart's words label
    return state_id.replace("_", " ")


def board_columns(tickets):
    """One column per state in the ticket chart. The stuck column shows only when a ticket is stuck."""
    stuck_here = any(t.get("state") == "stuck" for t in tickets)
    cols = []
    for sid in ticket_states():
        if sid == "stuck" and not stuck_here:
            continue
        cols.append((sid, column_title(sid)))
    return cols


CSS = (Path(__file__).with_name("style.css")).read_text(encoding="utf-8")
MAX_SPUR = 5
MAX_LANES = 4  # more builders than this: builders with only done work share one Done line (HQ #22)
DONE_ROW = 6  # stops per row on the Done line before it wraps
MAX_DONE = 10  # Done stops drawn; the rest show as "+n more" (the label still names them all)
STALE_MIN = 150  # the cadence is a republish every 2 hours; past 2.5 hours with no check, the page says so
# Age of the coordinator's last check (HQ #36). The page never reads the clock, so the phone works out the age.
# shortcut: the age assumes the phone and the coordinator share a time zone; store an offset in run.checked if Dom checks from another zone.
CHECK_JS = (
    "<script>(function(){var p=document.querySelector('.chk'),a=p&&p.querySelector('.chk-age');if(!a)return;"
    "var d=p.getAttribute('data-checked').split(/[-T:]/),m=Math.floor((Date.now()-new Date(+d[0],d[1]-1,+d[2],+d[3],+d[4]))/60000);"
    "if(!(m>=0))return;function u(n,w){return n+' '+w+(n==1?'':'s')}"
    "var t=m<60?u(m,'minute'):m<2880?u(Math.floor(m/60),'hour'):u(Math.floor(m/1440),'day');"
    "if(m>%d){p.classList.add('stale');a.textContent=' \\u00b7 '+t+' ago. That is too long: the run may have stopped. Send the coordinator any message to wake it.'}"
    "else a.textContent=' \\u00b7 '+t+' ago'})();</script>" % STALE_MIN
)
ARTIFACT_URL = re.compile(r"https://claude\.ai/(?:code/)?artifact/[^\s\"'<>]+")


MAX_EXTRA = 19  # letters H to Z follow the core's A to G
MODELS = ("haiku", "sonnet", "opus", "fable")  # lowest first. The one list: run.py reads it, and start-builder.ps1 checks through run.py pick
MARKS = ("small", "hard")
# whole-number counts on a ticket; HQ #23 size and handovers, HQ #240 the rest (peak size, tokens, fix rounds, superseded reports)
TICKET_COUNTS = ("size", "handovers", "size_peak", "tokens", "fix_rounds", "fix_rounds_fresh", "superseded")


def whole(n):
    """A whole number, 0 or more. True and False are not numbers here."""
    return isinstance(n, int) and not isinstance(n, bool) and n >= 0


def wip_limits(state):
    """wip_limit as None, one whole number, or {model: whole number} with every model it names and fable (1 when missing)."""
    lim = state.get("wip_limit")
    whole = lambda n: isinstance(n, int) and not isinstance(n, bool) and n >= 0
    if lim is None or whole(lim):
        return lim
    if not isinstance(lim, dict) or not all(k in MODELS and whole(n) for k, n in lim.items()):
        raise ValueError("wip_limit must be a whole number, or an object with a whole number for each of %s" % ", ".join(MODELS))
    return {m: lim.get(m, 1) for m in MODELS if m in lim or m == "fable"}  # Dom 11/11: one Fable session at a time


def builder_limits(state):
    """(soft, hard) token limits for one builder's window. HQ #23: 200,000 and 300,000 to start, set per run."""
    lim = state.get("builder_limits")
    if lim is None:
        return 200000, 300000
    whole = lambda n: isinstance(n, int) and not isinstance(n, bool) and n > 0
    if not isinstance(lim, dict) or set(lim) != {"soft", "hard"} or not all(whole(n) for n in lim.values()) or lim["soft"] > lim["hard"]:
        raise ValueError("builder_limits must be {\"soft\": n, \"hard\": n}: whole numbers above 0, soft no more than hard")
    return lim["soft"], lim["hard"]


def validate(state):
    if not isinstance(state, dict):
        raise ValueError("state must be a JSON object")
    for key in ("tickets", "log", "stills", "parked", "gates", "explainers"):
        if not all(isinstance(x, dict) for x in state.get(key) or []):
            raise ValueError("%s must be a list of objects" % key)
    extra = state.get("extra") or []
    if not isinstance(extra, list) or len(extra) > MAX_EXTRA or not all(isinstance(x, dict) and x.get("kind") for x in extra):
        raise ValueError("extra must be a list of up to %d objects, each with a kind (see STATE.md)" % MAX_EXTRA)
    for key in ("run", "phases", "progress"):
        if not isinstance(state.get(key) or {}, dict):
            raise ValueError("%s must be an object" % key)
    wip_limits(state)
    builder_limits(state)
    checked((state.get("run") or {}).get("checked"))
    pr = state.get("progress") or {}
    for p in [pr] + list(pr.get("scope_history") or []):
        for k in ("done", "total"):
            if not isinstance(p, dict) or not isinstance(p.get(k, 0), int):
                raise ValueError("progress done and total must be whole numbers")
    for t in state.get("tickets") or []:
        if t.get("state") not in ticket_states():
            raise ValueError("ticket %r has unknown state %r (use %s)" % (t.get("id"), t.get("state"), ", ".join(ticket_states())))
        if t.get("mark", "small") not in MARKS:
            raise ValueError("ticket %r has mark %r (use %s, or leave it out)" % (t.get("id"), t.get("mark"), ", ".join(MARKS)))
        for k in TICKET_COUNTS:
            if k in t and not whole(t[k]):
                raise ValueError("ticket %r has %s %r (use a whole number, 0 or more, or leave it out)" % (t.get("id"), k, t[k]))
        sessions = t.get("token_sessions", {})  # HQ #240: one builder session's total tokens per name
        if not isinstance(sessions, dict) or not all(isinstance(n, str) and whole(v) for n, v in sessions.items()):
            raise ValueError("ticket %r has token_sessions that is not {\"<session name>\": whole number, 0 or more}" % t.get("id"))
        for k in ("size_note", "machine"):
            if not isinstance(t.get(k, ""), str):
                raise ValueError("ticket %r has a %s that is not text" % (t.get("id"), k))
    for i, item in enumerate(state.get("needs_you") or []):
        if isinstance(item, dict) and any(k in item for k in KETCHUP_KEYS):
            try:
                check_need(item)
            except ValueError as e:
                raise ValueError("needs_you[%d]: %s" % (i, e)) from None
    ids = {t.get("id") for t in state.get("tickets") or []}
    for n, s in enumerate(state.get("stills") or []):
        if s.get("ticket") is not None and s["ticket"] not in ids:
            raise ValueError("stills[%d].ticket %r is not the id of any ticket in tickets" % (n, s["ticket"]))
    for i, x in enumerate(state.get("explainers") or []):
        if x.get("ticket") is not None and x["ticket"] not in ids:
            raise ValueError("explainers[%d].ticket %r is not the id of any ticket in tickets" % (i, x["ticket"]))
        if not ARTIFACT_URL.fullmatch(str(x.get("url") or "")):
            raise ValueError("explainers[%d].url must be a claude.ai artifact link (https://claude.ai/artifact/... or https://claude.ai/code/artifact/...)" % i)
    slots = state.get("slots") or []
    if not isinstance(slots, list) or not all(isinstance(x, dict) and x.get("machine") for x in slots):
        raise ValueError("slots must be a list of objects, each with a machine (see STATE.md)")
    for i, sl in enumerate(slots):
        for k in ("running", "waiting"):
            if not isinstance(sl.get(k) or [], list):
                raise ValueError("slots[%d].%s must be a list" % (i, k))
            for j, item in enumerate(sl.get(k) or []):
                check_suite(item, "slots[%d].%s[%d]" % (i, k, j), started=(k == "running"))
        if len(sl.get("running") or []) > 1:
            raise ValueError("slots[%d] (%s): running has %d suites; a machine runs one suite at a time (put the others in waiting)" % (i, sl["machine"], len(sl["running"])))
        fin = sl.get("finished")
        if fin is not None:
            if not isinstance(fin, list):
                raise ValueError("slots[%d].finished must be a list" % i)
            for j, item in enumerate(fin):
                check_finished(item, "slots[%d].finished[%d]" % (i, j))
    live = state.get("live")
    if live is not None and not isinstance(live, list):
        raise ValueError("live must be a list")
    for i, item in enumerate(live or []):
        check_live(item, "live[%d]" % i)
    guard_live_word(state)
    standing = state.get("standing")
    if standing is not None and not isinstance(standing, list):
        raise ValueError("standing must be a list")
    for i, item in enumerate(standing or []):
        check_standing(item, "standing[%d]" % i)
    check_charts(state)
    cur = (state.get("phases") or {}).get("current")
    if cur is not None and cur != OLD_WALK and cur not in PHASES:
        raise ValueError("phases.current %r is not one of %s" % (cur, ", ".join(PHASES)))


def panel(letter, title, meta, body, span="s12"):
    return (
        '<section class="pa %s" aria-label="%s"><div class="pa-h"><span class="pa-l" aria-hidden="true">%s</span>'
        '<h2 class="pa-t">%s</h2><span class="pa-m">%s</span></div><div class="pa-b">%s</div></section>'
        % (span, esc(title), letter, esc(title), esc(meta), body)
    )


# ---------- A: right now ----------
def checked(text):
    """run.checked ("YYYY-MM-DD HH:MM", the coordinator's last check) as a datetime, or None when it is left out."""
    if text is None:
        return None
    try:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", text):
            raise ValueError
        return datetime.datetime.strptime(text, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        raise ValueError("run.checked %r is not a real YYYY-MM-DD HH:MM (the coordinator's last check)" % (text,)) from None


# What may go in front of Dom (HQ #86). The short word is the command; the phrase is what the Tower shows.
REASONS = (
    ("merge", "merge or push to a shared branch"),
    ("money", "money"),
    ("messages", "messages to other people"),
    ("scope", "scope"),
    ("phi", "anything near the PHI wall"),
)
RECAP_WORDS = 100
KETCHUP_KEYS = ("call", "recommendation", "evidence", "risk", "still", "link", "reason")


def _text(item, key):
    v = item.get(key)
    if v is None or v == "":
        return ""
    if not isinstance(v, str):
        raise ValueError("%s must be text" % key)
    return v.strip()


def reason_phrase(text):
    """The plain-words reason, or a refusal that names the ones Dom rules on."""
    key = text.strip().lower() if isinstance(text, str) else ""
    for short, phrase in REASONS:
        if key == short or key == phrase.lower():
            return phrase
    raise ValueError("decide it yourself. Allowed reasons: %s" % "; ".join(phrase for _, phrase in REASONS))


def check_need(item):
    """A needs-you line Dom can answer from the Tower alone. Returns the object to store."""
    if not isinstance(item, dict):
        raise ValueError("a needs-you line must be an object")
    call = _text(item, "call")
    if not call:
        raise ValueError("a needs-you line opens with what waits (--call)")
    recommendation = _text(item, "recommendation")
    if not recommendation:
        raise ValueError("a needs-you line needs a recommendation (--recommendation), so Dom can answer in one word")
    evidence, risk = _text(item, "evidence"), _text(item, "risk")
    if not evidence:
        raise ValueError("a needs-you line needs the evidence (--evidence)")
    if not risk:
        raise ValueError("a needs-you line needs the risk (--risk)")
    words = len(" ".join((call, recommendation, evidence, risk)).split())
    if words > RECAP_WORDS:
        raise ValueError("the recap is %d words; keep it to about %d words" % (words, RECAP_WORDS))
    still, link = _text(item, "still"), _text(item, "link")
    if not still and not link:
        raise ValueError("a needs-you line needs a still or a link")
    if link and not re.fullmatch(r"https?://\S+", link):
        raise ValueError("a link starts with http:// or https://")
    # after the 100-word cap, so a recap over that cap still reports the cap
    for part in (call, recommendation, evidence, risk):
        why = prose.problem(part, surface="tower")
        if why:
            raise ValueError(why)
    out = {"call": call, "recommendation": recommendation, "evidence": evidence, "risk": risk, "reason": reason_phrase(item.get("reason"))}
    if still:
        out["still"] = rel_url(still, "still")
    if link:
        out["link"] = link
    if _text(item, "ticket"):
        out["ticket"] = _text(item, "ticket")
    return out


def needs_line(item):
    """The command's sentence for a ketchup line. It opens with what waits. The page draws a still as a picture."""
    parts = [item.get("call") or ""]
    for label, key in (("Recommendation", "recommendation"), ("Evidence", "evidence"), ("Risk", "risk"),
                       ("Still", "still"), ("Link", "link"), ("Reason", "reason")):
        if item.get(key):
            parts.append("%s: %s" % (label, item[key]))
    return " ".join(p for p in parts if p)


def needs_body(n):
    """HTML for one needs-you line. A ketchup still is a picture Dom can open; a link is a link."""
    if isinstance(n, dict) and n.get("call"):
        bits = [esc(n["call"])]
        for label, key in (("Recommendation", "recommendation"), ("Evidence", "evidence"), ("Risk", "risk")):
            if n.get(key):
                bits.append(esc("%s: %s" % (label, n[key])))
        if n.get("still"):
            bits.append(_stage(rel_url(n["still"], "needs_you.still"), n.get("call") or "Still"))
        if n.get("link"):
            bits.append('Link: <a href="%s" target="_blank" rel="noopener">%s</a>' % (esc(n["link"]), esc(n["link"])))
        if n.get("reason"):
            bits.append(esc("Reason: %s" % n["reason"]))
        return n.get("ticket"), " ".join(bits)
    if isinstance(n, dict):
        return n.get("ticket"), esc(n.get("text", ""))
    return None, esc(n)


# "not live" is a recorded miss. The bare word "live" is a claim that a check passed.
_NOT_LIVE = re.compile(r"(?i)\b(?:not(?:\s+yet)?|never|no|isn['\u2019]t|isnt|aren['\u2019]t|arent)\s+live\b")
_LIVE_WORD = re.compile(r"(?i)\blive\b")


def claims_live(text):
    """True when text says something is live. A 'not live' is not that claim."""
    if not isinstance(text, str):
        return False
    return _LIVE_WORD.search(_NOT_LIVE.sub(" ", text)) is not None


def newest_live(state):
    """The newest recorded check for each target, in the order the targets first appeared."""
    rows = state.get("live") or []
    if not isinstance(rows, list):
        return []
    order, by = [], {}
    for item in rows:
        if not isinstance(item, dict):
            continue
        key = str(item.get("target") or "").strip()
        if not key:
            continue
        if key not in by:
            order.append(key)
        by[key] = item
    return [by[k] for k in order]


def shown_result(item, now):
    """What the Tower says. A pass older than the 2.5 hour line, measured from run.checked, is stale."""
    result = item.get("result")
    if result == "live" and now is not None:
        at = datetime.datetime.strptime(item["at"], "%Y-%m-%d %H:%M")
        if (now - at).total_seconds() > STALE_MIN * 60:
            return "stale"
    return result


def fresh_pass(state):
    """A recorded pass that run.checked does not make stale. No run.checked: the page has no clock, so the record stands."""
    now = checked((state.get("run") or {}).get("checked"))
    return any(shown_result(item, now) == "live" for item in newest_live(state))


def coordinator_only(source):
    """True when the coordinator is the only source. Dom, or the decision log, is a ruling."""
    text = source.strip().casefold().rstrip(".")
    if re.search(r"\bdom\b", text) or "decision log" in text:
        return False
    return re.search(r"\bcoordinator\b", text) is not None


def check_standing(item, where, today=None):
    """A standing gate names what it is, that Dom ruled it, the date, and the source. today refuses a future date."""
    if not isinstance(item, dict):
        raise ValueError("%s must be an object" % where)
    gate, by, when, source = item.get("gate"), item.get("by"), item.get("date"), item.get("source")
    if not isinstance(gate, str) or not gate.strip():
        raise ValueError("%s needs a gate" % where)
    gate = gate.strip()
    if "?" in gate:
        raise ValueError("%s is a question, not a gate" % where)
    if re.fullmatch(r"(?i)yes\.?|no\.?", gate):
        raise ValueError("%s: a yes or no is not a gate" % where)
    if not isinstance(by, str) or by.strip() != "Dom":
        raise ValueError("%s has no ruling from Dom" % where)
    if not isinstance(when, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when.strip()):
        raise ValueError("%s date %r is not YYYY-MM-DD" % (where, when))
    when = when.strip()
    try:
        day = datetime.date.fromisoformat(when)
    except ValueError:
        raise ValueError("%s date %r is not a real date" % (where, when)) from None
    if today is not None and day > today:
        raise ValueError("%s date %s is in the future" % (where, when))
    if not isinstance(source, str) or not source.strip():
        raise ValueError("%s needs a source" % where)
    source = source.strip()
    if re.fullmatch(r"(?i)yes\.?|no\.?", source):
        raise ValueError("%s: a yes or no is not a ruling" % where)
    if coordinator_only(source):
        raise ValueError("%s: the only source is the coordinator" % where)
    for text in (gate, source):
        why = prose.problem(text, surface="tower")
        if why:
            raise ValueError("%s: %s" % (where, why))


def check_live(item, where):
    """One recorded page check. A bad record fails the build and names the field."""
    if not isinstance(item, dict):
        raise ValueError("%s must be an object" % where)
    target = _text(item, "target")
    if not target or any(c in target for c in "\n\r"):
        raise ValueError("%s needs a target" % where)
    url = _text(item, "url")
    host = url.split("/", 3)[2] if url.startswith(("http://", "https://")) and url.count("/") >= 2 else ""
    if not re.fullmatch(r"https?://\S+", url) or not host or "@" in host:
        raise ValueError("%s url must be http:// or https://, with no name or password" % where)
    if not _text(item, "expect"):
        raise ValueError("%s needs the expected text" % where)
    clock_time(item.get("at"), where + " at")
    result = item.get("result")
    if result not in ("live", "not live"):
        raise ValueError("%s result must be live or not live" % where)
    status = _text(item, "status")
    if not status:
        raise ValueError("%s needs a status" % where)
    if result == "live" and not re.fullmatch(r"2\d\d", status):
        raise ValueError("%s says live, but the status is not a 2xx code" % where)
    who, since = _text(item, "waiting_on"), item.get("since")
    if who and not since:
        raise ValueError("%s waiting on someone needs since when" % where)
    if since not in (None, "") and not who:
        raise ValueError("%s since needs who it waits on" % where)
    if who:
        if any(c in who for c in "\n\r"):
            raise ValueError("%s waiting on someone needs a name" % where)
        clock_time(since, where + " since")
    if _text(item, "still"):
        rel_url(item.get("still"), where + " still")
    link = _text(item, "link")
    if link and not re.fullmatch(r"https?://\S+", link):
        raise ValueError("%s link starts with http:// or https://" % where)


def live_claim_texts(state):
    """Current status text. The log is history, so an old line that said live can stay."""
    found = []
    if isinstance(state.get("right_now"), str):
        found.append(state["right_now"])
    for item in state.get("needs_you") or []:
        if isinstance(item, str):
            found.append(item)
        elif isinstance(item, dict):
            for key in ("text", "call", "recommendation", "evidence", "risk"):
                if isinstance(item.get(key), str):
                    found.append(item[key])
    for item in state.get("parked") or []:
        if isinstance(item, dict):
            for key in ("item", "reason"):
                if isinstance(item.get(key), str):
                    found.append(item[key])
    for ticket in state.get("tickets") or []:
        if isinstance(ticket, dict) and isinstance(ticket.get("reason"), str):
            found.append(ticket["reason"])
    return found


def guard_live_word(state):
    if fresh_pass(state):
        return
    for text in live_claim_texts(state):
        if claims_live(text):
            raise ValueError('cannot write "live" without a recorded check')


def soften_claim(text):
    """A claim that something is live becomes 'not live'. A 'not live' stays as it is."""
    if not isinstance(text, str) or not claims_live(text):
        return text
    kept = []

    def hold(match):
        kept.append(match.group(0))
        return "\x00%d\x00" % (len(kept) - 1)

    masked = _LIVE_WORD.sub("not live", _NOT_LIVE.sub(hold, text))
    for i, orig in enumerate(kept):
        masked = masked.replace("\x00%d\x00" % i, orig)
    return masked


def release_live_claims(state):
    """No fresh pass remains. Current text that said live is updated so a miss can be saved."""
    if fresh_pass(state):
        return
    if isinstance(state.get("right_now"), str):
        state["right_now"] = soften_claim(state["right_now"])
    needs = state.get("needs_you")
    if isinstance(needs, list):
        for i, item in enumerate(needs):
            if isinstance(item, str):
                needs[i] = soften_claim(item)
            elif isinstance(item, dict):
                for key in ("text", "call", "recommendation", "evidence", "risk"):
                    if isinstance(item.get(key), str):
                        item[key] = soften_claim(item[key])
    for item in state.get("parked") or []:
        if isinstance(item, dict):
            for key in ("item", "reason"):
                if isinstance(item.get(key), str):
                    item[key] = soften_claim(item[key])
    for ticket in state.get("tickets") or []:
        if isinstance(ticket, dict) and isinstance(ticket.get("reason"), str):
            ticket["reason"] = soften_claim(ticket["reason"])


def outside_waits(items):
    return [it for it in items if str(it.get("waiting_on") or "").strip()]


def wait_sentence(item):
    """Who it waits on, and since when. A still or a link is in the sentence when the record has one."""
    bits = ["Waiting on %s since %s." % (str(item.get("waiting_on")).strip(), str(item.get("since")).strip())]
    if item.get("still"):
        bits.append("Still: %s." % item["still"])
    if item.get("link"):
        bits.append("Link: %s." % item["link"])
    return " ".join(bits)


def check_sentences(item, now):
    """Short sentences for one target: the result, the time, and the page."""
    shown = shown_result(item, now)
    target, at = str(item.get("target")).strip(), str(item.get("at"))
    url = str(item.get("url") or "")
    if shown == "stale":
        lead, rest = "%s: stale." % target, "Checked %s. The pass is too old." % at
    elif shown == "live":
        lead, rest = "%s: live." % target, "Checked %s." % at
    else:
        lead, rest = "%s: not live." % target, "Status %s. Checked %s." % (item.get("status"), at)
    pagebit = "Page %s." % url if url else ""
    return shown, lead, rest, pagebit


def attached_stills(state, items):
    """Stills on a waiting item. The note lists them before the recap."""
    found = []
    for n in state.get("needs_you") or []:
        if isinstance(n, dict) and n.get("still") and n["still"] not in found:
            found.append(n["still"])
    for it in items:
        if it.get("still") and it["still"] not in found:
            found.append(it["still"])
    return found


def recap_lines(state):
    """Newest log lines that fit in about 100 words. A line that does not fit is left out, not cut."""
    out, n = [], 0
    for entry in reversed(state.get("log") or []):
        text = entry.get("text") if isinstance(entry, dict) else ""
        if not isinstance(text, str) or not text.strip():
            continue
        piece = text.split()
        if n + len(piece) > RECAP_WORDS:
            break
        out.append(text.strip())
        n += len(piece)
    return out


def catchup_note(state):
    """The 2-hour note. It opens with what waits, then stills, then a recap under about 100 words."""
    items = newest_live(state)
    now = checked((state.get("run") or {}).get("checked"))
    needs = state.get("needs_you") or []
    outside = outside_waits(items)
    lines = []
    if not needs and not outside:
        lines.append("Nothing waits on you.")
    else:
        for n in needs:
            if isinstance(n, dict) and n.get("call"):
                lines.append(needs_line(n))
            elif isinstance(n, dict):
                lines.append(str(n.get("text") or ""))
            else:
                lines.append(str(n))
        for it in outside:
            lines.append(wait_sentence(it))
    url = str((state.get("run") or {}).get("url") or "").strip()
    if url:
        lines.append("Tower updated: %s" % url)
    for path in attached_stills(state, items):
        lines.append("Still: %s" % path)
    recap = recap_lines(state)
    if recap:
        lines.append("Recap:")
        lines.extend(recap)
    if items:
        lines.append("Is it live:")
        for it in items:
            _, lead, rest, pagebit = check_sentences(it, now)
            bits = [p for p in (lead, rest, pagebit) if p]
            if it.get("link"):
                bits.append("Link: %s." % it["link"])
            lines.append(" ".join(bits))
    return "\n".join(lines) + "\n"


def wait_html(item):
    bits = [esc("Waiting on %s since %s." % (str(item.get("waiting_on")).strip(), str(item.get("since")).strip()))]
    if item.get("still"):
        bits.append(_stage(rel_url(item["still"], "live.still"), str(item.get("waiting_on") or "Still")))
    if item.get("link"):
        bits.append('Link: <a href="%s" target="_blank" rel="noopener">%s</a>' % (esc(item["link"]), esc(item["link"])))
    return " ".join(bits)


def sec_standing(state):
    """Gates in force, inside Right now. No rows: nothing, same as an empty machine list."""
    rows = state.get("standing") or []
    if not rows:
        return ""
    b = '<p class="lab slots-h">Gates in force</p><ul class="live">'
    for it in rows:
        b += "<li><b>%s</b>. %s, %s.</li>" % (esc(it["gate"]), esc(it["by"]), esc(it["date"]))
    return b + "</ul>"


def sec_live(state):
    """The live panel inside Right now. No checks: nothing, same as an empty machine list."""
    rows = state.get("live") or []
    if not rows:
        return ""
    items = newest_live(state)
    if not items:
        return ""
    now = checked((state.get("run") or {}).get("checked"))
    needs = state.get("needs_you") or []
    outside = outside_waits(items)
    b = '<p class="lab slots-h">Is it live</p>'
    if not needs and not outside:
        b += '<p class="live-open">Nothing waits on you.</p>'
    b += '<ul class="live">'
    for it in outside:
        b += '<li class="bad">%s</li>' % wait_html(it)
    for it in items:
        shown, _, rest, pagebit = check_sentences(it, now)
        body = " ".join(p for p in (rest, pagebit) if p)
        link = ""
        if it.get("link"):
            link = ' Link: <a href="%s" target="_blank" rel="noopener">%s</a>' % (esc(it["link"]), esc(it["link"]))
        # the target is the bold name; the result word follows the colon, so a stale pass does not read as live
        b += '<li%s><b>%s</b>: %s %s%s</li>' % (
            ' class="bad"' if shown != "live" else "", esc(it.get("target")), esc(shown + "."), esc(body), link)
    b += "</ul>"
    for path in attached_stills(state, items):
        b += _stage(rel_url(path, "live.still"), "Still")
    for line in recap_lines(state):
        b += '<p class="recap">%s</p>' % esc(line)
    return b


def clock_time(text, where):
    """A recorded time, YYYY-MM-DD HH:MM, or a refusal that names the field."""
    try:
        if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", text):
            raise ValueError
        datetime.datetime.strptime(text, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        raise ValueError("%s %r is not a real YYYY-MM-DD HH:MM" % (where, text)) from None


def _suite_into(item, where):
    into = item.get("into", "trial")
    if into not in ("main", "trial"):
        raise ValueError("%s into %r is not main or trial" % (where, into))


def check_suite(item, where, started):
    """A slot line is a suite name, or a suite object from the queue. A running object has its start time."""
    if isinstance(item, str):
        if not item.strip():
            raise ValueError("%s is empty" % where)
        return
    if not isinstance(item, dict):
        raise ValueError("%s must be a suite name or a suite object" % where)
    name = item.get("suite")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("%s needs a suite name" % where)
    _suite_into(item, where)
    if started:
        clock_time(item.get("started"), where + " started")
    elif "started" in item:
        clock_time(item.get("started"), where + " started")
    if started and "asked" in item:
        clock_time(item.get("asked"), where + " asked")
    if not started:
        clock_time(item.get("asked"), where + " asked")


def check_finished(item, where):
    """A finished suite keeps its name and the time it ended."""
    if not isinstance(item, dict):
        raise ValueError("%s must be a suite object" % where)
    name = item.get("suite")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("%s needs a suite name" % where)
    _suite_into(item, where)
    clock_time(item.get("finished"), where + " finished")
    if "started" in item:
        clock_time(item.get("started"), where + " started")
    if "asked" in item:
        clock_time(item.get("asked"), where + " asked")


def suite_label(item):
    """What the machine panel shows for one suite. A plain name stays as it is."""
    if not isinstance(item, dict):
        return str(item)
    parts = [str(item.get("suite") or "").strip()]
    if item.get("into") == "main":
        parts.append("merge into main")
    if item.get("started"):
        parts.append("started " + str(item["started"]))
    elif item.get("asked"):
        parts.append("asked " + str(item["asked"]))
    return ", ".join(p for p in parts if p)


def sec_now(state):
    items = [needs_body(n) for n in state.get("needs_you") or []]
    b = '<p class="lab">Status</p><p class="now">%s</p>' % esc(state.get("right_now", ""))
    at = checked((state.get("run") or {}).get("checked"))
    if at:  # first in the panel, so a stale page reads as stale on a phone
        b = '<p class="chk" data-checked="%s">Coordinator last checked: <b>%s %d %s, %s</b><span class="chk-age"></span></p>' % (
            at.strftime("%Y-%m-%dT%H:%M"), at.strftime("%a"), at.day, at.strftime("%b"), at.strftime("%H:%M")) + b
    if items:
        b += '<div class="pill" role="status"><span class="sq" aria-hidden="true"></span><b>Needs you: %d</b></div><ul class="needs">' % len(items)
        for tid, html in items:
            b += "<li>%s%s</li>" % ('<span class="tid">%s</span> ' % esc(tid) if tid else "", html)
        b += "</ul>"
    b += sec_live(state)
    b += sec_standing(state)
    slots = state.get("slots") or []
    if slots:
        b += '<p class="lab slots-h">Test machines (one suite at a time)</p><table class="slots"><tr><th>Machine</th><th>Running now</th><th>Waiting</th></tr>'
        for sl in slots:
            run, wait = sl.get("running") or [], sl.get("waiting") or []
            sep = "; " if any(isinstance(w, dict) for w in wait) else ", "
            b += "<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>" % (
                esc(sl["machine"]), esc(suite_label(run[0])) if run else "Idle",
                esc(sep.join(suite_label(w) for w in wait)) if wait else "None")
        b += "</table>"
    return panel("A", "Right now", "updated " + str((state.get("run") or {}).get("updated", "")), b)


# ---------- B: run roadmap (transit map in A's lines and colours) ----------
def builders(tickets):
    seen = []
    for t in tickets:
        o = t.get("owner")
        if o and o not in seen:
            seen.append(o)
    return seen


def sec_roadmap(state):
    tickets = state.get("tickets") or []
    cur = (state.get("phases") or {}).get("current")
    cur = "Walk" if cur == OLD_WALK else cur
    gate_status = {g.get("id"): g for g in state.get("gates") or []}
    lanes = builders(tickets)
    live = [o for o in lanes if any(t["state"] != "done" for t in tickets if t.get("owner") == o)]
    folded = [t for t in tickets if t.get("owner") and t["owner"] not in live] if len(lanes) > MAX_LANES and len(live) < len(lanes) else []
    n_folded = len(lanes) - len(live) if folded else 0
    lanes = live if folded else lanes  # live lanes stay on top; the Done line goes under them
    hue = (lambda i: (0, 1, 3, 4)[i % 4]) if folded else (lambda i: i % 5)  # grey (l2) is the Done line's, so live lines skip it
    unassigned = [t for t in tickets if not t.get("owner")]
    maxn = max([sum(1 for t in tickets if t.get("owner") == o) for o in lanes] or [1])
    lane_w = max(170, 80 * max(maxn, min(len(folded), DONE_ROW)) + 50)
    xs = [60, 190, 320]
    xs += [xs[2] + lane_w, xs[2] + lane_w + 130, xs[2] + lane_w + 260]
    width = xs[5] + 110
    my = 100
    lane_y = [170 + 78 * i for i in range(len(lanes))]
    per = (lane_w - 120) // 80 + 1  # Done stops per row: 80 px apart, like a builder line
    more_done = max(0, len(folded) - MAX_DONE)
    slots = min(len(folded), MAX_DONE) + (1 if more_done else 0)  # "+n more" takes the next stop's place
    done_y = [170 + 78 * len(lanes) + 36 * r for r in range(-(-slots // per))]
    spur_n = min(len(unassigned), MAX_SPUR)
    height = max(150, (lane_y[-1] + 62) if lanes else 0, (done_y[-1] + 36) if folded else 0, (140 + 36 * spur_n + 62) if unassigned else 0)
    d = []
    # lines first so the main line and stations sit on top
    if unassigned:
        d.append('<path class="spur" d="M%d %d V%d"/>' % (xs[1], my, 140 + 36 * max(spur_n - 1, 0)))
    for i, (o, y) in enumerate(zip(lanes, lane_y)):
        d.append('<path class="lane l%d" d="M%d %d L%d %d H%d L%d %d"/>' % (hue(i), xs[2], my, xs[2] + 30, y, xs[3] - 30, xs[3], my))
    if folded:  # one grey line; extra rows hang off it like a comb
        d.append('<path class="lane l2" d="M%d %d L%d %d H%d L%d %d%s%s"/>' % (
            xs[2], my, xs[2] + 30, done_y[0], xs[3] - 30, xs[3], my,
            " M%d %d V%d" % (xs[2] + 30, done_y[0], done_y[-1]) if len(done_y) > 1 else "",
            "".join(" M%d %d H%d" % (xs[2] + 30, y, xs[3] - 30) for y in done_y[1:])))
    d.append('<path class="main" d="M%d %d H%d"/>' % (xs[0], my, xs[5]))
    for i in (0, 1, 4, 5):
        d.append('<rect class="tick" x="%d" y="%d" width="6" height="18"/>' % (xs[i] - 3, my - 9))
    for i in (2, 3):  # handoffs: work changes hands
        d.append('<circle class="ix" cx="%d" cy="%d" r="10"/>' % (xs[i], my))
    for i, p in enumerate(PHASES):
        d.append('<text class="nm" x="%d" y="%d" text-anchor="middle">%d %s</text>' % (xs[i], my - 22, i + 1, p))
    # gate signals between stations
    gx = {"G1": (xs[0] + xs[1]) // 2, "G2": xs[4] + 50, "G3": xs[5] - 50}
    for gid, (label, anchor) in GATES.items():
        g = gate_status.get(gid) or {}
        ok = g.get("status") == "passed"
        x = gx[gid]
        lx = x + (4 if anchor == "end" else -4 if anchor == "start" else 0)
        text = str(g.get("label") or label)[:28]
        d.append('<line class="post" x1="%d" y1="%d" x2="%d" y2="%d"/>' % (x, my - 4, x, 26))
        d.append('<circle class="%s" cx="%d" cy="22" r="6"/>' % ("sig-ok" if ok else "sig-bad", x))
        d.append(
            '<text class="mu" x="%d" y="12" text-anchor="%s"><tspan class="%s b">%s</tspan> %s%s</text>'
            % (lx, anchor, "bl" if ok else "rd", gid, esc(text), " (passed)" if ok else "")
        )
    # unassigned tickets on a dotted spur at Tickets
    for k, t in enumerate(unassigned[:MAX_SPUR]):
        y = 140 + 36 * k
        d.append('<circle class="stop s-n" cx="%d" cy="%d" r="5.5"/>' % (xs[1], y))
        d.append(
            '<text x="%d" y="%d" text-anchor="end"><tspan class="b">%s</tspan> %s</text>'
            % (xs[1] - 12, y + 4, esc(str(t.get("id", ""))[:12]), state_word(t["state"]))
        )
    more = len(unassigned) - spur_n
    if more:
        d.append('<text class="mu" x="%d" y="%d" text-anchor="end">+%d more</text>' % (xs[1] - 12, 140 + 36 * spur_n + 4, more))
    if unassigned:
        d.append('<text class="mu" x="%d" y="%d" text-anchor="end">not assigned yet</text>' % (xs[1] - 12, 140 + 36 * spur_n + 4 + (18 if more else 0)))
    if cur:  # last, so it paints over the gate posts
        cx = xs[PHASES.index(cur)]
        d.append('<circle class="hering" cx="%d" cy="%d" r="17"/>' % (cx, my))
        d.append('<rect class="here" x="%d" y="28" width="86" height="18" rx="9"/>' % (cx - 43))
        d.append('<text class="hereT" x="%d" y="41" text-anchor="middle">you are here</text>' % cx)
        d.append('<path class="here" d="M%d 46 L%d 46 L%d 52 Z"/>' % (cx - 5, cx + 5, cx))
    # one branch line per builder
    for i, (o, y) in enumerate(zip(lanes, lane_y)):
        mine = [t for t in tickets if t.get("owner") == o]
        where = next((t["machine"] for t in reversed(mine) if t.get("machine")), "")  # HQ #40: a builder on another machine
        d.append('<text class="b" x="%d" y="%d">%s</text>' % (xs[2] + 38, y - 12, esc(o + (" · " + where if where else ""))))
        x0, x1 = xs[2] + 60, xs[3] - 60
        for k, t in enumerate(mine):
            x = (x0 + x1) // 2 if len(mine) == 1 else x0 + (x1 - x0) * k // (len(mine) - 1)
            st = t["state"]
            cls = "s-l%d" % hue(i)
            if st == "stuck":
                d.append('<circle class="ring" cx="%d" cy="%d" r="11"/>' % (x, y))
            d.append('<circle class="stop %s" cx="%d" cy="%d" r="6"/>' % (cls, x, y))
            if st == "done":
                d.append('<circle class="dn" cx="%d" cy="%d" r="3.5"/>' % (x, y))
            elif st == "building":
                d.append('<circle class="dot" cx="%d" cy="%d" r="2.5"/>' % (x, y))
            elif st == "review":
                d.append('<circle class="stop %s" cx="%d" cy="%d" r="2.5" style="stroke-width:1.5"/>' % (cls, x, y))
            d.append(
                '<text class="%s" x="%d" y="%d" text-anchor="middle"><tspan class="b">%s</tspan></text>'
                % ("rd" if st == "stuck" else "", x, y + 26, esc(str(t.get("id", ""))[:12]))
            )
            d.append('<text class="%s" x="%d" y="%d" text-anchor="middle">%s</text>' % ("rd" if st == "stuck" else "mu", x, y + 40, state_word(st)))
    if folded:  # done only, so no state word under each stop: the line's name says it
        # the name sits left of the comb, so it is not cramped under the last live line and a phone shows it
        d.append('<text class="b" x="%d" y="%d" text-anchor="end">Done: %d</text>' % (xs[2] + 18, done_y[0] + 4, len(folded)))
        d.append('<text class="mu" x="%d" y="%d" text-anchor="end">from %d builders</text>' % (xs[2] + 18, done_y[0] + 20, n_folded))
        x0, x1 = xs[2] + 70, xs[3] - 60  # 70: an id under the first stop clears the comb
        for k in range(slots):
            col, y = k % per, done_y[k // per]
            x = (x0 + x1) // 2 if per == 1 else x0 + (x1 - x0) * col // (per - 1)
            if k == MAX_DONE:
                d.append('<text class="mu" x="%d" y="%d" text-anchor="middle">+%d more</text>' % (x, y + 22, more_done))  # in the id row, off the line
                break
            d.append('<circle class="stop s-l2" cx="%d" cy="%d" r="6"/><circle class="dn" cx="%d" cy="%d" r="3.5"/>' % (x, y, x, y))
            d.append('<text x="%d" y="%d" text-anchor="middle">%s</text>' % (x, y + 22, esc(str(folded[k].get("id", ""))[:12])))
    summ = "Line map. Stations: %s." % ", ".join("%d %s" % (i + 1, p) for i, p in enumerate(PHASES))
    if cur:
        summ += " You are here: %s." % cur
    for g in GATES:
        gate = gate_status.get(g) or {}
        summ += " Gate %s %s." % (g, "passed" if gate.get("status") == "passed" else "open")
        if isinstance(gate.get("why"), str) and gate["why"].strip():  # run.py walk writes why G2 passed or failed (HQ #198)
            summ += " " + gate["why"].strip()
    for o in lanes:
        summ += " %s: %s." % (o, "; ".join("%s %s" % (t.get("id"), state_word(t["state"])) for t in tickets if t.get("owner") == o))
    if folded:
        summ += " Done line, %d builders: %s." % (n_folded, "; ".join("%s done" % t.get("id") for t in folded))
    if unassigned:
        summ += " Not assigned: %s." % ", ".join(str(t.get("id")) for t in unassigned)
    svg = '<svg class="fm" viewBox="0 0 %d %d" style="min-width:%dpx" role="img" aria-label="%s">%s</svg>' % (width, height, min(width, 760), esc(summ), "".join(d))
    leg = (
        '<div class="leg">'
        '<span><svg viewBox="0 0 26 14" aria-hidden="true"><line x1="1" y1="7" x2="25" y2="7" style="stroke:var(--blue);stroke-width:6"/></svg>Run phases</span>'
        '<span><svg viewBox="0 0 26 14" aria-hidden="true"><circle cx="13" cy="7" r="5" style="fill:var(--paper);stroke:var(--ink);stroke-width:2.5"/></svg>Handoff: work changes hands</span>'
        '<span><svg viewBox="0 0 26 14" aria-hidden="true"><circle cx="13" cy="7" r="5" style="fill:var(--red);stroke:var(--ink);stroke-width:1.2"/></svg>Signal: Dom checks</span>'
        '<span><svg viewBox="0 0 26 14" aria-hidden="true"><line x1="1" y1="4" x2="25" y2="4" style="stroke:var(--ink);stroke-width:3"/><line x1="1" y1="10" x2="25" y2="10" style="stroke:var(--blue);stroke-width:3"/></svg>One line per builder%s</span>'
        "%s"
        '<span><svg viewBox="0 0 26 14" aria-hidden="true"><circle cx="13" cy="7" r="5.5" style="fill:none;stroke:var(--red);stroke-width:2"/></svg>Stuck</span>'
        "</div>"
    ) % ((" at work", '<span><svg viewBox="0 0 26 14" aria-hidden="true"><line x1="1" y1="7" x2="25" y2="7" style="stroke:var(--muted);stroke-width:5"/></svg>Done work: one grey line</span>') if folded else ("", ""))
    here = "you are here: %d" % (PHASES.index(cur) + 1) if cur else ""
    top = ""
    if folded:  # the map scrolls sideways on a phone, so live work is also named in words above it
        mine = [t for t in tickets if t["state"] != "done" and (t.get("owner") or t["state"] == "stuck")]
        top = '<p class="wip" style="margin:0 0 10px">Live now: %s · %d done</p>' % ("; ".join(
            '<b%s>%s %s</b> (%s)' % (' style="color:var(--red)"' if t["state"] == "stuck" else "", esc(t.get("id", "")), state_word(t["state"]), esc(t.get("owner") or "not assigned")) for t in mine) or "none",
            sum(1 for t in tickets if t["state"] == "done"))
    return panel("B", "Run roadmap", here, '%s<div class="scroll">%s</div>%s' % (top, svg, leg))


# ---------- C: ticket board ----------
def card(t, limits):
    st = t["state"]
    cls = "card" + (" bad" if st == "stuck" else " good" if st == "done" else "")
    h = '<li class="%s"><span class="tid">%s</span> %s' % (cls, esc(t.get("id", "")), esc(t.get("title", "")))
    h += '<span class="who">%s%s</span>' % (esc(t["owner"]) if t.get("owner") else "not assigned", " on " + esc(t["machine"]) if t.get("machine") and t.get("owner") else "")
    if t.get("blocked_by"):
        bb = t["blocked_by"]
        h += '<span class="wait">waits on %s</span>' % esc(", ".join(str(x) for x in (bb if isinstance(bb, list) else [bb])))
    if t.get("model"):
        h += '<span class="who">Model: %s%s</span>' % (esc(t["model"]), ", %s effort" % esc(t["effort"]) if t.get("effort") else "")
        if t.get("model_reason"):
            h += '<span class="who">Why: %s</span>' % esc(t["model_reason"])
    k = "{:,}".format
    if "size" in t:  # HQ #23: the builder's window, so Dom sees it without the session list
        soft, hard = limits
        if t["size"] > hard:
            h += '<span class="why"><b>TOO BIG</b> Size: %s tokens, over the hard limit (%s)</span>' % (k(t["size"]), k(hard))
        else:
            h += '<span class="who">Size: %s tokens%s</span>' % (k(t["size"]), ", over the soft limit (%s)" % k(soft) if t["size"] > soft else "")
    elif t.get("size_note"):
        h += '<span class="who">Size: %s</span>' % esc(t["size_note"])
    if t.get("handovers"):
        h += '<span class="who">Handovers: %d%s</span>' % (t["handovers"], ". Too big: split it next time" if t["handovers"] >= 2 else "")
    if st == "stuck":
        h += '<span class="why"><b>STUCK</b> %s</span>' % esc(t.get("reason") or "no reason given")
    return h + "</li>"


def sec_board(state):
    tickets = state.get("tickets") or []
    limit, sizes = wip_limits(state), builder_limits(state)
    per_model = isinstance(limit, dict)
    building = [t for t in tickets if t["state"] == "building"]
    nb = len(building)
    tiers, over_tiers = "", []
    if per_model:  # the rows reuse .col-h, so the CSS and a whole-number page keep their bytes
        row = '<div class="col-h"><span%s>%s</span><span class="cnt%s">%s</span></div>'
        count = {m: sum(1 for t in building if t.get("model") == m) for m in MODELS}
        for m in MODELS:
            if m in limit:
                over = count[m] > limit[m]
                over_tiers += [m] if over else []
                # the word "over" too: red alone is not enough to see
                tiers += row % (' class="over"' if over else "", m, " over" if over else "", "%d / limit %d%s" % (count[m], limit[m], ", over" if over else ""))
            elif count[m]:
                tiers += row % ("", m, "", count[m])
        loose = nb - sum(count.values())
        tiers += row % ("", "no model", "", loose) if loose else ""
    cols = ""
    for key, name in board_columns(tickets):
        mine = [t for t in tickets if t["state"] == key]
        over = key == "building" and (bool(over_tiers) if per_model else limit is not None and len(mine) > limit)
        cnt = "%d / limit %s" % (len(mine), limit) if key == "building" and limit is not None and not per_model else str(len(mine))
        cols += '<div class="col%s"><div class="col-h"><span>%s</span><span class="cnt%s">%s</span></div>%s<ul class="cards">%s</ul></div>' % (
            " stuck" if key == "stuck" else "", name, " over" if over else "", esc(cnt), tiers if key == "building" else "",
            "".join(card(t, sizes) for t in mine) or '<li class="empty">none</li>',
        )
    wip = ""
    if per_model:
        wip = '<p class="wip%s">Work in progress: <b>%d</b> building%s</p>' % (
            " over" if over_tiers else "", nb, ". Over the limit: %s." % ", ".join(over_tiers) if over_tiers else ".")
    elif limit is not None:
        over = nb > limit
        wip = '<p class="wip%s">Work in progress: <b>%d of %s</b> building%s</p>' % (" over" if over else "", nb, esc(limit), ". Over the limit." if over else ".")
    return panel("C", "Tickets", "this run · %d" % len(tickets), '<div class="board">%s</div>%s' % (cols, wip))


# ---------- D: progress ----------
def waffle(done, total):
    unit = max(1, -(-total // 100))
    cells = max(1, -(-total // unit)) if total else 0
    on = min(cells, -(-done // unit))  # round up, so any done work shows
    cols, sz = 10, 18
    rows = -(-cells // cols) if cells else 1
    r = "".join(
        '<rect class="%s" x="%d" y="%d" width="%d" height="%d"/>' % ("on" if i < on else "off", (i % cols) * (sz + 3) + 1, (i // cols) * (sz + 3) + 1, sz, sz)
        for i in range(cells)
    )
    w, h = cols * (sz + 3) + 1, rows * (sz + 3) + 1
    note = '<p class="cap">1 square = %d tickets</p>' % unit if unit > 1 else ""
    return '<svg class="wf" viewBox="0 0 %d %d" style="width:%dpx;max-width:100%%;height:auto" role="img" aria-label="%d of %d done">%s</svg>%s' % (w, h, w, done, total, r, note)


def burnup(hist):
    W, H, L, R, T, B = 360, 190, 30, 12, 14, 30
    mx = max(max(p["total"], p["done"]) for p in hist) or 1
    n = len(hist)
    px = lambda i: L + (W - L - R) * (i / (n - 1) if n > 1 else 0.5)
    py = lambda v: T + (H - T - B) * (1 - v / mx)
    scope, line = [], []
    for i, p in enumerate(hist):
        scope.append(("L" if i else "M") + "%.1f %.1f" % ((px(i), py(hist[i - 1]["total"])) if i else (px(i), py(p["total"]))))
        scope.append("L%.1f %.1f" % (px(i), py(p["total"])))
        line.append("%.1f,%.1f" % (px(i), py(p["done"])))
    d = [
        '<line class="grid" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/><line class="grid" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' % (L, py(0), W - R, py(0), L, py(mx), W - R, py(mx)),
        '<text x="%d" y="%.1f" text-anchor="end">0</text><text x="%d" y="%.1f" text-anchor="end">%d</text>' % (L - 4, py(0) + 3, L - 4, py(mx) + 3, mx),
        '<path class="scope" d="%s"/>' % " ".join(scope),
        '<polyline class="doneL" points="%s"/>' % " ".join(line),
    ]
    for i, p in enumerate(hist):
        d.append('<circle class="doneD" cx="%.1f" cy="%.1f" r="3"/>' % (px(i), py(p["done"])))
        if n <= 6 or i in (0, n - 1):
            d.append('<text x="%.1f" y="%d" text-anchor="%s">%s</text>' % (px(i), H - 14, "start" if i == 0 and n > 1 else "end" if i == n - 1 and n > 1 else "middle", esc(p.get("label", ""))))
    d.append('<text class="lg" x="%d" y="%d">scope</text><text class="lgb" x="%d" y="%d">done</text>' % (L + 6, T + 8, L + 50, T + 8))
    last = hist[-1]
    return '<div class="scroll"><svg class="bu" viewBox="0 0 %d %d" style="min-width:260px" role="img" aria-label="Burnup: %d done of %d scope after %d updates">%s</svg></div>' % (W, H, last["done"], last["total"], n, "".join(d))


def sec_progress(state):
    pr = state.get("progress") or {}
    done, total = int(pr.get("done", 0)), int(pr.get("total", 0))
    hist = [dict(p, done=int(p.get("done", 0)), total=int(p.get("total", 0))) for p in pr.get("scope_history") or []] or [{"label": "now", "done": done, "total": total}]
    b = '<div class="prog"><p class="big">%d of %d <span>done, whole project</span></p>%s%s</div>' % (done, total, waffle(done, total), burnup(hist))
    return panel("D", "Progress", "whole project", b, "s5")


# ---------- E: screens, one card per ticket ----------
def still(n, s, k):
    img = rel_url(s.get("image"), "stills[%d].image" % n) if s.get("image") else ""
    cap = str(s.get("caption", ""))
    shot = _stage(img, cap or "Screenshot %d" % k) if img else "no image"
    return '<li><div class="shot">%s</div><p><span class="n">%d</span>%s</p></li>' % (shot, k, esc(cap))


def explainer(i, x):
    img = rel_url(x.get("image"), "explainers[%d].image" % i) if x.get("image") else ""
    title = str(x.get("title") or "Explainer")
    shot = _stage(img, title) if img else "no image"
    return '<li><div class="shot">%s</div><p><b class="xt">%s</b>%s<a class="xl" href="%s" target="_blank" rel="noopener" aria-label="Open explainer: %s">Open explainer</a></p></li>' % (
        shot, esc(title), '<span class="xs">%s</span>' % esc(x["line"]) if x.get("line") else "", esc(x["url"]), esc(title))


def sec_screens(state):
    stills = list(enumerate(state.get("stills") or []))  # run-wide index n is for error messages (from 0); cards count from 1
    expl = list(enumerate(state.get("explainers") or []))
    xs = lambda rows: '<ul class="story xp">%s</ul>' % "".join(explainer(i, x) for i, x in rows) if rows else ""
    groups = []
    for t in state.get("tickets") or []:
        mine = [x for x in stills if x[1].get("ticket") == t.get("id")]
        xmine = [x for x in expl if x[1].get("ticket") == t.get("id")]
        if mine or xmine:
            groups.append(('<span class="tid">%s</span> %s' % (esc(t.get("id", "")), esc(t.get("title", ""))), mine, xmine))
    loose = [x for x in stills if x[1].get("ticket") is None]  # no ticket named: kept, in a last card
    if loose:
        groups.append(("Other screens", loose, []))
    wide = [x for x in expl if x[1].get("ticket") is None]  # run-wide explainers sit at the top
    if not groups and not wide:
        return panel("E", "Screens", "none yet", '<p class="empty">No screenshots yet.</p>', "s7")
    b = '<div class="scr run"><h3 class="scr-t">Explainers for the whole run</h3>%s</div>' % xs(wide) if wide else ""
    b += "".join(
        '<div class="scr"><h3 class="scr-t">%s</h3>%s%s</div>' % (
            head, xs(xm), '<ol class="story">%s</ol>' % "".join(still(n, s, k) for k, (n, s) in enumerate(g, 1)) if g else "")
        for head, g, xm in groups
    )
    return panel("E", "Screens", "tap a picture for full size", b, "s7")


# ---------- F: log ----------
LOG_SHOWN = 8
def sec_log(state):
    rows = list(reversed(state.get("log") or []))  # input is oldest first
    table = lambda rs, first: '<table class="log"><thead><tr><th>Time</th><th>Entry</th></tr></thead><tbody>%s</tbody></table>' % "".join(
        '<tr><td%s>%s</td><td>%s</td></tr>' % (' class="new"' if first and i == 0 else "", esc(e.get("time", "")), esc(e.get("text", ""))) for i, e in enumerate(rs)
    )
    if not rows:
        b = '<p class="empty">No entries yet.</p>'
    else:
        b = table(rows[:LOG_SHOWN], True)
        if len(rows) > LOG_SHOWN:  # the state file keeps them all; the fold is plain HTML
            b += '<details class="older"><summary>Older entries (%d)</summary>%s</details>' % (len(rows) - LOG_SHOWN, table(rows[LOG_SHOWN:], False))
    return panel("F", "Tower log", "newest first", b, "s7")


# ---------- G: known limits + parked ----------
def sec_limits(state):
    lim, parked = state.get("limits") or [], state.get("parked") or []
    b = '<p class="sub">KNOWN LIMITS</p>'
    b += '<ul class="lim">%s</ul>' % "".join("<li>%s</li>" % esc(x) for x in lim) if lim else '<p class="empty">None listed.</p>'
    b += '<p class="sub">PARKED</p>'
    b += '<ul class="lim">%s</ul>' % "".join(
        '<li class="park">%s<span class="rs">Why: %s</span></li>' % (esc(p.get("item", "")), esc(p.get("reason", ""))) for p in parked
    ) if parked else '<p class="empty">Nothing parked.</p>'
    return panel("G", "Known limits", "rules + parked", b, "s5")


# ---------- Charts: always drawn, and it takes no letter (H to Z stay the kit panels) ----------
def check_charts(state):
    rows = state.get("charts")
    if rows is None:
        return
    if not isinstance(rows, list) or not all(isinstance(x, dict) for x in rows):
        raise ValueError("charts must be a list of objects")
    for i, row in enumerate(rows):
        if not isinstance(row.get("project"), str) or not row["project"].strip():
            raise ValueError("charts[%d] has no project" % i)
        if "none" in row:
            text = row["none"]
            if not isinstance(text, str) or not text.strip().casefold().startswith("none"):
                raise ValueError("charts[%d].none must be a written none" % i)
            continue
        tier = row.get("tier")
        if isinstance(tier, bool) or tier not in (0, 1, 2):
            raise ValueError("charts[%d].tier must be 0, 1 or 2" % i)
        if not isinstance(row.get("fresh"), bool):
            raise ValueError("charts[%d].fresh must be true or false" % i)
        if not isinstance(row.get("verified"), str) or not row["verified"].strip():
            raise ValueError("charts[%d] has no last verification" % i)
        findings = row.get("findings", [])
        if not isinstance(findings, list) or not all(isinstance(item, str) for item in findings):
            raise ValueError("charts[%d].findings must be a list of text" % i)
        for key in ("owner", "picture"):
            if key in row and not isinstance(row[key], str):
                raise ValueError("charts[%d].%s must be text" % (i, key))
        if "model" in row and not isinstance(row["model"], bool):
            raise ValueError("charts[%d].model must be true or false" % i)


def _chart_block(row):
    """One project, as short lines. The picture path is text."""
    bits = ["<p><b>%s</b></p>" % esc(row.get("project", ""))]
    if row.get("owner"):
        bits.append("<p>%s</p>" % esc(row["owner"]))
    if "none" in row:
        bits.append("<p>%s</p>" % esc(row["none"]))
        return "<li>%s</li>" % "".join(bits)
    tier = "Tier %s" % row["tier"]
    if row.get("model") is True:
        tier += ", model"
    elif row.get("model") is False:
        tier += ", no model"
    status = "Fresh." if row["fresh"] else '<span class="no">Stale.</span>'
    bits.append("<p>%s. %s</p>" % (esc(tier), status))
    bits.append("<p>Last verification: %s.</p>" % esc(row["verified"]))
    findings = row.get("findings") or []
    if findings:
        bits.append("".join("<p>%s</p>" % esc(item) for item in findings))
    else:
        bits.append("<p>Open findings: none.</p>")
    if row.get("picture"):
        bits.append('<p class="pic">%s</p>' % esc(row["picture"]))
    return "<li>%s</li>" % "".join(bits)


def sec_charts(state):
    """Per project: tier, fresh or stale, last verification, open findings. The picture path is text, not a diagram."""
    rows = state.get("charts") or []
    if not rows:
        return panel("", "Charts", "not a diagram", '<p class="empty">None yet. House charts are in progress.</p>')
    body = '<ul class="charts">%s</ul>' % "".join(_chart_block(row) for row in rows)
    return panel("", "Charts", "not a diagram", body)


# ---------- H onward: optional kit panels ----------
def sec_extra(state):
    out = []
    for i, e in enumerate(state.get("extra") or []):
        try:
            body = render(e["kind"], e.get("data"), i)
        except KitError as err:
            raise KitError("extra[%d] (%s): %s" % (i, e["kind"], err))
        kind = str(e["kind"]).strip().lower().replace("_", " ").replace("-", " ")
        out.append(panel(chr(ord("H") + i), e.get("title") or kind.capitalize(), kind, body))
    return out


def title_cells(kind, title, cells):
    return (
        '<div class="pa s12"><div class="tb"><div><span class="k">%s</span><span class="v t">%s</span></div>%s</div></div>'
        % (esc(kind), esc(title), "".join('<div><span class="k">%s</span><span class="v">%s</span></div>' % (k, esc(v)) for k, v in cells))
    )


def title_block(state):
    r = state.get("run") or {}
    cells = [("Run", r.get("date", "")), ("Owner", r.get("owner", "")), ("Written by", "Coordinator"), ("Sheet", r.get("sheet", "1 of 1"))]
    return title_cells("Tower", r.get("title", "Tower"), cells)


def frame(title, panels, css=CSS):
    """The Artifact page around the panels: the sheet border, with the picture and what-if scripts only if a panel needs them."""
    ticks = lambda cls: '<div class="tick-h %s" aria-hidden="true">%s</div>' % (cls, "".join("<span>%d</span>" % i for i in range(1, 9)))
    tv = lambda cls: '<div class="tick-v %s" aria-hidden="true"><span>A</span><span>B</span><span>C</span><span>D</span></div>' % cls
    return (
        "<title>%s</title>\n"
        '<meta name="claude:viewport-fit-sides" content="cover">\n'
        "<style>\n%s</style>\n"
        '<main><div class="sa">%s%s<div class="sa-in">%s</div>%s%s</div>%s</main>\n'
        % (esc(title), css, ticks("t-top"), tv("t-l"), panels, tv("t-r"), ticks("t-bot"),
           (ZOOM_HTML if "data-zoom" in panels else "") + (WHATIF_JS if 'class="wi"' in panels else "") + (CHECK_JS if 'class="chk"' in panels else ""))
    )


def build(state):
    validate(state)
    title = (state.get("run") or {}).get("title") or "Tower"
    panels = "".join(['<h1 class="ct">Control Tower</h1>', sec_now(state), sec_roadmap(state), sec_board(state), sec_progress(state), sec_screens(state), sec_log(state), sec_limits(state), sec_charts(state)] + sec_extra(state) + [title_block(state)])
    return frame("Tower: " + title, panels)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--state", required=True)
    b.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        page = build(json.loads(Path(a.state).read_text(encoding="utf-8")))  # build first: a bad state must not wipe the old page
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(page)
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as e:  # JSONDecodeError is a ValueError; same set as run.py
        raise SystemExit("page.py: %s" % e)


if __name__ == "__main__":
    main()
