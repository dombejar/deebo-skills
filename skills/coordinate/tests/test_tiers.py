"""Test tiers (ticket 200): a script reads a ticket's changed files and names its test tier. The builder does not choose.

Run: python -m pytest skills/coordinate/tests/test_tiers.py
The stand-in app is tests/fixtures/stand-in-tiers. Its data is made up.
"""
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

COORD = Path(__file__).resolve().parent.parent
REPO = COORD.parent.parent
TIER = COORD / "tier.py"
RULES = COORD / "BUILD-RULES-template.md"
APP = Path(__file__).resolve().parent / "fixtures" / "stand-in-tiers"
sys.path.insert(0, str(COORD))
import tier  # noqa: E402


def run_tier(*args):
    return subprocess.run([sys.executable, "-I", str(TIER), *map(str, args)], capture_output=True, text=True)


class TierCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t200-tier-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def changed(self, *paths, name="changed.txt"):
        f = self.tmp / name
        f.write_text("".join(p + "\n" for p in paths), encoding="utf-8")
        return f

    def tier_of(self, *paths, app=APP, extra=()):
        res = run_tier("--project", app, "--diff", self.changed(*paths), "--json", *extra)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)


class StyleIsTierOne(TierCase):
    def test_a_style_file_alone_is_tier_one(self):
        got = self.tier_of("site/style.css")
        self.assertEqual(got["tier"], 1)
        self.assertEqual(got["name"], "look")
        self.assertEqual(got["click_tests"], [])

    def test_the_text_names_tier_one_and_its_runs(self):
        res = run_tier("--project", APP, "--diff", self.changed("site/style.css"))
        self.assertEqual(res.returncode, 0, res.stderr)
        first = res.stdout.splitlines()[0]
        self.assertEqual(first, "Tier: 1 (look)")
        self.assertIn("the check command", res.stdout)
        self.assertIn("pictures of every screen before and after", res.stdout)
        self.assertIn("- site/style.css: look", res.stdout)


class TheMapItself(TierCase):
    """The feature map and its entry files are the click tests, not the app. They do not raise the tier."""

    def test_a_style_file_and_a_new_entry_file_is_still_tier_one(self):
        got = self.tier_of("site/style.css", "entries/new-look.json")
        self.assertEqual(got["tier"], 1)
        self.assertIn({"path": "entries/new-look.json", "kind": "map"}, got["files"])

    def test_a_map_edit_with_one_screen_is_still_tier_two(self):
        self.assertEqual(self.tier_of("site/note.js", "FEATURE-MAP.md")["tier"], 2)

    def test_an_entry_file_somewhere_else_is_unknown(self):
        self.assertEqual(self.tier_of("site/entries/x.json")["tier"], 3)
        self.assertEqual(self.tier_of("entries/deep/x.json")["tier"], 3)

    def test_the_map_alone_is_tier_one(self):
        self.assertEqual(self.tier_of("FEATURE-MAP.md")["tier"], 1)

    def test_the_map_alone_with_no_project_file_is_tier_three(self):
        bare = self.tmp / "bare-map"
        shutil.copytree(APP, bare)
        (bare / "ui-ux.json").unlink()
        got = self.tier_of("FEATURE-MAP.md", app=bare)
        self.assertEqual(got["tier"], 3)
        self.assertIn("no project file", got["why"])

    def test_repo_relative_touches_still_find_the_click_tests(self):
        repo = self.tmp / "repo"
        app = repo / "apps" / "board"
        shutil.copytree(APP, app)
        m = app / "FEATURE-MAP.md"
        m.write_text(m.read_text(encoding="utf-8").replace("Touches: site/", "Touches: apps/board/site/")
                     .replace(" site/", " apps/board/site/"), encoding="utf-8")
        got = self.tier_of("apps/board/site/note.js", app=app, extra=("--repo", repo))
        self.assertEqual(got["tier"], 2)
        self.assertEqual(got["click_tests"], ["read-note"])


