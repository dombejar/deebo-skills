"""hermes_link.py's link and undo, on a scratch folder (never the real Hermes home). Run from HQ:
    python -m pytest skills/content-intake/tests"""
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import hermes_link  # noqa: E402


class HermesLink(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.src, self.dst = root / "hq" / "content-intake", root / "hermes" / "skills" / "content-intake"
        self.src.mkdir(parents=True)
        (self.src / "SKILL.md").write_text("x")
        self.dst.parent.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_link_then_undo_leaves_the_skill(self):
        self.assertEqual(hermes_link.link(self.src, self.dst), "linked")
        self.assertTrue((self.dst / "SKILL.md").is_file())
        self.assertEqual(hermes_link.link(self.src, self.dst), "ok")
        self.assertEqual(hermes_link.unlink(self.src, self.dst), "removed")
        self.assertFalse(self.dst.exists())
        self.assertTrue((self.src / "SKILL.md").is_file())
        self.assertEqual(hermes_link.unlink(self.src, self.dst), "missing")

    def test_main_links_both_profiles_then_undoes(self):
        home, args = self.dst.parent.parent, ["--home", str(self.dst.parent.parent), "--src", str(self.src)]
        (home / "profiles" / "personalfinance" / "skills").mkdir(parents=True)
        self.assertEqual(hermes_link.main(["--check", *args]), 1)
        self.assertEqual(hermes_link.main(args), 0)
        self.assertTrue((home / "profiles/personalfinance/skills/content-intake/SKILL.md").is_file())
        self.assertEqual(hermes_link.main(["--check", *args]), 0)
        self.assertEqual(hermes_link.main(["--undo", *args]), 0)
        self.assertFalse(self.dst.exists())

    def test_wrong_home_makes_no_folders(self):
        args = ["--home", str(self.dst.parent.parent), "--src", str(self.src)]
        self.assertEqual(hermes_link.main(args), 1)  # personalfinance's folder is missing
        self.assertFalse((self.dst.parent.parent / "profiles").exists())
        hermes_link.main(["--undo", *args])

    def test_refuses_to_link_a_worktree_copy(self):
        with unittest.mock.patch.object(Path, "is_file", return_value=True):
            self.assertEqual(hermes_link.main(["--home", str(self.dst.parent.parent)]), 1)
        self.assertFalse(self.dst.exists())

    def test_never_touches_a_real_folder(self):
        self.dst.mkdir()
        (self.dst / "keep.md").write_text("old")
        self.assertEqual(hermes_link.link(self.src, self.dst), "wrong")
        self.assertEqual(hermes_link.unlink(self.src, self.dst), "wrong")
        self.assertTrue((self.dst / "keep.md").is_file())


if __name__ == "__main__":
    unittest.main()


