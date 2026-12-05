"""The design review fits the app (ticket 196): its size, its design file, its question list.

Run: python -m pytest ui-ux/tests/test_review.py
"""
import ast
import json
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parent.parent
REPO = UI.parent
sys.path.insert(0, str(UI))

import lint  # noqa: E402
import review  # noqa: E402

LINES = UI / "lines.jsonl"
QUESTIONS = UI / "questions.jsonl"
WALK = REPO / "skills" / "walkthrough" / "walkthrough.py"
PERSON = re.compile(r"\b(?:Dom|he|she|him|his|her|hers)\b", re.I)


def rows(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def png(path, width, height=100):
    """A real PNG of that size, made with the standard library."""
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


def run(*args):
    return subprocess.run([sys.executable, str(UI / "review.py")] + [str(a) for a in args],
                          capture_output=True, text=True, cwd=str(REPO))


def project(tmp, **fields):
    """A stand-in project: ui-ux.json with these fields, and the files it names."""
    d = tmp / "app"
    d.mkdir()
    if "design_file" in fields:
        (d / fields["design_file"]).parent.mkdir(parents=True, exist_ok=True)
        (d / fields["design_file"]).write_text('{"scales": {"space": [4, 8, 16]}}', encoding="utf-8")
    for pic in fields.get("pictures", []):
        (d / pic).parent.mkdir(parents=True, exist_ok=True)
        png(d / pic, 375)
    if "questions" in fields:
        (d / fields["questions"]).parent.mkdir(parents=True, exist_ok=True)
        (d / fields["questions"]).write_text(
            "# Our questions\n\n- Does the home screen show the next booking first?\n"
            "2. Is the brand teal used only for actions?\nA note that is not a question.\n", encoding="utf-8")
    (d / "ui-ux.json").write_text(json.dumps(fields), encoding="utf-8")
    return d


# --- the house list and the lint ---------------------------------------------------------------

def test_every_eye_line_has_one_house_question():
    eye = [r["id"] for r in rows(LINES) if "Eye" in r["kinds"]]
    asked = [q["line"] for q in rows(QUESTIONS)]
    assert sorted(asked) == sorted(eye)
    assert lint.lint_questions_file(QUESTIONS, LINES) == []


def test_the_house_list_names_no_person():
    for q in rows(QUESTIONS):
        assert not PERSON.search(q["question"]), q


def test_the_lint_fails_when_an_eye_line_has_no_question(tmp_path):
    qs = [q for q in rows(QUESTIONS) if q["line"] != "A3"]
    f = tmp_path / "questions.jsonl"
    f.write_text("".join(json.dumps(q) + "\n" for q in qs), encoding="utf-8")
    probs = lint.lint_questions_file(f, LINES)
    assert any("A3" in p and "no reviewer question" in p for p in probs), probs


def test_the_lint_fails_on_a_bad_question(tmp_path):
    base = rows(QUESTIONS)
    cases = {
        "not an Eye line": base + [{"line": "B2", "question": "Is the bar short?"}],
        "not in the list": base + [{"line": "Z9", "question": "Is it fine?"}],
        "asked twice": base + [base[0]],
        "does not end": [dict(q, question=q["question"].rstrip("?")) if q["line"] == "A1" else q for q in base],
        "names a person": [dict(q, question="Would Dom like it?") if q["line"] == "A1" else q for q in base],
        "unknown field": [dict(q, owner="x") if q["line"] == "A1" else q for q in base],
    }
    for want, qs in cases.items():
        f = tmp_path / "questions.jsonl"
        f.write_text("".join(json.dumps(q) + "\n" for q in qs), encoding="utf-8")
        probs = lint.lint_questions_file(f, LINES)
        assert any(want in p for p in probs), (want, probs)


def test_the_lint_reports_a_line_id_that_is_not_text(tmp_path):
    f = tmp_path / "questions.jsonl"
    f.write_text("".join(json.dumps(q) + "\n" for q in rows(QUESTIONS)) + json.dumps({"line": ["A1"], "question": "Is it?"}) + "\n",
                 encoding="utf-8")
    probs = lint.lint_questions_file(f, LINES)
    assert any("not text" in p for p in probs), probs


def test_the_lint_command_reads_the_question_list(tmp_path):
    r = subprocess.run([sys.executable, str(UI / "lint.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    assert "questions.jsonl" in r.stdout


# --- the brief -----------------------------------------------------------------------------------

def test_the_sizes_come_from_the_walkthrough():
    tree = ast.parse(WALK.read_text(encoding="utf-8"))
    sizes = next(ast.literal_eval(n.value) for n in tree.body
                 if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "SIZES")
    assert review.sizes() == {"phone": sizes["phone"], "desk": sizes["desktop"]}


def test_a_phone_app_gets_phone_size_pictures(tmp_path):
    d = project(tmp_path, app="phone")
    shots = [png(tmp_path / "home-empty.png", 375), png(tmp_path / "home-full@2x.png", 750, 1624)]
    r = run("--project", d, "--shot", shots[0], "--shot", shots[1])
    assert r.returncode == 0, r.stderr
    assert "Size: phone, 375x812" in r.stdout
    for s in shots:
        assert str(s) in r.stdout


def test_a_picture_at_the_wrong_size_is_refused(tmp_path):
    d = project(tmp_path, app="phone")
    r = run("--project", d, "--shot", png(tmp_path / "desk.png", 1440, 900))
    assert r.returncode != 0
    assert "375" in r.stderr and "desk.png" in r.stderr


def test_a_desk_app_gets_desk_size(tmp_path):
    d = project(tmp_path, app="desk")
    r = run("--project", d, "--shot", png(tmp_path / "list.png", 1440, 900))
    assert r.returncode == 0, r.stderr
    assert "Size: desk, 1440x900" in r.stdout


def test_app_on_the_command_line_wins(tmp_path):
    d = project(tmp_path, app="desk")
    assert "Size: phone, 375x812" in run("--project", d, "--app", "phone").stdout


def test_an_app_with_no_kind_is_refused(tmp_path):
    d = project(tmp_path)
    r = run("--project", d)
    assert r.returncode != 0
    assert "--app" in r.stderr


def test_the_design_file_and_pictures_reach_the_reviewer(tmp_path):
    d = project(tmp_path, app="phone", design_file="design/tokens.json", pictures=["refs/home.png"])
    r = run("--project", d)
    assert r.returncode == 0, r.stderr
    assert str(d / "design" / "tokens.json") in r.stdout
    assert str(d / "refs" / "home.png") in r.stdout
    assert "design file: follows" in r.stdout  # the reviewer is told how to say if the screen follows it


def test_no_design_file_says_so(tmp_path):
    r = run("--project", project(tmp_path, app="phone"))
    assert "Design file: none" in r.stdout
    assert "design file: none" in r.stdout


def test_a_project_with_its_own_questions_gets_them(tmp_path):
    d = project(tmp_path, app="phone", questions="review/questions.md")
    r = run("--project", d)
    assert r.returncode == 0, r.stderr
    assert "Q1: Does the home screen show the next booking first?" in r.stdout
    assert "Q2: Is the brand teal used only for actions?" in r.stdout
    assert "not a question" not in r.stdout
    assert "A1:" not in r.stdout


def test_a_project_with_none_gets_the_house_list_for_its_kind(tmp_path):
    phone = run("--project", project(tmp_path, app="phone")).stdout
    assert "A1: " + next(q["question"] for q in rows(QUESTIONS) if q["line"] == "A1") in phone
    assert "B1:" in phone and "H9:" in phone       # phone lines
    assert "S3:" not in phone and "S10:" not in phone  # desk lines
    desk = run("--app", "desk").stdout
    assert "S3:" in desk and "B1:" not in desk
    fits = {r["id"]: r["fits"] for r in rows(LINES)}
    # no design file and no reference pictures, so T3 and A20 are left out
    want = sum(1 for q in rows(QUESTIONS) if fits[q["line"]] in ("All", "Phone") and q["line"] not in ("T3", "A20"))
    assert len(re.findall(r"^[A-Z]\d+: ", phone.split("## Questions")[1], re.M)) == want


def test_the_design_file_question_is_asked_only_when_there_is_a_design_file(tmp_path):
    assert "\nT3: " not in run("--app", "phone").stdout
    d = project(tmp_path, app="phone", design_file="design/tokens.json")
    assert "\nT3: Does the screen follow the project's design file?" in run("--project", d).stdout


def test_the_pictures_question_is_asked_only_when_there_are_reference_pictures(tmp_path):
    assert "\nA20: " not in run("--app", "phone").stdout
    d = project(tmp_path, app="phone", pictures=["refs/home.png"])
    assert "\nA20: " in run("--project", d).stdout


def test_a_question_the_pictures_cannot_answer_is_report_only():
    desk = run("--app", "desk").stdout
    assert re.search(r"^S10: .+\(report-only\)$", desk, re.M), desk


def test_the_verdict_example_gives_one_answer_a_line():
    out = run("--app", "phone").stdout
    assert "(or:" not in out and "<new, older or report-only>" not in out


def test_a_question_file_with_no_question_is_refused(tmp_path):
    d = project(tmp_path, app="phone", questions="review/questions.md")
    (d / "review" / "questions.md").write_text("Just notes.\n", encoding="utf-8")
    r = run("--project", d)
    assert r.returncode != 0
    assert "no question" in r.stderr


def test_a_tower_ticket_gets_the_four_dom_check_questions(tmp_path):
    r = run("--app", "phone", "--tower")
    assert r.returncode == 0, r.stderr
    found = re.findall(r"^(DC\d): (.+)$", r.stdout, re.M)
    assert [k for k, _ in found] == ["DC1", "DC2", "DC3", "DC4"]
    for _, q in found:
        assert not PERSON.search(q), q


def test_an_app_screen_ticket_gets_no_dom_check_questions(tmp_path):
    r = run("--project", project(tmp_path, app="phone"))
    assert "DC1" not in r.stdout
    assert "Dom check: not the Tower" in r.stdout


def test_the_brief_names_no_person(tmp_path):
    r = run("--app", "phone", "--tower")
    assert not PERSON.search(r.stdout.replace("Dom check", "")), r.stdout


def test_the_brief_goes_to_a_file(tmp_path):
    out = tmp_path / "t196-brief.md"
    r = run("--app", "phone", "--out", out)
    assert r.returncode == 0, r.stderr
    assert "Size: phone, 375x812" in out.read_text(encoding="utf-8")
    assert str(out) in r.stdout


# --- round 2 -----------------------------------------------------------------------------------

def test_the_brief_folder_is_made_when_it_is_missing(tmp_path):
    out = tmp_path / "run" / "design" / "t-7.brief.md"
    r = run("--app", "phone", "--out", out)
    assert r.returncode == 0, r.stderr
    assert out.is_file()


def test_a_quoted_or_bold_project_question_is_read(tmp_path):
    d = project(tmp_path, app="phone", questions="review/questions.md")
    (d / "review" / "questions.md").write_text("> Is the price shown first?\n- **Is the map quiet?**\n", encoding="utf-8")
    out = run("--project", d).stdout
    assert "Q1: Is the price shown first?" in out and "Q2: Is the map quiet?" in out


def test_a_tower_picture_is_phone_size_even_for_a_desk_app(tmp_path):
    d = project(tmp_path, app="desk")
    tower = png(tmp_path / "tower.png", 375, 812)
    assert run("--project", d, "--tower", "--shot", tower).returncode == 0
    r = run("--project", d, "--shot", tower)
    assert r.returncode != 0 and "1440" in r.stderr
