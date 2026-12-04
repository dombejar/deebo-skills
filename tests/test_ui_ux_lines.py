"""The UI and UX list (ui-ux/lines.jsonl) and its lint (ui-ux/lint.py)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "ui-ux" / "lines.jsonl"
LINT = REPO / "ui-ux" / "lint.py"

GROUP_COUNTS = {
    "A": 26, "B": 12, "C": 22, "D": 6, "E": 7, "F": 13, "G": 7, "H": 10, "I": 15, "J": 19,
    "K": 14, "L": 18, "M": 14, "N": 8, "O": 8, "P": 13, "Q": 10, "R": 7, "S": 10, "T": 9,
}


def load_lint():
    spec = importlib.util.spec_from_file_location("ui_ux_lint", LINT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_lint(path):
    return subprocess.run(
        [sys.executable, "-I", str(LINT), str(path)], capture_output=True, text=True
    )


def good_line(**over):
    line = {
        "id": "A1",
        "group": "A",
        "group_name": "What a screen is for",
        "text": "A screen has one job.",
        "kinds": ["Ask", "Eye"],
        "fits": "All",
        "from": "house",
        "sure": ["H"],
    }
    line.update(over)
    return line


def write(tmp_path, records):
    path = tmp_path / "lines.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def expected_ids():
    ids = []
    for g, n in GROUP_COUNTS.items():
        nums = list(range(1, n + 1))
        if g == "P":  # the list has P13 before P12
            nums = nums[:11] + [13, 12]
        ids += [f"{g}{i}" for i in nums]
    return ids


# --- the real data file ---

def test_real_file_passes_lint():
    r = run_lint(DATA)
    assert r.returncode == 0, r.stdout + r.stderr


def test_real_file_holds_every_line_with_its_number():
    lines = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 248
    assert [l["id"] for l in lines] == expected_ids()
    for l in lines:
        assert l["id"].startswith(l["group"])


def test_real_file_words_copied_exactly():
    lines = {json.loads(l)["id"]: json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines()}
    assert lines["B11"]["text"] == (
        "The app shell is `100dvh`, with `100vh` only as a fallback for old browsers. "
        "Full width is `100%`, never `100vw`."
    )
    assert lines["Q7"]["kinds"] == ["Scan", "Ask", "Eye"]
    assert lines["K8"]["sure"] == ["R", "C"]
    assert lines["T2"]["kinds"] == ["Report check"]
    assert lines["T2"]["fits"] == "All"
    assert lines["S10"]["from"] == "house"
    assert lines["P13"]["from"] == (
        'Ver for the rule ("Delay first tooltip; subsequent peers instant"). '
        "The 400 is a house number, accepted on 2026-12-03."
    )


def test_real_file_has_no_private_marks():
    text = DATA.read_text(encoding="utf-8")
    assert "Dom" not in text
    assert "HQ #" not in text


# --- the lint ---

def test_lint_passes_a_good_file(tmp_path):
    r = run_lint(write(tmp_path, [good_line(), good_line(id="A2")]))
    assert r.returncode == 0, r.stdout


def test_lint_fails_on_number_used_twice_and_names_it(tmp_path):
    r = run_lint(write(tmp_path, [good_line(), good_line(id="A2"), good_line(id="A2")]))
    assert r.returncode == 1
    assert "A2" in r.stdout and "twice" in r.stdout


@pytest.mark.parametrize("field,label", [("kinds", "kind"), ("fits", "fit"), ("from", "source")])
@pytest.mark.parametrize("how", ["missing", "empty"])
def test_lint_fails_on_no_kind_fit_or_source(tmp_path, field, label, how):
    line = good_line()
    if how == "missing":
        del line[field]
    else:
        line[field] = [] if field == "kinds" else "  "
    r = run_lint(write(tmp_path, [line]))
    assert r.returncode == 1
    assert f"A1: no {label}" in r.stdout


def test_lint_fails_on_unknown_kind(tmp_path):
    r = run_lint(write(tmp_path, [good_line(kinds=["Ask", "Look"])]))
    assert r.returncode == 1
    assert "A1" in r.stdout and "Look" in r.stdout


def test_allowed_kinds_are_one_named_list():
    lint = load_lint()
    assert list(lint.KINDS) == ["Ask", "Rule", "Scan", "Probe", "Eye", "Person", "Report check"]


def test_lint_allows_every_named_kind(tmp_path):
    lint = load_lint()
    records = [good_line(id=f"A{i}", kinds=[k]) for i, k in enumerate(lint.KINDS, 1)]
    assert run_lint(write(tmp_path, records)).returncode == 0


def test_lint_fails_on_bad_fit_sure_and_id(tmp_path):
    records = [
        good_line(fits="Tablet"),
        good_line(id="A2", sure=["Z"]),
        good_line(id="B3"),  # id does not match its group
        good_line(id="A 4"),
    ]
    r = run_lint(write(tmp_path, records))
    assert r.returncode == 1
    for bit in ("Tablet", "Z", "B3", "A 4"):
        assert bit in r.stdout


def test_lint_fails_on_private_marks(tmp_path):
    r = run_lint(write(tmp_path, [good_line(**{"from": "Dom's list"}), good_line(id="A2", text="see HQ #12")]))
    assert r.returncode == 1
    assert "Dom" in r.stdout and "HQ #" in r.stdout


def test_lint_fails_on_a_line_that_is_not_json(tmp_path):
    path = tmp_path / "lines.jsonl"
    path.write_text(json.dumps(good_line()) + "\n{not json\n", encoding="utf-8")
    r = run_lint(path)
    assert r.returncode == 1
    assert "line 2" in r.stdout


def test_lint_takes_a_named_check_field_later(tmp_path):
    lint = load_lint()
    assert "check" in lint.OPTIONAL_FIELDS
    r = run_lint(write(tmp_path, [good_line(kinds=["Scan"], check="scan_transition_all")]))
    assert r.returncode == 0, r.stdout


def test_lint_fails_on_an_unknown_field(tmp_path):
    r = run_lint(write(tmp_path, [good_line(knds=["Ask"])]))
    assert r.returncode == 1
    assert "knds" in r.stdout


# --- hostile input: report, never crash ---

def assert_reported(r, bit):
    assert r.returncode == 1, r.stdout + r.stderr
    assert "Traceback" not in r.stderr, r.stderr
    assert bit in r.stdout


def test_lint_reports_a_file_that_is_not_utf8(tmp_path):
    path = tmp_path / "lines.jsonl"
    path.write_bytes(b"\xff\xfe" + json.dumps(good_line()).encode() + b"\n")
    assert_reported(run_lint(path), "UTF-8")


def test_lint_reports_deep_nesting(tmp_path):
    path = tmp_path / "lines.jsonl"
    path.write_text("[" * 100000 + "\n", encoding="utf-8")
    assert_reported(run_lint(path), "line 1")


def test_lint_reports_a_missing_file(tmp_path):
    lint = load_lint()
    probs = lint.lint_file(tmp_path / "nope.jsonl")
    assert probs and "no such file" in probs[0]


def test_lint_rejects_an_id_with_a_trailing_newline(tmp_path):
    r = run_lint(write(tmp_path, [good_line(), good_line(id="A1\n")]))
    assert_reported(r, "A1")


def test_lint_rejects_a_repeated_key(tmp_path):
    path = tmp_path / "lines.jsonl"
    rec = json.dumps(good_line())[:-1] + ', "kinds": ["Ask"]}'
    path.write_text(rec + "\n", encoding="utf-8")
    assert_reported(run_lint(path), "kinds")


def test_lint_keeps_a_line_separator_inside_text(tmp_path):
    path = tmp_path / "lines.jsonl"
    path.write_text(json.dumps(good_line(text="a b"), ensure_ascii=False) + "\n", encoding="utf-8")
    r = run_lint(path)
    assert r.returncode == 0, r.stdout


def test_lint_reports_a_lone_surrogate_in_an_id(tmp_path):
    path = tmp_path / "lines.jsonl"
    path.write_text(json.dumps(good_line())[:-1].replace('"A1"', '"A1\\ud800"') + "}\n", encoding="utf-8")
    assert_reported(run_lint(path), "line 1")


def test_lint_reports_deep_lists_inside_a_record(tmp_path):
    path = tmp_path / "lines.jsonl"
    rec = json.dumps(good_line())[:-1] + ', "check": ' + "[" * 1500 + "]" * 1500 + "}"
    path.write_text(rec + "\n", encoding="utf-8")
    r = run_lint(path)
    assert "Traceback" not in r.stderr, r.stderr[-500:]