class OneScreenIsTierTwo(TierCase):
    def test_one_screen_script_is_tier_two_with_its_click_tests(self):
        got = self.tier_of("site/note.js")
        self.assertEqual(got["tier"], 2)
        self.assertEqual(got["screens"], ["note"])
        self.assertEqual(got["click_tests"], ["read-note"])

    def test_the_text_lists_the_screens_click_tests_and_the_driver_command(self):
        res = run_tier("--project", APP, "--diff", self.changed("site/note.js", "site/style.css"))
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.splitlines()
        self.assertEqual(lines[0], "Tier: 2 (one screen: note)")
        self.assertIn("Click tests: read-note", lines)
        self.assertTrue(any("driver.py --map" in l and "--entries read-note" in l for l in lines), res.stdout)

    def test_the_driver_command_opens_from_any_folder(self):
        res = run_tier("--project", APP, "--diff", self.changed("site/note.js"))
        self.assertEqual(res.returncode, 0, res.stderr)
        line = next(l for l in res.stdout.splitlines() if l.startswith("Driver: "))
        script = Path(shlex.split(line)[3])
        self.assertTrue(script.is_absolute(), line)
        self.assertEqual(script.name, "driver.py")
        self.assertTrue(script.is_file(), line)

    def test_style_and_one_screen_is_still_tier_two(self):
        self.assertEqual(self.tier_of("site/style.css", "site/note.html")["tier"], 2)

    def test_two_screens_is_tier_three(self):
        got = self.tier_of("site/note.js", "site/board.js")
        self.assertEqual(got["tier"], 3)
        self.assertIn("more than one screen", got["why"])


class SharedIsTierThree(TierCase):
    def test_a_shared_script_is_tier_three(self):
        got = self.tier_of("site/frame.js")
        self.assertEqual(got["tier"], 3)
        self.assertEqual(got["name"], "frame or server")

    def test_a_server_file_is_tier_three(self):
        self.assertEqual(self.tier_of("server.py")["tier"], 3)

    def test_the_text_names_the_whole_tree(self):
        res = run_tier("--project", APP, "--diff", self.changed("server.py"))
        self.assertTrue(res.stdout.startswith("Tier: 3 (frame or server)"), res.stdout)
        self.assertIn("the whole tree", res.stdout)
        self.assertIn("test slot", res.stdout)


class UnknownIsTierThree(TierCase):
    def test_a_file_the_script_does_not_know_is_tier_three(self):
        got = self.tier_of("site/new_thing.js")
        self.assertEqual(got["tier"], 3)
        self.assertEqual(got["files"], [{"path": "site/new_thing.js", "kind": "unknown"}])

    def test_unknown_beats_a_style_file(self):
        self.assertEqual(self.tier_of("site/style.css", "README.md")["tier"], 3)

    def test_no_project_file_makes_every_file_unknown(self):
        bare = self.tmp / "bare"
        shutil.copytree(APP, bare)
        (bare / "ui-ux.json").unlink()
        got = self.tier_of("site/style.css", app=bare)
        self.assertEqual(got["tier"], 3)
        self.assertIn("no project file", got["why"])

    def test_no_feature_map_makes_a_screen_change_tier_three(self):
        bare = self.tmp / "nomap"
        shutil.copytree(APP, bare)
        (bare / "FEATURE-MAP.md").unlink()
        got = self.tier_of("site/note.js", app=bare)
        self.assertEqual(got["tier"], 3)
        self.assertIn("no feature map", got["why"])

    def test_a_screen_with_no_click_test_on_the_map_is_tier_three(self):
        app = self.tmp / "nocase"
        shutil.copytree(APP, app)
        text = (app / "FEATURE-MAP.md").read_text(encoding="utf-8")
        cut = text.index("## read-note")
        (app / "FEATURE-MAP.md").write_text(text[:cut] + text[text.index("## dark-mode"):], encoding="utf-8")
        got = self.tier_of("site/note.js", app=app)
        self.assertEqual(got["tier"], 3)
        self.assertIn("no click test", got["why"])

    def test_a_file_in_two_screens_is_shared(self):
        app = self.tmp / "both"
        shutil.copytree(APP, app)
        pf = json.loads((app / "ui-ux.json").read_text(encoding="utf-8"))
        pf["screens"]["board"]["files"].append("site/note.js")
        (app / "ui-ux.json").write_text(json.dumps(pf), encoding="utf-8")
        got = self.tier_of("site/note.js", app=app)
        self.assertEqual(got["tier"], 3)


