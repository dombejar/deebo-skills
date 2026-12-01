"""Seam 2: the reference link check. Run from HQ: python -m pytest skills/content-intake/tests"""
import io
import contextlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import check_refs  # noqa: E402


class CheckRefs(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.skill = Path(self._tmp.name)
        refs = self.skill / "references"
        refs.mkdir()
        (refs / "a.md").write_text("see [c](c.md)")          # a reference citing another, from its own folder
        (refs / "b.md").write_text("plain")
        (refs / "c.md").write_text("plain")
        (refs / "d.md").write_text("nobody cites me")
        (self.skill / "tool.py").write_text("")
        self.write_skill("Use `references/a.md`, [b](references/b.md), [the tool](tool.py), "
                         "[web](https://example.com/x.md), [here](#checks) and references/gone.md.")

    def tearDown(self):
        self._tmp.cleanup()

    def write_skill(self, text):
        (self.skill / "SKILL.md").write_text(text)

    def run_main(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = check_refs.main([str(self.skill)])
        return code, buf.getvalue()

    def test_missing_reference_fails(self):
        missing, uncited = check_refs.check(self.skill)
        self.assertEqual(missing, ["SKILL.md: references/gone.md"])
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("MISSING  SKILL.md: references/gone.md", out)

    def test_uncited_reference_is_flagged_not_failed(self):
        self.write_skill("Use `references/a.md` and [b](references/b.md).")
        missing, uncited = check_refs.check(self.skill)
        self.assertEqual((missing, uncited), ([], ["references/d.md"]))
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("uncited  references/d.md", out)

    def test_missing_link_inside_a_reference_fails(self):
        (self.skill / "references" / "a.md").write_text("see [c](c.md) and [lost](lost.md)")
        self.write_skill("Use `references/a.md`.")
        missing, _ = check_refs.check(self.skill)
        self.assertEqual(missing, ["references/a.md: lost.md"])

    def test_the_real_skill_passes(self):
        missing, _ = check_refs.check(HERE.parent)
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()


