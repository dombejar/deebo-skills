"""The ui-ux-rules skill: its rule block comes from ui-ux/lines.jsonl, and its lint holds the two together."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO / "skills" / "ui-ux-rules"
SKILL = SKILL_DIR / "SKILL.md"
RULES_PY = SKILL_DIR / "rules.py"
DATA = REPO / "ui-ux" / "lines.jsonl"
SELFCHECK = REPO / "scripts" / "selfcheck.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rules_mod():
    return load(RULES_PY, "ui_ux_rules")


def list_records():
    return [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]


def rule_records():
    return [r for r in list_records() if "Rule" in r["kinds"]]


def person_records():
    return [r for r in list_records() if "Person" in r["kinds"]]


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "SKILL.md has no frontmatter"
    return m.group(1)


def description(text):
    fm = frontmatter(text)
    m = re.search(r"^description:\s*(.*?)(?=^\w+:|\Z)", fm, re.S | re.M)
    assert m
    desc = m.group(1).strip()
    if desc.startswith(">-") or desc.startswith("|"):
        desc = desc[2:]
    return " ".join(desc.split()).strip('"')


def parts(text):
    """Map each part heading inside the rule block to the rule lines under it."""
    block = text.split("<!-- rules:start", 1)[1].split("<!-- rules:end", 1)[0]
    out, cur = {}, None
    for line in block.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        m = re.match(r"^- ([A-Z]\d+): (.*)$", line)
        if m:
            assert cur, f"rule line {m.group(1)} sits before any part heading"
            out[cur].append((m.group(1), m.group(2)))
    return out


def crlf_bytes(path):
    """The file's bytes with CRLF line ends, the same on an LF or a CRLF checkout."""
    return path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def copy_skill(tmp_path, text=None):
    path = tmp_path / "SKILL.md"
    path.write_text(SKILL.read_text(encoding="utf-8") if text is None else text, encoding="utf-8")
    return path


# --- the skill as shipped ---------------------------------------------------


def test_skill_holds_every_rule_line_with_its_number_and_exact_words():
    text = SKILL.read_text(encoding="utf-8")
    for r in rule_records():
        assert f"- {r['id']}: {r['text']}\n" in text, r["id"]


def test_skill_holds_no_line_that_is_not_a_rule_or_person_line():
    mod = rules_mod()
    got = parts(SKILL.read_text(encoding="utf-8"))
    person = [i for i, _ in got.pop(mod.PERSON)]
    rules = [i for lines in got.values() for i, _ in lines]
    assert sorted(rules) == sorted(r["id"] for r in rule_records())
    assert person == [r["id"] for r in person_records()]


def test_skill_ends_with_each_person_line_in_its_own_part():
    mod = rules_mod()
    got = parts(SKILL.read_text(encoding="utf-8"))
    assert list(got)[-1] == mod.PERSON
    assert got[mod.PERSON] == [(r["id"], r["text"]) for r in person_records()]
    assert {"A19", "H10"} <= {r["id"] for r in person_records()}


def test_lint_fails_on_a_missing_or_stray_person_line(tmp_path):
    mod = rules_mod()
    text = SKILL.read_text(encoding="utf-8")
    h10 = next(r for r in person_records() if r["id"] == "H10")
    gone = text.replace(f"- H10: {h10['text']}\n", "")
    assert any("H10: the skill misses this Person line" in p for p in mod.lint_text(gone, list_records()))
    a1 = next(r for r in list_records() if r["id"] == "A1")
    stray = text.replace(f"- H10: {h10['text']}\n", f"- H10: {h10['text']}\n- A1: {a1['text']}\n")
    assert any("A1: the part 'A person checks' holds a list line that is not a Person line" in p
               for p in mod.lint_text(stray, list_records()))


def test_each_line_sits_only_in_the_part_its_fit_names():
    mod = rules_mod()
    got = parts(SKILL.read_text(encoding="utf-8"))
    assert set(got) == set(mod.PARTS.values()) | {mod.PERSON}
    del got[mod.PERSON]
    for r in rule_records():
        homes = [p for p, lines in got.items() if r["id"] in {i for i, _ in lines}]
        assert homes == [mod.PARTS[r["fits"]]], (r["id"], r["fits"], homes)


def test_phone_and_desk_lines_exist_in_the_list_so_the_parts_are_tested():
    fits = {r["fits"] for r in rule_records()}
    assert {"All", "Phone", "Desk"} <= fits


def test_rule_block_is_what_the_script_writes():
    mod = rules_mod()
    assert mod.lint(SKILL, DATA) == []