class Paths(TierCase):
    def test_a_unified_diff_is_read_too(self):
        diff = self.tmp / "t.diff"
        diff.write_text("diff --git a/site/note.js b/site/note.js\n--- a/site/note.js\n+++ b/site/note.js\n@@ -1 +1 @@\n-a\n+b\n",
                        encoding="utf-8")
        res = run_tier("--project", APP, "--diff", diff, "--json")
        self.assertEqual(json.loads(res.stdout)["tier"], 2)

    def test_a_rename_counts_both_paths(self):
        diff = self.tmp / "t.diff"
        diff.write_text("diff --git a/site/note.js b/site/frame2.js\nsimilarity index 100%\nrename from site/note.js\nrename to site/frame2.js\n",
                        encoding="utf-8")
        res = run_tier("--project", APP, "--diff", diff, "--json")
        self.assertEqual(json.loads(res.stdout)["tier"], 3)

    def test_a_renamed_shared_file_is_tier_three_through_the_template_command(self):
        repo = self.tmp / "git"
        shutil.copytree(APP, repo)
        git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout  # noqa: E731
        git("init", "-q", "-b", "main")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "add", "-A")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "base")
        git("checkout", "-q", "-b", "ticket")
        git("mv", "site/frame.js", "site/x.css")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "rename")
        listed = git("diff", "--name-only", "--no-renames", "main...HEAD")
        self.assertEqual(sorted(listed.split()), ["site/frame.js", "site/x.css"])
        got = self.tier_of(*listed.split(), app=repo)
        self.assertEqual(got["tier"], 3)

    def test_paths_are_taken_from_the_repo_root(self):
        repo = self.tmp / "repo"
        shutil.copytree(APP, repo / "apps" / "board")
        got = self.tier_of("apps/board/site/style.css", app=repo / "apps" / "board", extra=("--repo", repo))
        self.assertEqual(got["tier"], 1)
        other = self.tier_of("apps/other/site/style.css", app=repo / "apps" / "board", extra=("--repo", repo))
        self.assertEqual(other["tier"], 3)

    def test_an_empty_change_list_is_refused(self):
        res = run_tier("--project", APP, "--diff", self.changed())
        self.assertEqual(res.returncode, 2)
        self.assertIn("no changed files", res.stderr)

    def test_a_missing_diff_file_is_refused(self):
        res = run_tier("--project", APP, "--diff", self.tmp / "nope.txt")
        self.assertEqual(res.returncode, 2)

    def test_a_screen_url_on_another_host_is_refused(self):
        app = self.tmp / "far"
        shutil.copytree(APP, app)
        pf = json.loads((app / "ui-ux.json").read_text(encoding="utf-8"))
        pf["screens"]["note"]["url"] = "http://example.invalid/note.html"
        (app / "ui-ux.json").write_text(json.dumps(pf), encoding="utf-8")
        res = run_tier("--project", app, "--diff", self.changed("site/note.js"))
        self.assertEqual(res.returncode, 2)
        self.assertIn("url", res.stderr)

    def test_a_bad_project_file_is_refused(self):
        app = self.tmp / "bad"
        shutil.copytree(APP, app)
        (app / "ui-ux.json").write_text('{"screens": {"note": {"files": "site/note.js"}}}', encoding="utf-8")
        res = run_tier("--project", app, "--diff", self.changed("site/note.js"))
        self.assertEqual(res.returncode, 2)
        self.assertIn("screens", res.stderr)


class Classify(unittest.TestCase):
    """The function the command calls, with no files on disk."""

    def test_order_shared_then_screen_then_look(self):
        spec = tier.Spec(screens={"a": {"url": "a.html", "files": ["a.js", "a.css"]}}, look=["*.css"], shared=["a.js"])
        self.assertEqual(spec.kind("a.js"), ("shared", None))
        self.assertEqual(spec.kind("a.css"), ("screen", "a"))
        self.assertEqual(spec.kind("b.css"), ("look", None))
        self.assertEqual(spec.kind("b.js"), ("unknown", None))


class Template(unittest.TestCase):
    def test_the_template_says_which_tests_each_tier_runs(self):
        text = RULES.read_text(encoding="utf-8")
        self.assertIn("## Test tiers", text)
        section = text.split("## Test tiers", 1)[1].split("\n## ", 1)[0]
        for words in ("Tier 1", "Tier 2", "Tier 3", "tier.py", "pictures.py", "the check command",
                      "the whole tree", "made-up data", "both reviews"):
            self.assertIn(words, section)

    def test_every_saved_change_list_keeps_both_sides_of_a_rename(self):
        text = RULES.read_text(encoding="utf-8")
        self.assertNotIn("`git diff --name-only <integration branch>", text)
        self.assertIn("`git diff --name-only --no-renames <integration branch>...HEAD`", text)

    def test_the_report_shape_puts_the_tier_on_the_test_line(self):
        text = RULES.read_text(encoding="utf-8")
        self.assertIn("Test: <the Tier line tier.py printed>; <command> -> <last output line>", text)

    def test_the_template_says_which_folder_the_pictures_serve(self):
        section = RULES.read_text(encoding="utf-8").split("## Test tiers", 1)[1].split("\n## ", 1)[0]
        self.assertIn("the folder that holds the screen pages", section)


if __name__ == "__main__":
    unittest.main()
