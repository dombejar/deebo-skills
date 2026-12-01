"""Reviewer briefs may read the diff. Codex ends with a verdict line."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "BUILD-RULES-template.md"
RUN = ROOT / "run.py"

# A reviewer brief that says any of these tells the reviewer not to read the diff.
# "do not execute" already covers "do not execute commands". A bare "no commands"
# is only a ban when it is its own sentence, so a note that names commands does not fail.
READ_BLOCK = (
    "do not run commands",
    "don't run commands",
    "dont run commands",
    "do not run any command",
    "do not run a command",
    "must not run commands",
    "never run commands",
    "cannot run commands",
    "can't run commands",
    "do not execute",
    "don't execute",
    "run no commands",
    "execute no commands",
    "do not open files",
    "don't open files",
    "do not read files",
    "don't read files",
    "told not to run commands",
    "without running a command",
    "without running commands",
)


def read_block(text):
    """The phrase that blocks a read, or None when the brief allows reads."""
    low = text.lower()
    for phrase in READ_BLOCK:
        if phrase in low:
            return phrase
    if re.search(r"(?:^|[.!?]\s+)no commands?[.!]?(?:\s|$)", low):
        return "no commands"
    return None


def _section(text, start):
    body = text.split(start, 1)[1]
    stop = body.find("\n## ")
    return body if stop < 0 else body[:stop]


def reviewer_briefs():
    """(where, text) for every reviewer brief in the coordinate skill."""
    found = []
    template = RULES.read_text(encoding="utf-8")
    found.append(("BUILD-RULES-template.md review", _section(template, "## Review\n")))
    for block in _section(template, "## Screen changes\n").split("\n- "):
        if "reviewer" in block.lower():
            found.append(("BUILD-RULES-template.md screen", block))
    for path in sorted(ROOT.glob("*.md")):
        if path.name == "BUILD-RULES-template.md":
            continue
        for para in path.read_text(encoding="utf-8").split("\n\n"):
            low = para.lower()
            if "reviewer brief" in low or "codex brief" in low or "every reviewer" in low:
                found.append((path.name, para))
    return found


class CodexBriefTests(unittest.TestCase):
    def test_a_brief_that_blocks_reads_is_refused(self):
        for sample in (
            "Report bugs only. Do not run commands.",
            "Don't run commands.",
            "Do not execute.",
            "No commands.",
            "A reviewer told not to run commands reads the saved diff.",
            "Do not open files.",
            "You must not run commands.",
            "Run no commands.",
            "Do not execute commands.",
        ):
            self.assertIsNotNone(read_block(sample), sample)
        self.assertIsNone(read_block(
            "You may run read-only commands. You must not edit a file, commit, or push."
        ))

    def test_the_codex_brief_may_read_and_ends_with_a_verdict(self):
        briefs = reviewer_briefs()
        self.assertGreaterEqual(len(briefs), 2)
        for where, text in briefs:
            self.assertIsNone(read_block(text), "%s blocks a read: %s" % (where, read_block(text)))
        review = next(text for where, text in briefs if where.endswith("review"))
        self.assertIn("timeout 900 codex --ask-for-approval never exec --sandbox read-only -C <your worktree> -", review)
        self.assertNotIn("exec --ask-for-approval", review)
        self.assertLess(review.index("--ask-for-approval never"), review.index(" exec --sandbox read-only"))
        self.assertIn("That flag is what keeps the run from stopping to ask.", review)
        self.assertLess(
            review.index("That flag is what keeps the run from stopping to ask."),
            review.index("`--sandbox read-only` lets the run read files"),
        )
        self.assertNotIn("workspace-write", review)
        self.assertNotIn("danger-full-access", review)
        for tool in ("git diff", "git log", "git show", "cat", "rg"):
            self.assertIn(tool, review)
        self.assertIn(
            "the test command on the `Tests:` line under `## This run` in the run folder's `BUILD-RULES.md`",
            review,
        )
        self.assertNotIn("this file names", review)
        self.assertNotIn("in your brief", review)
        self.assertIn("must not edit a file, commit, or push", review)
        self.assertIn("Findings: <list or none>; Unresolved: <n>", review)
        self.assertIn("An answer with no `Findings:` line is no verdict.", review)
        self.assertIn(
            "If Codex gives no verdict (usage limit, at capacity, empty output, no `Findings:` line, or any other reason), use one fresh Claude reviewer instead.",
            review,
        )
        self.assertIn("This stand-in is the planned backup.", review)
        self.assertLess(review.index("First, one fresh Claude"), review.index("Codex is second"))
        report = RULES.read_text(encoding="utf-8").split("## Report", 1)[1]
        self.assertIn("unresolved count", report.split("Codex:", 1)[1].split("\n", 1)[0])


def reviewers(*args):
    return subprocess.run([sys.executable, str(RUN), "reviewers", *args], capture_output=True, text=True)


class NoVerdictStaysTests(unittest.TestCase):
    def test_an_unresolved_count_does_not_replace_a_missing_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "t-1.md").write_text("Ticket: t-1 Fake\nCodex: no verdict ...; Unresolved: 0\n", encoding="utf-8")
            (folder / "t-2.md").write_text(
                "Ticket: t-2 Fake\nCodex: no verdict (usage limit); stand-in: pass; unresolved 0\n",
                encoding="utf-8",
            )
            (folder / "t-3.md").write_text("Ticket: t-3 Fake\nCodex: Findings: none; Unresolved: 0\n", encoding="utf-8")
            (folder / "t-4.md").write_text(
                "Ticket: t-4 Fake\nCodex: Findings: a double charge; Unresolved: 1\n",
                encoding="utf-8",
            )
            r = reviewers("--dir", d, "--rules", RULES)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Codex: ran 4, no verdict 2, found something 1", r.stdout)
            self.assertIn("Claude stand-in: ran 1, no verdict 0, found something 0", r.stdout)
            self.assertIn("Flag: Codex gave no verdict on t-1, t-2", r.stdout)
