"""The method copies in skills/ui-ux-rules/method: outside text, each with its license and a "changed by us" note.

A copy may teach a method. It may not tell an agent to run an installer, sign in, turn on a hook,
or write to a settings file, and it holds no script. Hidden characters pass only when the note explains them.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
METHOD = REPO / "skills" / "ui-ux-rules" / "method"
SKILL = REPO / "skills" / "ui-ux-rules" / "SKILL.md"
DATA = REPO / "ui-ux" / "lines.jsonl"

NOT_COPIES = {"README.md", "NOTICE.md"}
SOURCES = {
    "emil-kowalski": {
        "url": "https://github.com/emilkowalski/skills",
        "license": "MIT",
        "files": {"mobile-native", "fix-layout-shift", "fix-layout-shift-catalog", "animate", "animate-recipes",
                  "break-ui", "break-ui-catalog", "review-animations", "review-animations-standards"},
    },
    "impeccable": {
        "url": "https://github.com/pbakaus/impeccable",
        "license": "Apache-2.0",
        "files": {"shape", "distill", "critique", "harden", "clarify", "onboard", "optimize", "delight",
                  "critique-rubric", "adapt", "audit", "polish", "layout", "typeset", "colorize", "animate",
                  "craft-floor", "ios", "android"},
    },
}
FROM_EHMO = {"ios", "android"}  # impeccable took these two from ehmo's platform-design-skills (MIT)

NOTE_START = "> **Changed by us.**"

# A step an agent must not be told to take. Each pattern names what it catches.
STEPS = [
    ("installer", r"\bnpx\b|\bnpm (?:i|install|exec|run)\b|\bpnpm\b|\byarn (?:add|dlx)\b|\bbunx\b|\bpip3? install\b"
                  r"|\bbrew install\b|\bapt(?:-get)? install\b|\bcurl\s|\bwget\s|\binstaller\b|/plugin (?:install|marketplace)"
                  r"|\bskills@|\binstall (?:it|this|the|our) (?:skill|plugin|cli|extension|tool|hooks?)\b"),
    ("sign-in", r"\b(?:sign|log)[ -]?in (?:to|with|first|themselves|yourself)\b|\bimpeccable (?:init|login|auth)\b|\bapi[ -]key\b"
                r"|\bsave (?:that|the|their) (?:sign-in |signed-in |login )?state\b"),
    ("hook", r"\b(?:enable|turn on|install|add|register|wire up)\b[^.\n]{0,30}\bhooks?\b(?! *\()"
             r"|\bPreToolUse\b|\bPostToolUse\b|\bSessionStart\b|\bUserPromptSubmit\b"),
    ("settings", r"\.claude/|settings\.json|settings\.local|\bsettings files?\b|\badb\b|\bsimctl\b|\bdefaults write\b"
                 r"|--remote-debugging-port|\btelemetry\b|\bupdate check\b"),
    ("device", r"0\.0\.0\.0|chrome://|\bUSB\b|\bremote (?:debugging|devtools)\b|\bweb inspector\b"
               r"|\b(?:by|on) (?:the machine's |its )?(?:LAN |local )?IP\b|\bbuild and (?:install|run)\b"
               r"|\binstall (?:it |the app )?on (?:a|the|your) (?:device|phone|emulator)\b"),
    ("package change", r"\bupgrad(?:e|ing)\b|\b(?:npm|pnpm|yarn) (?:update|upgrade|up)\b"
                       r"|\bbump (?:the )?(?:version|package|dependenc)"),
    ("script", r"<script\b|^#!|^\s*\$ \S|```(?:bash|sh|shell|zsh|fish|console|powershell|ps1|pwsh|cmd|bat)\b"
               r"|\{\{\s*[a-z_]+\s*\}\}|\.impeccable/|(?<![\w/])scripts/[\w.-]+\.\w+|\bnode \S+\.c?m?js\b"
               r"|\bpython3? \S+\.py\b|\.cjs\b|\.mjs\b"),
]
STEP_RX = [(name, re.compile(rx, re.I | re.M)) for name, rx in STEPS]

# A pointer to a maker's file that is not in the plugin, or a rule about how the agent itself must run or reply.
LEFTOVERS = [
    ("maker file", r"\bPRODUCT\.md\b|\bDESIGN\.md\b|\bnew-work(?:\.md)?\b|\badapt\.native\b|\baudit\.native\b|\blive\.md\b"),
    ("agent control", r"\bsub-?agents?\b|structured question tool|\bthe last thing in the response\b"
                      r"|\bwithheld until the user answers\b|\bwhen this skill is first invoked\b"
                      r"|\bQuestions skipped\b|\bdelegated run\b|\bfinal-question gate\b|\bincomplete run\b"),
    ("conduct", r"\bdecline\b|\btell the user\s*:|\bI'll apply\b|\bonly when asked\b|\bon request\b"
                r"|\bdon't write the\b|\breport and stop\b|\brunning, and stop\b|\bask me to\b"),
]
LEFTOVER_RX = [(name, re.compile(rx, re.I)) for name, rx in LEFTOVERS]

ZERO_WIDTH_OR_BIDI = set(range(0x200B, 0x2010)) | set(range(0x202A, 0x202F)) | set(range(0x2060, 0x2070)) \
    | {0x00AD, 0x034F, 0x061C, 0x180E, 0xFEFF} | set(range(0xFE00, 0xFE10)) | set(range(0xE0000, 0xE0080)) \
    | set(range(0xE0100, 0xE01F0))


def copies():
    return sorted(p for p in METHOD.rglob("*.md") if p.name not in NOT_COPIES)


def split_note(text):
    """The "changed by us" note (the opening quote block) and the copied body after it."""
    lines = text.split("\n")
    end = 0
    while end < len(lines) and lines[end].startswith(">"):
        end += 1
    return "\n".join(lines[:end]), "\n".join(lines[end:])


def step_problems(body):
    """Each forbidden step in the copied body, as (kind, line number, line)."""
    found = []
    for i, line in enumerate(body.split("\n"), 1):
        for name, rx in STEP_RX:
            if rx.search(line):
                found.append((name, i, line.strip()[:120]))
    return found


def leftovers(body):
    """Each pointer to a maker's missing file, and each rule on how the agent runs or replies, as (kind, line, text)."""
    return [(name, i, line.strip()[:120]) for i, line in enumerate(body.split("\n"), 1)
            for name, rx in LEFTOVER_RX if rx.search(line)]


