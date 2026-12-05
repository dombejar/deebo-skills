"""Every line has a home (ui-ux/homes.py, ticket 201): the lint between the list and the pieces."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
UI = REPO / "ui-ux"
LINT = UI / "lint.py"
DATA = UI / "lines.jsonl"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


homes = load(UI / "homes.py", "ui_ux_homes_test")


def rec(lid, kinds, **more):
    return {"id": lid, "group": lid[0], "group_name": "Made up", "text": "A made-up line.", "kinds": kinds,
            "fits": "All", "from": "house", "sure": ["H"], **more}


def check_file(folder: Path, name: str, line: str, scan=True, probe=False) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    body = f'LINE = "{line}"\n'
    if scan:
        body += "def scan_file(path, text):\n    return []\n"
    if probe:
        body += "def measure(page, run):\n    return []\n"
    (folder / f"{name}.py").write_text(body, encoding="utf-8")


def standin(folder: Path, name: str, case: str, kind: str | None) -> None:
    d = folder / name / case
    d.mkdir(parents=True)
    (d / "index.html").write_text("<p>made up</p>\n", encoding="utf-8")
    if kind:
        (d / "expect.json").write_text(json.dumps({"kind": kind, "app": "phone", "part": "p", "value": "x"}),
                                       encoding="utf-8")


def tree(tmp_path):
    checks, standins = tmp_path / "checks", tmp_path / "standins"
    checks.mkdir()
    standins.mkdir()
    return checks, standins


# --- Scan and Probe lines --------------------------------------------------------------------


def test_a_scan_line_with_a_check_and_a_bad_standin_has_a_home(tmp_path):
    checks, standins = tree(tmp_path)
    check_file(checks, "a1", "A1")
    standin(standins, "a1", "bad", "scan")
    standin(standins, "a1", "clean", None)
    assert homes.check_homes([rec("A1", ["Scan"], check="a1")], checks, standins) == []


def test_a_line_with_no_check_file_is_named(tmp_path):
    checks, standins = tree(tmp_path)
    probs = homes.check_homes([rec("B4", ["Probe", "Eye"], check="b4")], checks, standins)
    assert probs == ["B4: a Probe line with no check file, checks/b4.py"]
    assert homes.unhoused(probs) == ["B4"]


def test_a_line_that_names_no_check_is_named(tmp_path):
    checks, standins = tree(tmp_path)
    probs = homes.check_homes([rec("B4", ["Scan"])], checks, standins)
    assert probs == ["B4: a Scan line that names no check"]


def test_a_scan_or_probe_line_with_no_bad_standin_is_named(tmp_path):
    checks, standins = tree(tmp_path)
    check_file(checks, "c2", "C2", scan=True, probe=True)
    standin(standins, "c2", "bad", "scan")
    standin(standins, "c2", "clean", None)
    probs = homes.check_homes([rec("C2", ["Scan", "Probe"], check="c2")], checks, standins)
    assert probs == ["C2: a Probe line with no bad probe stand-in (tests/standins/c2/bad*/expect.json)"]


def test_a_kind_whose_half_the_check_lacks_is_named(tmp_path):
    checks, standins = tree(tmp_path)
    check_file(checks, "k9", "K9", scan=False, probe=True)
    standin(standins, "k9", "bad", "probe")
    probs = homes.check_homes([rec("K9", ["Scan", "Probe"], check="k9")], checks, standins)
    assert probs == ["K9: a Scan line, but checks/k9.py has no scan half"]


def test_a_check_that_holds_another_line_is_named(tmp_path):
    checks, standins = tree(tmp_path)
    check_file(checks, "a1", "A2")
    standin(standins, "a1", "bad", "scan")
    probs = homes.check_homes([rec("A1", ["Scan"], check="a1"), rec("A2", ["Eye"])], checks, standins)
    assert "A1: checks/a1.py holds line A2" in probs


def test_a_piece_that_holds_a_line_the_list_lacks_is_named(tmp_path):
    checks, standins = tree(tmp_path)
    check_file(checks, "z9", "Z9")
    standin(standins, "y8", "bad", "scan")
    probs = homes.check_homes([rec("A1", ["Eye"])], checks, standins)
    assert "checks/z9.py: holds line Z9, which the list does not have" in probs
    assert "tests/standins/y8: no Scan or Probe line names this check" in probs


def test_a_check_that_sets_no_line_is_named(tmp_path):
    checks, standins = tree(tmp_path)
    (checks / "a1.py").write_text("def scan_file(path, text):\n    return []\n", encoding="utf-8")
    standin(standins, "a1", "bad", "scan")
    probs = homes.check_homes([rec("A1", ["Scan"], check="a1")], checks, standins)
    assert probs == ['A1: checks/a1.py sets no LINE = "A1"']


def test_only_a_kind_with_no_home_counts_a_line_as_unhoused():
    probs = ["H8: its words differ from the list", "rule file: A19: the skill holds a list line that is not a Rule line",
             "X1: checks/x1.py holds line Y1", "T4: has a check but is not a Scan or Probe line",
             "D6: a Probe line with no check file, checks/d6.py", "K9: a Scan line, but checks/k9.py has no scan half",
             "C2: a Probe line with no bad probe stand-in (tests/standins/c2/bad*/expect.json)",
             "rule file: H10: the skill misses this Person line, in the part 'A person checks'",
             "questions.jsonl: A3: an Eye line with no reviewer question in questions.jsonl",
             "A4: an Ask line with no question in HQ to-spec-extra-questions.md",
             "T2: a Report check line that no script in coordinate/ names as \"UI and UX line T2\"",
             "B4: a Scan line that names no check"]
    assert homes.unhoused(probs) == ["D6", "K9", "C2", "H10", "A3", "A4", "T2", "B4"]


def test_a_half_or_line_inside_a_string_does_not_count_and_an_assigned_half_does(tmp_path):
    checks, standins = tree(tmp_path)
    (checks / "a1.py").write_text('"""\nLINE = "A1"\ndef scan_file(path, text):\n"""\n', encoding="utf-8")
    (checks / "a2.py").write_text('LINE = "A2"\ndef _impl(path, text):\n    return []\nscan_file = _impl\n',
                                  encoding="utf-8")
    standin(standins, "a1", "bad", "scan")
    standin(standins, "a2", "bad", "Scan")   # a kind in capitals still counts
    probs = homes.check_homes([rec("A1", ["Scan"], check="a1"), rec("A2", ["Scan"], check="a2")], checks, standins)
    assert probs == ['A1: checks/a1.py sets no LINE = "A1"', "A1: a Scan line, but checks/a1.py has no scan half"]


def test_odd_files_are_named_or_skipped_and_never_crash(tmp_path):
    checks, standins = tree(tmp_path)
    (checks / "a1.py").write_bytes(b'LINE = "A1"\n# \xff\ndef scan_file(path, text):\n    return []\n')
    (checks / "a2.py").write_text("def (:\n", encoding="utf-8")
    standin(standins, "a1", "bad", "scan")
    for case, body in (("bad-list", '{"kind": ["scan"]}'), ("bad-json", "{nope"), ("bad-array", "[1]")):
        (standins / "a2" / case).mkdir(parents=True)
        (standins / "a2" / case / "expect.json").write_text(body, encoding="utf-8")
    records = [rec("A1", ["Scan"], check="a1"), rec("A2", ["Scan"], check="a2"), rec("A3", ["Scan"], check="../a1")]
    probs = homes.check_homes(records, checks, standins)
    assert probs == ["A2: checks/a2.py is not Python that parses",
                     "A3: its check '../a1' is not a plain file name, such as \"a3\""]


def test_a_list_with_a_bad_byte_or_a_kind_that_is_not_text_still_counts(tmp_path):
    good = rec("A1", ["Ask", "Eye"])
    path = tmp_path / "lines.jsonl"
    path.write_bytes((json.dumps(good) + "\n" + json.dumps(rec("A2", [["x"], "Eye"])) + "\n").encode() + b"\xff\n")
    records = homes.load(path)
    assert [r["id"] for r in records] == ["A1"]
    assert dict(homes.counts(records))["Lines"] == 1


def test_a_check_no_line_names_is_named(tmp_path):
    checks, standins = tree(tmp_path)
    check_file(checks, "a1", "A1")
    probs = homes.check_homes([rec("A1", ["Eye"])], checks, standins)
    assert probs == ["checks/a1.py: no Scan or Probe line names it in its check field"]


# --- Report check lines ----------------------------------------------------------------------


def test_a_report_check_line_needs_a_script_that_names_it(tmp_path):
    (tmp_path / "run.py").write_text('"""Holds UI and UX\n    line T6, wrapped."""\n', encoding="utf-8")
    records = [rec("T2", ["Report check"]), rec("T6", ["Report check"])]
    probs = homes.report_homes(records, tmp_path)
    assert len(probs) == 1 and probs[0].startswith("T2: a Report check line that no script")


def test_a_script_that_names_a_line_of_another_kind_or_none_is_named(tmp_path):
    (tmp_path / "run.py").write_text("# UI and UX line A1\n# UI and UX line Z9\n", encoding="utf-8")
    probs = homes.report_homes([rec("A1", ["Eye"])], tmp_path)
    assert f"{tmp_path.name}/run.py: names line A1, which is not a Report check line" in probs
    assert f"{tmp_path.name}/run.py: names line Z9, which the list does not have" in probs


def test_the_shipped_report_check_lines_each_have_a_script():
    records = homes.load(DATA)
    assert homes.report_homes(records) == []
    assert {"T2", "T6"} <= {r["id"] for r in records if "Report check" in r["kinds"]}


# --- Ask lines, in HQ ------------------------------------------------------------------------


def hq(tmp_path, spec: str, tickets: str = "- A1: One job?\n") -> Path:
    d = tmp_path / "hq" / "docs" / "agents"
    d.mkdir(parents=True)
    (d / "to-spec-extra-questions.md").write_text(spec, encoding="utf-8")
    (d / "to-tickets-extra-questions.md").write_text(tickets, encoding="utf-8")
    return tmp_path / "hq"


def test_an_ask_line_with_no_question_in_hq_is_named(tmp_path):
    root = hq(tmp_path, "- A1: One job?\n```\n- A4: In a code block, so not asked?\n```\n")
    probs, note = homes.ask_homes([rec("A1", ["Ask"]), rec("A4", ["Ask", "Eye"])], root)
    assert probs == ["A4: an Ask line with no question in HQ to-spec-extra-questions.md"] and note == ""


def test_an_hq_question_on_a_line_that_is_not_an_ask_line_or_not_in_the_list_is_named(tmp_path):
    root = hq(tmp_path, "- A1: One job?\n- A2: Not an Ask line?\n- Z9: Not a line?\n")
    probs, _ = homes.ask_homes([rec("A1", ["Ask"]), rec("A2", ["Eye"])], root)
    assert "HQ to-spec-extra-questions.md: asks about line A2, which is not an Ask line" in probs
    assert "HQ to-spec-extra-questions.md: asks about line Z9, which the list does not have" in probs


def test_with_no_hq_the_ask_lines_are_said_not_read_and_do_not_fail():
    probs, note = homes.ask_homes([rec("A1", ["Ask"])], None)
    assert probs == [] and "1 lines" in note and "HQ_ROOT" in note


def test_hq_root_comes_from_the_environment(tmp_path, monkeypatch):
    root = hq(tmp_path, "- A1: One job?\n")
    monkeypatch.setenv("HQ_ROOT", str(root))
    got, error = homes.hq_root()
    assert Path(got) == root.resolve() and error == ""


def test_a_bad_hq_root_is_a_problem_not_a_missing_checkout(tmp_path, monkeypatch):
    monkeypatch.setenv("HQ_ROOT", str(tmp_path / "nowhere"))
    probs, notes = homes.lint(DATA, rules=False)
    assert any(p.startswith("HQ: HQ_ROOT=") and "is not a folder" in p for p in probs)
    assert notes == []


def test_an_empty_or_repeated_ask_question_is_named(tmp_path):
    root = hq(tmp_path, "- A1: \n- A4: One thing?\n- A4: Again?\n")
    probs, _ = homes.ask_homes([rec("A1", ["Ask"]), rec("A4", ["Ask"])], root)
    assert "A1: an Ask line with no question in HQ to-spec-extra-questions.md" in probs
    assert "HQ to-spec-extra-questions.md: asks about line A4 2 times" in probs


def test_a_code_block_closes_only_on_its_own_fence():
    text = "~~~\n- A3: In the block?\n```\n- A4: Still in the block?\n~~~\n- A5: Out?\n"
    assert homes.questions(text) == {"A5": 1}


# --- the method copies ------------------------------------------------------------------------


def test_a_method_copy_that_explains_a_line_the_list_lacks_is_named(tmp_path):
    (tmp_path / "x.md").write_text("> Explains rules: A1, Z9.\n", encoding="utf-8")
    assert homes.method_lines([rec("A1", ["Rule"])], tmp_path) == [
        "method/x.md: explains line Z9, which the list does not have"]


def test_the_shipped_method_copies_explain_only_list_lines():
    assert homes.method_lines(homes.load(DATA)) == []


# --- the count and the kind changes ----------------------------------------------------------


def test_the_count_by_kind_counts_a_line_under_each_of_its_kinds():
    records = [rec("A1", ["Ask", "Eye"]), rec("A2", ["Eye"]), rec("T2", ["Report check"])]
    got = dict(homes.counts(records))
    assert got["Ask"] == 1 and got["Eye"] == 2 and got["Report check"] == 1 and got["Scan"] == 0
    assert got["Lines"] == 3
    assert homes.table(records).splitlines()[0] == "| Kind | Lines | Home |"


def test_each_kind_change_is_listed_with_its_reason():
    records = homes.load(DATA)
    moved = homes.changes(records)
    assert any(m.startswith("T4 (Report check): Was Probe: held by skills/coordinate/pictures.py") for m in moved)
    assert any(m.startswith("T5 (Report check): Was Scan: held by skills/coordinate/tier.py") for m in moved)
    assert all(": Was " in m for m in moved)


def test_the_lint_command_prints_the_count_table_and_the_kind_changes():
    env = {k: v for k, v in os.environ.items() if k not in ("HQ_ROOT", "TARGET_ROOT")}
    r = subprocess.run([sys.executable, str(LINT)], capture_output=True, text=True, env=env, cwd=str(REPO))
    assert "| Kind | Lines | Home |" in r.stdout
    assert f"| Lines | {len(homes.load(DATA))} |" in r.stdout
    assert "Kind changes (" in r.stdout and "- T4 (Report check): Was Probe" in r.stdout
    assert "set HQ_ROOT" in r.stdout


def test_the_lint_command_fails_and_names_each_line_with_no_home(tmp_path):
    """A made-up line in a copy of the plugin: the lint names it and exits 1."""
    copy = tmp_path / "plugin"
    for rel in ("ui-ux/lint.py", "ui-ux/homes.py", "ui-ux/questions.jsonl", "skills/hq_paths.py",
                "skills/ui-ux-rules/rules.py", "skills/ui-ux-rules/SKILL.md"):
        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
        (copy / rel).write_bytes((REPO / rel).read_bytes())
    (copy / "ui-ux" / "checks").mkdir()
    (copy / "skills" / "coordinate").mkdir()
    (copy / "skills" / "coordinate" / "run.py").write_text("# UI and UX line T2\n", encoding="utf-8")
    lines = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    keep = [r for r in lines if not {"Scan", "Probe"} & set(r["kinds"])]
    keep.append(rec("O9", ["Scan"], check="o9"))
    (copy / "ui-ux" / "lines.jsonl").write_text("\n".join(json.dumps(r) for r in keep) + "\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("HQ_ROOT", "TARGET_ROOT")}
    r = subprocess.run([sys.executable, str(copy / "ui-ux" / "lint.py")], capture_output=True, text=True,
                       env=env, cwd=str(tmp_path))
    assert r.returncode == 1, r.stdout
    assert "O9: a Scan line with no check file, checks/o9.py" in r.stdout
    assert "T6: a Report check line that no script in coordinate/ names" in r.stdout
    assert "Lines with no home for a kind (" in r.stdout and "O9" in r.stdout.split("Lines with no home")[1]


# --- the field rules ---------------------------------------------------------------------------


def test_a_note_must_be_text_and_a_check_belongs_only_on_a_scan_or_probe_line():
    lint = load(LINT, "ui_ux_lint_for_homes")
    probs = lint.lint_records([(1, rec("T4", ["Report check"], check="t4", note=""))])
    assert "T4: has a check but is not a Scan or Probe line" in probs
    assert "T4: note is not text" in probs
    assert lint.lint_records([(1, rec("T5", ["Report check"], note="Was Scan: a run script."))]) == []


def test_selfcheck_runs_the_homes_lint():
    sc = load(REPO / "scripts" / "selfcheck.py", "selfcheck_for_homes")
    got = sc.ui_ux_lint()
    assert all(not p.startswith("homes: rule file") for p in got)
    rules = set(sc.ui_ux_rules_lint())
    assert not rules & {p[len("homes: "):] for p in got}   # no problem said twice
    assert [p for p in got if p.startswith("homes: ")] == [
        "homes: " + p for p in homes.lint(DATA, hq=None, rules=False)[0]]


def test_selfcheck_passes_with_an_hq_checkout_that_lacks_the_screen_questions(tmp_path, monkeypatch):
    root = hq(tmp_path, "# No screen questions here yet.\n", "# None here either.\n")
    monkeypatch.setenv("HQ_ROOT", str(root))
    assert any("with no question in HQ" in p for p in homes.lint(DATA, rules=False)[0])   # lint.py reads HQ
    sc = load(REPO / "scripts" / "selfcheck.py", "selfcheck_stale_hq")
    assert [p for p in sc.ui_ux_lint() if p.startswith("homes: ")] == []
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "selfcheck.py")], capture_output=True, text=True,
                       env={**os.environ, "HQ_ROOT": str(root)}, cwd=str(REPO))
    assert r.returncode == 0, r.stdout + r.stderr
