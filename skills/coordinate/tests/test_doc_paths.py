"""Every command in the coordinate skill's docs opens from the plugin's folder (HQ #233).

A command names its script from `$C` (SKILL.md and the files it sends you to) or from
`<coordinate scripts>` (the build rules template). Both are the coordinate skill's folder
in the plugin. No doc sends a reader to an HQ copy of these scripts.
"""
import re
import unittest
from pathlib import Path

C = Path(__file__).resolve().parents[1]
DOCS = ("SKILL.md", "STATE.md", "FEATURE-MAP.md", "BUILD-RULES-template.md", "MODELS.md", "START-SIZE.md")
# START-SIZE.md records what ran on 2026-11-28 and 2026-11-29, in HQ, so its measured rows keep HQ's paths.
RULES = ("SKILL.md", "STATE.md", "FEATURE-MAP.md", "BUILD-RULES-template.md")
STALE = ("skills/coordinate/", "skills/walkthrough/", "skills/box/", "<plugin folder>", "<HQ>", "HQ repo", "$SKILL_DIR")
FOLDER = ("$C/", "<coordinate scripts>/")
SCRIPT = re.compile(r"\bpython3?(?: -I)? (<coordinate scripts>/\S+?\.py|\S+?\.py)\b")


def scripts(text):
    return SCRIPT.findall(text)


class DocPaths(unittest.TestCase):
    def test_every_script_is_named_from_the_skill_folder_and_opens(self):
        seen = 0
        for name in DOCS:
            for script in scripts((C / name).read_text(encoding="utf-8")):
                seen += 1
                folder = next((f for f in FOLDER if script.startswith(f)), None)
                self.assertIsNotNone(folder, "%s: %s is not named from $C or <coordinate scripts>" % (name, script))
                path = (C / script[len(folder):]).resolve()
                self.assertTrue(path.is_file(), "%s: %s does not open from the plugin (%s)" % (name, script, path))
        self.assertGreater(seen, 40)

    def test_no_rule_points_at_an_hq_copy(self):
        for name in RULES:
            text = (C / name).read_text(encoding="utf-8")
            for stale in STALE:
                self.assertNotIn(stale, text, "%s still says %s" % (name, stale))

    def test_the_template_fills_in_the_plugin_folder(self):
        text = (C / "BUILD-RULES-template.md").read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if l.startswith("- Coordinate scripts:"))
        self.assertIn("deebo-skills plugin", line)
        self.assertIn("`<coordinate scripts>/MODELS.md`", text)

    def test_the_finder_reads_both_folder_names(self):
        self.assertEqual(scripts("run `python -I $C/run.py size` then `python <coordinate scripts>/tier.py`"),
                         ["$C/run.py", "<coordinate scripts>/tier.py"])
        self.assertEqual(scripts("`python3 skills/coordinate/page.py build`"), ["skills/coordinate/page.py"])


if __name__ == "__main__":
    unittest.main()