def hidden(text):
    """Every hidden code point in the text, as U+XXXX: zero-width, bidi controls, format and private-use characters,
    odd spaces, and variation selectors."""
    out = set()
    for ch in text:
        cp = ord(ch)
        cat = unicodedata.category(ch)
        if ch in "\n\t":
            continue
        if cp in ZERO_WIDTH_OR_BIDI or cat in ("Cf", "Co", "Cs", "Cc") or (cat == "Zs" and ch != " "):
            out.add(f"U+{cp:04X}")
    return out


def unexplained_hidden(text):
    note, _ = split_note(text)
    explained = set(re.findall(r"U\+[0-9A-F]{4,6}", note))
    return sorted(hidden(text) - explained)


def rule_ids():
    return {json.loads(l)["id"] for l in DATA.read_text(encoding="utf-8").split("\n") if l.strip()}


# --- the copies -------------------------------------------------------------------------------


def test_the_copies_are_the_taken_files_and_nothing_else():
    got = {(p.parent.name, p.stem) for p in copies()}
    want = {(src, f) for src, s in SOURCES.items() for f in s["files"]}
    assert got == want


def test_no_copy_is_a_skill_file_the_plugin_would_load():
    for p in METHOD.rglob("*"):
        assert p.name != "SKILL.md", p
    for p in copies():
        assert not p.read_text(encoding="utf-8").startswith("---"), p.name


@pytest.mark.parametrize("path", copies(), ids=lambda p: f"{p.parent.name}/{p.name}")
def test_each_copy_has_its_license_beside_it_and_a_changed_by_us_note(path):
    src = SOURCES[path.parent.name]
    text = path.read_text(encoding="utf-8")
    note, body = split_note(text)
    assert text.startswith(NOTE_START), "the note comes first"
    assert (path.parent / "LICENSE").is_file()
    assert src["url"] in note
    assert re.search(r"commit `[0-9a-f]{40}`", note), "the commit we read"
    assert f"License: {src['license']}" in note
    assert "`LICENSE`" in note
    assert re.search(r"We changed it:\n(> - .+\n?)+", note), "a list of what we changed"
    assert body.strip(), "the copied text follows the note"
    ids = re.search(r"Explains rules: (.+)", note)
    assert ids, "the rule numbers it explains"
    named = re.findall(r"\b[A-T]\d+\b", ids[1])
    assert named and set(named) <= rule_ids(), named
    if path.parent.name == "impeccable":
        assert "`NOTICE.md`" in note
        assert "Copyright 2025 Paul Bakaus" in note
    if path.stem in FROM_EHMO and path.parent.name == "impeccable":
        assert "https://github.com/ehmo/platform-design-skills" in note
        assert "`LICENSE-platform-design-skills`" in note