def test_lint_cli_passes_on_the_shipped_skill():
    res = subprocess.run([sys.executable, "-I", str(RULES_PY)], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "ok" in res.stdout


def test_description_loads_it_for_work_that_builds_or_changes_a_screen():
    desc = description(SKILL.read_text(encoding="utf-8")).lower()
    assert "screen" in desc
    assert "build" in desc and "change" in desc
    assert len(desc) <= 1024


def test_frontmatter_name_matches_folder():
    fm = frontmatter(SKILL.read_text(encoding="utf-8"))
    assert re.search(r"^name:\s*ui-ux-rules\s*$", fm, re.M)


def test_skill_names_no_project_person_or_ticket():
    sc = load(SELFCHECK, "selfcheck_mod")
    for path in SKILL_DIR.rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for rx in sc.FORBIDDEN:
            assert not rx.search(text), (path.name, rx.pattern)
        assert not re.search(r"#\d+", text), path.name
        assert "Dom" not in re.findall(r"\b\w+\b", text), path.name
        assert "HQ" not in re.findall(r"\b\w+\b", text), path.name


def test_skill_stays_short():
    assert len(SKILL.read_text(encoding="utf-8").splitlines()) <= 100


def test_method_folder_is_kept_for_later_outside_text():
    assert (SKILL_DIR / "method").is_dir()
    assert (SKILL_DIR / "method" / "README.md").is_file()


def test_selfcheck_requires_the_skill_and_runs_its_lint():
    sc = load(SELFCHECK, "selfcheck_mod2")
    assert "ui-ux-rules" in sc.REQUIRED
    assert sc.ui_ux_rules_lint() == []


def test_readme_table_has_the_skill_row():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert re.search(r"^\| `ui-ux-rules` \|", readme, re.M)


# --- the lint catches drift --------------------------------------------------


def test_lint_fails_on_a_line_the_list_does_not_have(tmp_path):
    mod = rules_mod()
    text = SKILL.read_text(encoding="utf-8").replace(
        "## Phone app\n", "## Phone app\n\n- Z9: A line nobody wrote.\n", 1
    )
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any("Z9" in p and "list does not have" in p for p in probs), probs


def test_lint_fails_on_a_list_line_that_is_not_a_rule(tmp_path):
    mod = rules_mod()
    a1 = next(r for r in list_records() if r["id"] == "A1")
    assert "Rule" not in a1["kinds"]
    text = SKILL.read_text(encoding="utf-8").replace(
        "## All apps\n", f"## All apps\n\n- A1: {a1['text']}\n", 1
    )
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any("A1" in p and "not a Rule line" in p for p in probs), probs


def test_lint_fails_on_a_missing_rule_line(tmp_path):
    mod = rules_mod()
    r = rule_records()[0]
    text = SKILL.read_text(encoding="utf-8").replace(f"- {r['id']}: {r['text']}\n", "", 1)
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any(r["id"] in p and "misses" in p for p in probs), probs


def test_lint_fails_on_changed_words(tmp_path):
    mod = rules_mod()
    r = rule_records()[0]
    text = SKILL.read_text(encoding="utf-8").replace(
        f"- {r['id']}: {r['text']}\n", f"- {r['id']}: {r['text']} Mostly.\n", 1
    )
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any(r["id"] in p and "words" in p for p in probs), probs


def test_lint_fails_on_a_line_in_the_wrong_part(tmp_path):
    mod = rules_mod()
    h8 = next(r for r in rule_records() if r["fits"] == "Phone")
    line = f"- {h8['id']}: {h8['text']}\n"
    text = SKILL.read_text(encoding="utf-8").replace(line, "", 1)
    text = text.replace("## All apps\n", f"## All apps\n\n{line}", 1)
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any(h8["id"] in p and "part" in p for p in probs), probs


def test_lint_fails_on_a_line_given_twice(tmp_path):
    mod = rules_mod()
    r = rule_records()[0]
    line = f"- {r['id']}: {r['text']}\n"
    text = SKILL.read_text(encoding="utf-8").replace(line, line + line, 1)
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any(r["id"] in p and "2 times" in p for p in probs), probs


def test_lint_fails_on_a_rule_line_outside_the_block(tmp_path):
    mod = rules_mod()
    text = SKILL.read_text(encoding="utf-8") + "\n- Z8: Tacked on below.\n"
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any("Z8" in p for p in probs), probs


def test_lint_fails_when_the_list_gains_a_rule_line(tmp_path):
    mod = rules_mod()
    recs = list_records()
    recs.append(dict(recs[0], id="T99", group="T", group_name="How the checks run",
                     text="A new rule.", kinds=["Rule"]))
    data = tmp_path / "lines.jsonl"
    data.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    probs = mod.lint(SKILL, data)
    assert any("T99" in p and "misses" in p for p in probs), probs


def test_lint_fails_on_a_reworded_heading(tmp_path):
    mod = rules_mod()
    text = SKILL.read_text(encoding="utf-8").replace("### Motion\n", "### Movement\n", 1)
    assert text != SKILL.read_text(encoding="utf-8")
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert probs, "a hand edit inside the block went unseen"


def test_lint_fails_when_the_markers_are_gone(tmp_path):
    mod = rules_mod()
    text = re.sub(r"<!-- rules:(start|end)[^\n]*-->\n", "", SKILL.read_text(encoding="utf-8"))
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any("marker" in p for p in probs), probs


def test_lint_cli_fails_and_names_the_problem(tmp_path):
    r = rule_records()[0]
    text = SKILL.read_text(encoding="utf-8").replace(f"- {r['id']}: {r['text']}\n", "", 1)
    path = copy_skill(tmp_path, text)
    res = subprocess.run(
        [sys.executable, "-I", str(RULES_PY), "--skill", str(path)], capture_output=True, text=True
    )
    assert res.returncode == 1
    assert r["id"] in res.stdout


# --- the writer --------------------------------------------------------------


def test_write_repairs_a_drifted_copy_and_keeps_the_text_around_it(tmp_path):
    mod = rules_mod()
    r = rule_records()[0]
    good = SKILL.read_text(encoding="utf-8")
    path = copy_skill(tmp_path, good.replace(f"- {r['id']}: {r['text']}\n", "- Z9: Junk.\n", 1))
    mod.write(path, DATA)
    assert path.read_text(encoding="utf-8") == good
    assert mod.lint(path, DATA) == []


def test_render_puts_groups_in_list_order_with_their_names():
    mod = rules_mod()
    block = mod.render(rule_records())
    order = []
    for r in rule_records():
        if r["fits"] == "All" and r["group_name"] not in order:
            order.append(r["group_name"])
    heads = [h for h in re.findall(r"^### (.*)$", block.split("## Phone app")[0], re.M)]
    assert heads == order


def test_render_marks_an_empty_part():
    mod = rules_mod()
    block = mod.render([r for r in rule_records() if r["fits"] == "All"])
    assert "## Phone app" in block and "## Dense desktop tool" in block
    assert block.count(mod.EMPTY) == 3   # Phone, Desk, and no Person line given


def test_lint_fails_on_an_edited_start_marker(tmp_path):
    mod = rules_mod()
    text = SKILL.read_text(encoding="utf-8").replace("do not edit by hand", "hand edited", 1)
    probs = mod.lint(copy_skill(tmp_path, text), DATA)
    assert any("marker" in p for p in probs), probs


def test_lint_names_a_rule_line_with_an_unknown_fit(tmp_path):
    mod = rules_mod()
    recs = list_records()
    for r in recs:
        if r["id"] == "T1":
            r["fits"] = "Tablet"
    data = tmp_path / "lines.jsonl"
    data.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    t1 = next(r for r in rule_records() if r["id"] == "T1")
    skill = copy_skill(tmp_path, SKILL.read_text(encoding="utf-8").replace(f"- T1: {t1['text']}\n", "", 1))
    for path in (SKILL, skill):
        probs = mod.lint(path, data)
        assert any("T1" in p and "'Tablet' is not All, Phone or Desk" in p for p in probs), probs


def _list_with_g7_text(tmp_path, extra):
    recs = list_records()
    for r in recs:
        if r["id"] == "G7":
            r["text"] = r["text"] + extra + "More."
    data = tmp_path / "lines.jsonl"
    data.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
    return data


def test_odd_line_breaks_in_the_list_neither_crash_nor_loop(tmp_path):
    mod = rules_mod()
    for extra in (" ", "\u0085", "\x0c"):
        data = _list_with_g7_text(tmp_path, extra)
        path = copy_skill(tmp_path)
        assert any("G7" in p for p in mod.lint(path, data)), repr(extra)
        mod.write(path, data)
        assert mod.lint(path, data) == [], repr(extra)


def test_write_keeps_crlf_line_endings(tmp_path):
    mod = rules_mod()
    path = tmp_path / "SKILL.md"
    path.write_bytes(crlf_bytes(SKILL))
    mod.write(path, DATA)
    raw = path.read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n")
    assert mod.lint(path, DATA) == []


def test_lint_fails_on_an_edited_end_marker(tmp_path):
    mod = rules_mod()
    text = SKILL.read_text(encoding="utf-8").replace("<!-- rules:end -->", "<!-- rules:end hand -->", 1)
    path = copy_skill(tmp_path, text)
    assert any("marker" in p for p in mod.lint(path, DATA))
    mod.write(path, DATA)
    assert path.read_text(encoding="utf-8") == SKILL.read_text(encoding="utf-8")


def test_a_crlf_copy_of_the_skill_and_the_list_lints_clean_and_write_changes_nothing(tmp_path):
    mod = rules_mod()
    skill = tmp_path / "SKILL.md"
    data = tmp_path / "lines.jsonl"
    skill.write_bytes(crlf_bytes(SKILL))
    data.write_bytes(crlf_bytes(DATA))
    before = skill.read_bytes()
    assert b"\r\r\n" not in before and before.count(b"\r\n") == before.count(b"\n")
    assert mod.lint(skill, data) == []
    mod.write(skill, data)
    assert skill.read_bytes() == before
    assert mod.lint(skill, data) == []
