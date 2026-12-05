"""The code search for the Scan lines of groups A to D, P and Q (HQ ticket 187).

The stand-in folders run through the shared tests in test_check.py. These
tests add what that file does not hold: that each of these lines has its
check, its fail or warn by the house rule, and that one clean made-up app
gives no finding for any of them.
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
UIUX = HERE.parent
CHECK = UIUX / "check.py"
STANDINS = HERE / "standins"
CLEAN_APP = HERE / "forms-clean"
GROUPS = "ABCDPQ"
# Group D scans the page's words. Each keeps its own plain word list.
WORD_LISTS = {"D1": ("VAGUE",), "D2": ("VAGUE",), "D3": ("VAGUE", "BLAME")}

sys.path.insert(0, str(UIUX))
import markup  # noqa: E402


def records():
    return [json.loads(r) for r in (UIUX / "lines.jsonl").read_text(encoding="utf-8").splitlines() if r]


LINES = {r["id"]: r for r in records() if r["group"] in GROUPS and "Scan" in r["kinds"]}
# Lines with a Probe half too (ticket 193): their check also holds measure.
PROBE_HALF = {lid for lid, r in LINES.items() if "Probe" in r["kinds"]}


def house(rec) -> str:
    """The house rule: a line fails when its sure holds C or R, holds neither
    E nor H, and its text has a number. Every other line warns."""
    sure = set(rec["sure"])
    held = bool(sure & {"C", "R"}) and not sure & {"E", "H"}
    return "fail" if held and re.search(r"\d", rec["text"]) else "warn"


def load(name):
    spec = importlib.util.spec_from_file_location(f"t187_{name}", UIUX / "checks" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def run(*args):
    return subprocess.run([sys.executable, "-I", str(CHECK), *map(str, args)],
                          capture_output=True, text=True, timeout=180)


def test_the_groups_hold_25_scan_lines():
    counts = {g: sum(1 for lid in LINES if lid[0] == g) for g in GROUPS}
    assert counts == {"A": 2, "B": 5, "C": 12, "D": 3, "P": 1, "Q": 2}


@pytest.mark.parametrize("lid", sorted(LINES))
def test_the_data_file_names_each_lines_check_and_the_file_is_there(lid):
    rec = LINES[lid]
    assert rec["check"] == lid.lower()
    assert (UIUX / "checks" / f"{rec['check']}.py").is_file()


@pytest.mark.parametrize("lid", sorted(LINES))
def test_each_check_fails_or_warns_by_the_house_rule(lid):
    mod = load(lid.lower())
    assert mod.LINE == lid
    assert mod.HOUSE == house(LINES[lid])
    for exp in (STANDINS / lid.lower()).glob("bad*/expect.json"):
        assert json.loads(exp.read_text(encoding="utf-8")).get("result", "fail") == mod.HOUSE, exp


def test_only_b2_and_b11_fail():
    assert sorted(lid for lid, rec in LINES.items() if house(rec) == "fail") == ["B11", "B2"]


@pytest.mark.parametrize("lid", sorted(LINES))
def test_each_check_holds_its_scan_half_only(lid):
    mod = load(lid.lower())
    assert hasattr(mod, "scan_file") or hasattr(mod, "scan_project")
    if lid not in PROBE_HALF:
        assert not hasattr(mod, "measure")


@pytest.mark.parametrize("lid", sorted(WORD_LISTS))
def test_each_word_line_keeps_a_plain_word_list(lid):
    mod = load(lid.lower())
    for name in WORD_LISTS[lid]:
        words = getattr(mod, name)
        assert words and all(isinstance(w, str) and w == w.lower().strip() for w in words), name


@pytest.mark.parametrize("lid", sorted(LINES))
def test_each_check_names_its_line_on_its_bad_standin(lid):
    """The checks run on their own: each bad folder gives a finding for its own line."""
    mod = load(lid.lower())
    for exp_file in sorted((STANDINS / lid.lower()).glob("bad*/expect.json")):
        exp = json.loads(exp_file.read_text(encoding="utf-8"))
        if exp.get("kind") == "probe":  # a probe half's page stand-in: test_check runs it in the browser
            continue
        got = list(findings(mod, exp_file.parent))
        assert any(f"{f.part['file']}:{f.part['line']}" == exp["part"] and exp["value"] in f.value
                   for f in got), (exp_file, [f.text() for f in got])
        assert all(f.line == lid and f.result == "fail" for f in got)


def findings(mod, folder):
    files = [(p.relative_to(folder).as_posix(), p.read_text(encoding="utf-8"))
             for p in sorted(folder.rglob("*")) if p.is_file() and p.name != "expect.json"]
    if hasattr(mod, "scan_file"):
        for path, text in files:
            if path.lower().endswith(tuple(mod.FILES)):
                yield from mod.scan_file(path, text)
    if hasattr(mod, "scan_project"):
        yield from mod.scan_project(files)


@pytest.mark.parametrize("app", ["phone", "desk"])
def test_a_clean_app_gives_no_finding_for_any_of_these_lines(app):
    lines = [a for lid in sorted(LINES) for a in ("--line", lid)]
    res = run("--app", app, *lines, "--project", CLEAN_APP)
    assert res.returncode == 0, res.stdout + res.stderr
    assert not re.search(r"^[A-T]\d+ (fail|near|warn|not measured):", res.stdout, re.M), res.stdout
    assert res.stdout.splitlines()[-1].startswith("Feel: pass"), res.stdout


def test_a_bad_standin_shows_its_line_in_the_command_output():
    res = run("--app", "phone", "--line", "C13", "--project", STANDINS / "c13" / "bad")
    assert "C13 " in res.stdout and 'onpaste="return false"' in res.stdout, res.stdout


# --- the markup reader --------------------------------------------------------

def test_tags_skip_a_jsx_brace_that_holds_a_closing_angle():
    text = '<button onClick={() => a > b} disabled>Go</button>'
    (tag,) = markup.tags(text, ["button"])
    assert tag.attr("onClick") == "() => a > b" and tag.has("disabled")


def test_tags_match_the_name_as_written_so_a_component_is_left_out():
    text = '<Input name="a" />\n<input name="b">'
    assert [t.attr("name") for t in markup.tags(text, ["input"])] == ["b"]


def test_an_attribute_inside_another_name_is_not_read():
    (tag,) = markup.tags('<button aria-disabled="true">Pay</button>', ["button"])
    assert not tag.has("disabled") and tag.attr("aria-disabled") == "true"


def test_elements_count_nested_tags_of_the_same_name():
    text = '<div class="sheet"><div>one</div><button>Done</button></div><p>after</p>'
    outer = next(markup.elements(text, ["div"]))
    assert outer.text == "one Done"


def test_css_rules_read_a_rule_inside_media():
    rules = list(markup.css_rules("a.css", "@media (min-width: 1px) {\n  .a { width: 100vw; }\n}\n"))
    assert [(r.selector, r.get("width")) for r in rules] == [(".a", "100vw")]


def test_comments_are_blank_and_lines_hold():
    text = "<!-- <button disabled>x</button> -->\n<button disabled>y</button>"
    blank = markup.blank_comments("a.html", text)
    (tag,) = markup.tags(blank, ["button"])
    assert markup.line_of(blank, tag.start) == 2


# --- cases the review found: false alarms that must stay quiet, misses that must be caught ---

QUIET = [
    ("C19", "a.html", '<form><input class="required" name="a" type="text" autocomplete="off"></form>'),
    ("C19", "a.html", '<form><input placeholder="This field is required" name="a"></form>'),
    ("C19", "a.jsx", '<form><input required={false} name="a" /></form>'),
    ("C19", "a.html", '<form id="f"><input required name="a"></form>\n<script>f.noValidate = true;</script>'),
    ("C22", "a.html", '<button title="Saved items are disabled offline">Save the note</button>'),
    ("B2", "a.jsx", '<nav className="tab-bar"><NavLink to="/">Home</NavLink><NavLink to="/s">Search</NavLink>'
                    '<NavLink to="/p">Profile</NavLink></nav>'),
    ("B2", "a.vue", '<nav class="tab-bar"><a v-for="t in tabs" :href="t.href">{{ t.name }}</a></nav>'),
    ("B2", "a.html", '<div class="bottom-bar"><button>Cancel</button><button>Save</button></div>'),
    ("B10", "a.css", ".backdrop {\n  position: fixed;\n  top: 0;\n  bottom: 0;\n  left: 0;\n  right: 0;\n}\n"),
    ("B10", "a.css", ".backdrop {\n  position: fixed;\n  inset: 0;\n}\n"),
    ("Q8", "a.vue", '<button :aria-label="closeLabel"><svg/></button>'),
    ("Q8", "a.vue", '<label :for="id">Name</label><input :id="id" type="text">'),
    ("C12", "a.vue", '<input :type="kind" name="a" autocomplete="off">'),
    ("C13", "a.jsx", "<input onPaste={(e) => { e.preventDefault(); setValue(clean(e.clipboardData.getData('text'))); }} />"),
    ("D2", "a.js", "const api = {\n  confirm() {\n    return true;\n  },\n};\n"),
    ("D2", "a.js", "class Dialog {\n  async confirm(options) {\n    return options;\n  }\n}\n"),
    ("D2", "a.html", '<div class="modal"><p>We use cookies.</p><button>Accept</button></div>'),
    ("D1", "a.html", "<button>Sign in with Google</button>"),
    ("P11", "a.html", '<span class="tooltip"><button>Help</button><span class="tooltiptext">Keys change.</span></span>'),
    ("C4", "a.html", "".join(f'<form><input type="radio" name="s" value="a"><input type="radio" name="s" value="b"></form>'
                             for _ in range(3))),
    ("C7", "a.html", '<div class="flex flex-row"><fieldset>'
                     + "".join(f'<label><input type="radio" name="p" value="{v}"> {v}</label>' for v in "abc")
                     + "</fieldset></div>"),
    ("C12", "a.html", '<input type="text" name="promo_code" autocomplete="off">'),
    ("B11", "a.css", ".a {\n  height: 100vh;\n}\n@supports (height: 100dvh) {\n  .a {\n    height: 100dvh;\n  }\n}\n"),
    ("A2", "a.html", "".join(f'<section><button class="btn-primary">Save part {i}</button></section>' for i in range(3))),
    ("A8", "a.html", '<div role="dialog"><button aria-label="Close">x</button><button>Done</button></div>'),
    ("D3", "a.html", '<span class="badge badge-danger">Failed</span>'),
    ("Q7", "a.html", "<script>\n// document.addEventListener('keydown', (e) => { if (e.key === 'n') go(); });\n</script>"),
    # the second review
    ("B11", "a.css", ".app {\n  height: 100vh;\n  height: 100dvh;\n  &.x { color: red; }\n}\n"),
    ("B10", "a.css", ".bar {\n  position: fixed;\n  bottom: 0;\n}\n.bar {\n  padding-bottom: env(safe-area-inset-bottom);\n}\n"),
    ("B10", "a.css", ":root {\n  --sab: env(safe-area-inset-bottom);\n}\n.bar {\n  position: fixed;\n  bottom: 0;\n"
                     "  padding-bottom: var(--sab);\n}\n"),
    ("A2", "a.html", '<button class="btn-primary">Save</button><button class="btn-primary">Send</button>'
                     '<dialog><button class="btn-primary">Delete the note</button></dialog>'),
    ("B5", "a.html", '<nav class="tab-bar"><a href="/"><span class="material-icons">home</span><span>Home</span></a>'
                     '<a href="/i">Inbox <span class="badge">3</span></a></nav>'),
    ("P11", "a.html", '<div class="tooltip" data-tip="Saved"><button>Hover me</button></div>'),
    ("D1", "a.html", "<button>Export CSV</button><button>Download PDF</button>"),
    ("D2", "a.js", 'const confirm = useConfirm();\nconfirm({ description: "Sure?" });\n'),
    ("C3", "a.vue", '<select name="c"><option value="a">A</option><option value="b">B</option>'
                    '<option v-for="c in countries" :value="c">{{ c }}</option></select>'),
    ("C7", "a.html", "".join('<form><div class="inline"><label><input type="radio" name="a" value="y"> Yes</label>'
                             '<label><input type="radio" name="a" value="n"> No</label></div></form>' for _ in range(2))),
    ("C16", "a.html", "<p>Price<sup>*</sup></p>"),
    ("C6", "a.html", '<label>Number of results per page <select name="pp"><option>10</option></select></label>'),
    ("B12", "a.css", "html {\n  overscroll-behavior: none;\n}\n.spreadsheet {\n  overflow: auto;\n}\n"),
    ("Q8", "a.jsx", '<Label htmlFor="e">Email</Label><input id="e" type="email" />'),
    ("A8", "a.html", '<div role="dialog"><button class="close">&times;</button><button>Done</button></div>'),
    ("D2", "a.js", 'const h = { Accept: "*/*" };\nfetch(u, { headers: h });\n/* done */\n'),
    # the coordinator's review
    ("B2", "a.html", '<div class="tabbar" role="tablist"><button role="tab">Sign in</button>'
                     '<button role="tab">Sign up</button></div>'),
    ("B2", "a.html", '<div class="tabbar"><button>Sign in</button><button>Sign up</button></div>'),
    ("B2", "a.html", '<div class="tab-bar"><a role="tab" href="/in">Sign in</a><a role="tab" href="/up">Sign up</a></div>'),
    ("B2", "a.html", '<nav class="tab-bar"><a href="/">Home</a><a href="/s">Search</a><a href="/p">Profile</a></nav>\n'
                     '<script>\nconst more = \'<div class="tab-bar"><button>More tab</button></div>\';\n</script>'),
    ("B2", "a.vue", '<template><nav class="tab-bar"><a href="/">A</a><a href="/b">B</a><a href="/c">C</a></nav></template>\n'
                    '<script>\nexport default { data: () => ({ html: `<nav class="tab-bar"><a href="/x">More</a></nav>` }) };\n'
                    '</script>'),
    ("B2", "a.jsx", '<header><div className="tab-bar"><NavLink to="/">Home</NavLink><NavLink to="/s">Search</NavLink>'
                    '</div></header>'),
    ("B2", "a.html", '<div class="tab-bar"><a href="/a">A</a><a href="/b">B</a></div>'),
    ("B2", "a.html", '<nav class="bottom-nav"><a href="/a">A</a><a href="/b">B</a></nav>'),
    ("B2", "a.html", '<style>\n.tab-bar { position: fixed; top: 0; }\n</style>\n<div class="tab-bar"><a href="/a">A</a></div>'),
    ("B2", "a.html", '<style>\n.tab-bar { position: relative; bottom: 0; }\n</style>\n<div class="tab-bar"><a href="/a">A</a></div>'),
    ("B11", "a.html", "<p>Full width is 100%, never 100vw. Use 100dvh, not 100vh.</p>"),
    ("B11", "a.html", '<p class="note">Avoid h-screen and w-screen.</p>'),
    ("B11", "a.html", '<img alt="a 100vw banner" title="h-screen" src="a.png">'),
    ("B11", "a.jsx", 'export const Tip = () => <p className="tip">never 100vw, avoid h-screen</p>;'),
    ("B11", "a.jsx", "export const Tip = ({ name }) => <p>Use 100vh (not dvh) {name}</p>;"),
    ("B11", "a.vue", "<template><p>Never 100vw here.</p></template>"),
]

CAUGHT = [
    ("C3", "a.html", '<select name="s"><option class="hidden" value="a">A</option><option value="b">B</option></select>'),
    ("C12", "a.html", '<input placeholder="Choose a type" name="a" autocomplete="off">'),
    ("B2", "a.jsx", '<nav className="tab-bar fixed bottom-0">' + "".join(f'<NavLink to="/{i}">T{i}</NavLink>' for i in range(6))
                    + "</nav>"),
    ("C8", "a.vue", '<select :multiple="true" name="t"></select>'),
    ("C13", "a.html", '<input onpaste="event.preventDefault()" name="a">'),
    ("C13", "a.vue", '<input @paste.stop.prevent name="a">'),
    ("C13", "a.svelte", '<input on:paste|once|preventDefault name="a">'),
    ("D2", "a.html", "<button onclick=\"if (confirm('Delete?')) remove()\">Delete</button>"),
    ("D1", "a.html", "<button>Save Changes</button>"),
    ("C16", "a.jsx", "<label>Name {required && <span>*</span>}</label>"),
    ("Q7", "a.js", "function onKey(e) {\n  if (e.key === 'j') next();\n}\ndocument.addEventListener('keydown', onKey);\n"),
    ("Q7", "a.js", "document.addEventListener('keydown', (e) => {\n  if (e.metaKey && e.key === 'k') open();\n\n\n"
                   "  if (e.key === 'j') next();\n});\n"),
    ("B11", "a.jsx", '<div className="md:h-screen">x</div>'),
    # the second review
    ("B10", "a.scss", ".tabbar {\n  position: fixed;\n  bottom: 0;\n  & a { color: red; }\n}\n"),
    ("D2", "a.js", 'const h = { Accept: "*/*" };\nif (confirm("Sure?")) go();\n/* done */\n'),
    ("C16", "a.scss", ".a { background: url(//cdn.example/a.png); }\nlabel.req::after { content: \"*\"; }\n"),
    ("C6", "a.html", '<input type="date" name="birthdate">'),
    ("C6", "a.html", '<select id="dateofbirth"><option>1</option></select>'),
    ("C12", "a.html", '<input type="text" name="zipcode" autocomplete="postal-code">'),
    ("C12", "a.html", '<input type="text" name="otc" autocomplete="one-time-code">'),
    ("C1", "a.html", '<form><label class="switch"><input type="checkbox" name="a"></label><button>Save</button></form>'),
    ("C13", "a.jsx", '<input onPaste={(e) => { e.preventDefault(); setError("Paste is off"); }} />'),
    ("C13", "a.js", "field.onpaste = () => false;\n"),
    ("Q7", "a.js", "const handleKey = useCallback((e) => {\n  if (e.key === 'k') open();\n}, []);\n"
                   "document.addEventListener('keydown', handleKey);\n"),
    ("Q7", "a.js", "document.addEventListener('keydown', (e) => {\n  if (e.key.toLowerCase() === 'k') open();\n});\n"),
    ("Q8", "a.jsx", '<button onClick={go}><Icon name="x" size={16} /></button>'),
    ("Q8", "a.vue", '<div @click.stop="go">Open</div>'),
    ("A2", "a.jsx", "".join(f'<Button variant="contained">Step {i}</Button>' for i in range(3))),
    # the coordinator's review
    ("B2", "a.html", '<div class="tabbar" style="position: fixed; bottom: 0"><button>A</button><button>B</button></div>'),
    ("B2", "a.html", '<div class="tabbar fixed bottom-0"><button>A</button><button>B</button></div>'),
    ("B2", "a.html", '<style>\n.tab-bar { position: fixed; bottom: 0; }\n</style>\n'
                     '<div class="tab-bar"><a href="/a">A</a><a href="/b">B</a></div>'),
    ("B2", "a.html", '<div class="tabbar" style="position: sticky; bottom: 0px"><a href="/a">A</a></div>'),
    ("B2", "a.jsx", '<div className="tabbar sticky bottom-0"><NavLink to="/a">A</NavLink></div>'),
    ("B2", "a.html", '<nav class="tab-bar" style="position:fixed;bottom:0">' + "".join(f'<a href="/{i}">T{i}</a>' for i in range(6))
                     + "</nav>"
                     '\n<script>\nconst s = "<b>x</b>";\n</script>'),
    ("B11", "a.html", '<div style="height: 100vh">x</div>'),
    ("B11", "a.html", '<div class="shell h-screen">x</div>'),
    ("B11", "a.vue", "<div :class=\"{ 'h-screen': full }\">x</div>"),
    ("B11", "a.svelte", "<div class:h-screen={full}>x</div>"),
    ("B11", "a.html", '<p>Text</p>\n<script>\nel.style.width = "100vw";\n</script>'),
    ("B11", "a.jsx", 'const s = { width: "100vw" };\nexport const A = () => <div style={s}>x</div>;'),
    ("B11", "a.jsx", '<div style={{ height: "100vh" }}>x</div>'),
    ("B11", "a.jsx", '<div className={cn("h-screen", open && "x")}>x</div>'),
]


def run_one(lid, name, text):
    mod = load(lid.lower())
    got = []
    if hasattr(mod, "scan_file") and name.endswith(tuple(mod.FILES)):
        got += list(mod.scan_file(name, text))
    if hasattr(mod, "scan_project"):
        got += list(mod.scan_project([(name, text)]))
    return got


@pytest.mark.parametrize("lid,name,text", QUIET, ids=[f"{c[0]}-{i}" for i, c in enumerate(QUIET)])
def test_a_correct_page_from_the_review_gives_no_finding(lid, name, text):
    assert [f.text() for f in run_one(lid, name, text)] == []


@pytest.mark.parametrize("lid,name,text", CAUGHT, ids=[f"{c[0]}-{i}" for i, c in enumerate(CAUGHT)])
def test_a_fault_from_the_review_is_caught(lid, name, text):
    assert run_one(lid, name, text)


def test_q7_names_only_the_letter_with_no_modifier():
    text = next(c[2] for c in CAUGHT if c[0] == "Q7" and "metaKey" in c[2])
    assert [f.value for f in run_one("Q7", "a.js", text)] == ['one-letter shortcut "j" on the whole page']


def test_a_nested_list_item_does_not_end_its_parent():
    outer, inner = markup.elements("<ul><li>Outer <ul><li>Inner</li></ul> tail</li></ul>", ["li"])
    assert outer.text == "Outer Inner tail" and inner.text == "Inner"


def test_a_long_one_line_file_is_read_fast():
    import time
    text = ".a{height:100vh;height:100dvh}" * 20000 + "\n" + "x='100vh';" * 20000
    began = time.perf_counter()
    run_one("B11", "a.css", text)
    run_one("B11", "a.js", text)
    assert time.perf_counter() - began < 5


def test_many_unclosed_tags_are_read_in_one_pass():
    import time
    text = "<p class='error'>Some text\n" * 5000 + "<li>item\n" * 5000
    began = time.perf_counter()
    list(markup.elements(text, ["p", "li", "div"]))
    run_one("D3", "a.html", text)
    assert time.perf_counter() - began < 2
