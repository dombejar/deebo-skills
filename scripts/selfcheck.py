#!/usr/bin/env python3
"""Self-check for the public deebo-skills plugin. No CI required. Exit 1 on any problem."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"

REQUIRED = [
    "box",
    "claude-accounts",
    "content-intake",
    "coordinate",
    "draft-chart",
    "drawing-set",
    "local-gpu-audio-transcription",
    "magician-catalog",
    "magician-mistakes-playbook",
    "ui-ux-rules",
    "verify-model",
    "walkthrough",
]

FORBIDDEN = [
    re.compile(r"Electra-?Azben", re.I),
    re.compile(r"\bAzben\b", re.I),
    re.compile(r"Grab N Give", re.I),
    re.compile(r"Asterozoa", re.I),
    re.compile(r"claude-az"),
    re.compile(r"\bABP\b"),
    re.compile(r"abp-brain", re.I),
    re.compile(r"accounts/abp", re.I),
    re.compile(r"\bRakzi\b", re.I),
    re.compile(r"health/coursework", re.I),
    re.compile(r"/home/box/box-setup"),
    re.compile(r"doppler run -p brain"),
    re.compile(r"deebos-pc", re.I),
    re.compile(r"~/\.claude-asterozoa"),
    re.compile(r"~/\.claude-abp"),
]

SECRET = [
    ("private key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY")),
    ("token", re.compile(
        r"\bgh[pousr]_[A-Za-z0-9]{30,}"
        r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
        r"|\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}"
        r"|\bAKIA[0-9A-Z]{16}\b"
        r"|\bxox[abprs]-[A-Za-z0-9\-]{10,}"
        r"|\btskey-[A-Za-z0-9\-]{10,}"
        r"|\bAIza[0-9A-Za-z_\-]{35}"
        r"|\bglpat-[A-Za-z0-9_\-]{20,}"
        r"|\bnpm_[A-Za-z0-9]{36}"
        r"|\bhf_[A-Za-z0-9]{30,}"
        r"|\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}"
        r"|\bBearer\s+[A-Za-z0-9._\-]{20,}")),
    ("password assignment", re.compile(r"(?i)\b(?:password|passwd)\s*[:=]\s*\S")),
]

SKIP_PARTS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv"}
# These files contain the secret *patterns* on purpose.
# Files that define or test secret patterns, or document refused shapes, are not findings.
PATTERN_FILES = {
    ROOT / "scripts" / "selfcheck.py",
    ROOT / "skills" / "claude-accounts" / "machines" / "check.py",
    ROOT / "skills" / "content-intake" / "scan.py",
    ROOT / "skills" / "content-intake" / "fetch.py",
    ROOT / "skills" / "content-intake" / "fetch_text.py",
    ROOT / "skills" / "content-intake" / "tests" / "test_scan.py",
    ROOT / "skills" / "content-intake" / "tests" / "test_fetch.py",
    ROOT / "skills" / "content-intake" / "tests" / "test_fetch_text.py",
    ROOT / "skills" / "coordinate" / "sheet.py",
    ROOT / "skills" / "coordinate" / "STATE.md",
    ROOT / "skills" / "coordinate" / "tests" / "test_sheet.py",
    ROOT / "skills" / "coordinate" / "tests" / "test_page.py",
    ROOT / "skills" / "walkthrough" / "review_pack.py",
    ROOT / "skills" / "walkthrough" / "tests" / "test_voice.py",
}


def iter_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        yield path


def ui_ux_lint() -> list[str]:
    """Run ui-ux/lint.py on the UI and UX list, and ui-ux/homes.py: every line has a home (ticket 201).
    The rule file's part of the homes is left to ui_ux_rules_lint, so no problem is said twice. HQ is not
    read here: a stale HQ checkout must not fail the plugin. HQ's own screen_questions.py checks the Ask
    lines, and `python ui-ux/lint.py` with HQ_ROOT set reads them on request."""
    lint_py = ROOT / "ui-ux" / "lint.py"
    spec = importlib.util.spec_from_file_location("ui_ux_lint", lint_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    homes_spec = importlib.util.spec_from_file_location("ui_ux_homes", ROOT / "ui-ux" / "homes.py")
    homes = importlib.util.module_from_spec(homes_spec)
    homes_spec.loader.exec_module(homes)
    return (mod.lint_file(mod.DEFAULT) + ["questions.jsonl: " + p for p in mod.lint_questions_file(mod.QUESTIONS)]
            + ["homes: " + p for p in homes.lint(mod.DEFAULT, hq=None, rules=False)[0]])


def ui_ux_rules_lint() -> list[str]:
    """Run the ui-ux-rules lint: its rule block must match the Rule lines of the list."""
    rules_py = SKILLS / "ui-ux-rules" / "rules.py"
    spec = importlib.util.spec_from_file_location("ui_ux_rules", rules_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.lint()


def main() -> int:
    probs = []

    for name in REQUIRED:
        skill = SKILLS / name / "SKILL.md"
        if not skill.is_file():
            probs.append(f"missing {skill.relative_to(ROOT)}")
            continue
        text = skill.read_text(encoding="utf-8")
        if not text.startswith("---"):
            probs.append(f"{skill.relative_to(ROOT)} has no frontmatter")

    for rel in (
        ".cursor-plugin/plugin.json",
        ".cursor-plugin/marketplace.json",
        ".claude-plugin/plugin.json",
        ".claude-plugin/marketplace.json",
        "plugin.json",
        "README.md",
        "LICENSE",
    ):
        if not (ROOT / rel).is_file():
            probs.append(f"missing {rel}")

    versions = {}
    for rel in (
        ".cursor-plugin/plugin.json",
        ".claude-plugin/plugin.json",
        "plugin.json",
        ".claude-plugin/marketplace.json",
        ".cursor-plugin/marketplace.json",
    ):
        path = ROOT / rel
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        name = data.get("name")
        if name != "deebo-skills":
            probs.append(f"{rel} name is {name!r}, expected 'deebo-skills'")
        if "marketplace" not in rel:
            versions[rel] = data.get("version")
        if "marketplace" in rel:
            plugins = data.get("plugins") or []
            if not plugins or plugins[0].get("name") != "deebo-skills":
                probs.append(f"{rel} plugin entry name is not deebo-skills")
    if len(set(versions.values())) > 1:
        probs.append(f"plugin versions differ: {versions}")

    for path in iter_files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(ROOT)
        if path.name != "selfcheck.py":
            for rx in FORBIDDEN:
                if rx.search(text):
                    for i, line in enumerate(text.splitlines(), 1):
                        if rx.search(line):
                            probs.append(f"{rel}:{i}: forbidden pattern {rx.pattern}")
                            break
        if path.resolve() in {p.resolve() for p in PATTERN_FILES}:
            continue
        # allow the documented env var name and example.com emails
        for kind, rx in SECRET:
            for i, line in enumerate(text.splitlines(), 1):
                if "ELEVENLABS_API_KEY" in line and kind == "token":
                    continue
                if rx.search(line):
                    # test fixtures that mention fake@example.com are not secrets
                    if "example.com" in line or "example.test" in line:
                        continue
                    if "github_pat_" in line and "A-Za-z0-9" in line:
                        continue
                    probs.append(f"{rel}:{i}: possible {kind}")

    probs += [f"ui-ux/lines.jsonl: {p}" for p in ui_ux_lint()]
    probs += [f"skills/ui-ux-rules/SKILL.md: {p}" for p in ui_ux_rules_lint()]

    if probs:
        print(f"{len(probs)} problem(s):")
        for p in probs:
            print(p)
        return 1
    print("selfcheck ok: %d skills, tree is clean" % len(REQUIRED))
    return 0


if __name__ == "__main__":
    sys.exit(main())