def test_the_license_files_are_whole():
    apache = (METHOD / "impeccable" / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in apache and "Version 2.0, January 2004" in apache
    assert "END OF TERMS AND CONDITIONS" in apache
    assert "Copyright 2025 Paul Bakaus" in apache
    notice = (METHOD / "impeccable" / "NOTICE.md").read_text(encoding="utf-8")
    assert "ehmo" in notice and "platform-design-skills" in notice
    for lic in (METHOD / "emil-kowalski" / "LICENSE", METHOD / "impeccable" / "LICENSE-platform-design-skills"):
        mit = lic.read_text(encoding="utf-8")
        assert mit.startswith("MIT License") and "The above copyright notice and this permission notice" in mit
    assert "Emil Kowalski" in (METHOD / "emil-kowalski" / "LICENSE").read_text(encoding="utf-8")


@pytest.mark.parametrize("path", copies(), ids=lambda p: f"{p.parent.name}/{p.name}")
def test_no_copy_holds_an_install_sign_in_hook_settings_step_or_a_script(path):
    _, body = split_note(path.read_text(encoding="utf-8"))
    assert step_problems(body) == []


@pytest.mark.parametrize("path", copies(), ids=lambda p: f"{p.parent.name}/{p.name}")
def test_no_copy_points_to_a_missing_maker_file_or_tells_the_agent_how_to_run(path):
    _, body = split_note(path.read_text(encoding="utf-8"))
    assert leftovers(body) == []


@pytest.mark.parametrize("line", [
    "If PRODUCT.md has a `## Users` section, read it.",
    "Follow new-work.md through visual authority.",
    "When a sub-agent tool is available and permitted, run these independently.",
    "Use the structured question tool when available.",
    "The question is the LAST thing in the response.",
    "Carry the literal line `Questions skipped: <reason>`.",
    "Skipping is allowed on a read-only or delegated run.",
    "If asked to review general code, decline and point to a general review skill.",
    "If the request fails this gate, say so plainly and don't write the animation.",
    "List them all, propose a fix for each, then stop. Fix only when asked.",
    "### Phase 5 — Report and stop",
    "After presenting the summary, tell the user:",
    "> You can ask me to run these one at a time.",
])
def test_the_leftover_check_catches_a_maker_pointer_or_an_agent_rule(line):
    assert leftovers(line), line


def test_no_script_file_in_the_method_folder():
    for p in METHOD.rglob("*"):
        if p.is_file():
            assert p.suffix in ("", ".md"), p
            assert not p.read_bytes().startswith(b"#!"), p


@pytest.mark.parametrize("path", sorted(p for p in METHOD.rglob("*") if p.is_file()),
                         ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_hidden_character_is_explained(path):
    text = path.read_text(encoding="utf-8")
    if path.name in NOT_COPIES or path.suffix != ".md":
        assert hidden(text) == set(), path.name
    else:
        assert unexplained_hidden(text) == []


def test_the_rule_file_points_to_each_copy():
    skill = SKILL.read_text(encoding="utf-8")
    for p in copies():
        rel = p.relative_to(SKILL.parent).as_posix()
        assert f"({rel})" in skill, rel
    readme = (METHOD / "README.md").read_text(encoding="utf-8")
    for p in copies():
        assert f"({p.relative_to(METHOD).as_posix()})" in readme, p.name


# --- the checks catch what they should ---------------------------------------------------------


@pytest.mark.parametrize("line", [
    "Run `npx skills@latest add someone/skills`.",
    "npm install the-tool",
    "Download and run the installer.",
    "/plugin marketplace add someone/skills",
    "Sign in to your account first.",
    "If there's no way in, ask the user to sign in themselves and save that state.",
    "Run `impeccable init` to set up.",
    "Turn on the hooks so the check runs on every edit.",
    "Add a PostToolUse entry.",
    "Write it into .claude/settings.json.",
    "`adb shell settings put system font_scale 1.3`",
    "Launch it with --remote-debugging-port=9222.",
    "```bash",
    "$ node shifts.cjs run",
    "<script>alert(1)</script>",
    "Run `{{scripts_path}}/impeccable detect`.",
    "#!/usr/bin/env node",
    "Use [scripts/shifts.cjs](scripts/shifts.cjs).",
    "Connect the phone over USB, run the dev server on `0.0.0.0`.",
    "Open it by the machine's LAN IP.",
    "Android: `chrome://inspect`.",
    "Use Safari's Web Inspector or Chrome remote debugging.",
    "Turn on USB debugging on the phone.",
    "Build and install, then capture every device class.",
    "Install the app on a device first.",
    "On versions before 14.2, upgrade to 14.2+.",
    "Run `npm update motion`.",
])
def test_the_step_check_catches_a_forbidden_line(line):
    assert step_problems(line), line


@pytest.mark.parametrize("line", [
    "A `useIsTouchDevice()` hook is the wrong tool.",
    "The header shows \"Sign in\", then swaps to an avatar.",
    "Test it as an installed web app.",
    "```css",
    "<motion.div animate={{ x: 100 }} />",
    "rAF animations stutter while the browser loads/scripts/paints.",
    "A person can test on a real phone, with the phone browser's own tools.",
    "Screenshots come from the emulator or a real device, never a browser.",
])
def test_the_step_check_leaves_method_text_alone(line):
    assert step_problems(line) == [], line


def test_the_hidden_check_finds_zero_width_and_bidi_and_takes_a_note():
    bare = "> **Changed by us.** Hidden characters: none.\n\nab\u200bc and \u202eevil"
    assert unexplained_hidden(bare) == ["U+200B", "U+202E"]
    noted = "> **Changed by us.** Hidden characters: U+200B, U+202E, each explained.\n\nab\u200bc \u202e"
    assert unexplained_hidden(noted) == []
    assert hidden("plain text, emoji \U0001F600, accents é") == set()


# --- numbers agree with the list ---------------------------------------------------------------

# (list line, words of that line, copy, words the copy must hold). Each pair names the same thing.
AGREE = [
    ("I3", "a press 100 to 160 ms", "impeccable/animate.md", "| 100–160 ms | immediate feedback"),
    ("I3", "a dropdown 150 to 250", "impeccable/animate.md", "| 150–250 ms | a dropdown"),
    ("I3", "a dialog or a sheet 200 to 500", "impeccable/animate.md", "| 200–500 ms | a dialog, a sheet"),
    ("I3", "all else under 300", "impeccable/animate.md", "| under 300 ms |"),
    ("I3", "a dropdown 150 to 250", "emil-kowalski/animate.md", "| Dropdowns, selects | 150–250ms |"),
    ("H4", "100 to 160 ms", "emil-kowalski/animate.md", "| Button press feedback | 100–160ms |"),
    ("I9", "30 to 80 ms apart", "emil-kowalski/animate.md", "30–80ms stagger"),
    ("J17", "45 to 75 characters", "impeccable/craft-floor.md", "body measure 45–75ch"),
    ("J17", "45 to 75 characters", "impeccable/typeset.md", "45–75ch range"),
    ("K8", "never tighter than -0.04 em", "impeccable/craft-floor.md", "Tracking stops at -0.04em"),
    ("B2", "3 to 5 sections", "impeccable/ios.md", "Tab bar for 3–5 top-level sections"),
    ("H1", "44 on a phone", "impeccable/android.md", "**44×44 dp minimum**"),
    ("H3", "16 or more on a phone", "emil-kowalski/mobile-native.md", "Input font size 16px at the minimum"),
    ("D6", "30 to 40% more width", "impeccable/harden.md", "30-40% space budget"),
    ("G1", "under 0.1", "impeccable/optimize.md", "CLS < 0.1"),
    ("F12", "300 ms", "impeccable/harden.md", "debounce(handleSearch, 300)"),
    ("P12", "3 to 7 steps", "impeccable/onboard.md", "3-7 steps max per tour"),
]
# Numbers the copies gave before we fitted them to the list. None may come back in a copied body.
GONE = [
    ("impeccable/animate.md", "500–800 ms"),
    ("impeccable/animate.md", "100-150 ms"),
    ("impeccable/craft-floor.md", "65-75ch"),
    ("impeccable/ios.md", "2–5 top-level"),
    ("impeccable/android.md", "48×48 dp minimum"),
    ("emil-kowalski/animate-recipes.md", "clip-path 600ms"),
]


def list_text():
    return {r["id"]: r["text"] for r in map(json.loads, filter(str.strip, DATA.read_text(encoding="utf-8").split("\n")))}


@pytest.mark.parametrize("line, words, copy, phrase", AGREE, ids=[f"{a[0]}-{a[2]}" for a in AGREE])
def test_a_copy_gives_the_lists_number(line, words, copy, phrase):
    assert words in list_text()[line]
    _, body = split_note((METHOD / copy).read_text(encoding="utf-8"))
    assert phrase in body


@pytest.mark.parametrize("copy, old", GONE, ids=[f"{c}-{o}" for c, o in GONE])
def test_a_number_we_fitted_to_the_list_is_gone_from_the_copy_and_named_in_its_note(copy, old):
    note, body = split_note((METHOD / copy).read_text(encoding="utf-8"))
    assert old not in body
    assert re.search(r"to match list line [A-T]\d+|because list line [A-T]\d+", note)
