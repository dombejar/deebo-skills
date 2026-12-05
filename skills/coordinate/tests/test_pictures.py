"""Pictures of every screen before and after (ticket 200), and the screens that changed.

Run: python -m pytest skills/coordinate/tests/test_pictures.py
The browser tests need Playwright and Chromium. The stand-in app is tests/fixtures/stand-in-tiers; its data is made up.
"""
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import pytest

COORD = Path(__file__).resolve().parent.parent
PICTURES = COORD / "pictures.py"
APP = Path(__file__).resolve().parent / "fixtures" / "stand-in-tiers"
sys.path.insert(0, str(COORD))
import pictures  # noqa: E402


def write_png(path, width, height, pixel, color=6, filt=0):
    """A small PNG: pixel(x, y) gives a tuple of channel values."""
    raw = bytearray()
    for y in range(height):
        raw.append(filt)
        line = bytearray()
        for x in range(width):
            line += bytes(pixel(x, y))
        if filt == 1:  # Sub: each byte minus the byte one pixel left
            n = len(pixel(0, 0))
            line = bytearray((line[i] - (line[i - n] if i >= n else 0)) & 255 for i in range(len(line)))
        raw += line
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))  # noqa: E731
    head = struct.pack(">IIBBBBB", width, height, 8, color, 0, 0, 0)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(bytes(raw)))
                           + chunk(b"IEND", b""))


def run_pictures(*args):
    return subprocess.run([sys.executable, "-I", str(PICTURES), *map(str, args)], capture_output=True, text=True)


class Compare(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t200-png-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_the_same_picture_is_no_change(self):
        white = lambda x, y: (255, 255, 255, 255)  # noqa: E731
        write_png(self.tmp / "a.png", 6, 4, white)
        write_png(self.tmp / "b.png", 6, 4, white, filt=1)
        self.assertIsNone(pictures.compare(self.tmp / "a.png", self.tmp / "b.png"))

    def test_changed_pixels_are_counted_with_their_box(self):
        write_png(self.tmp / "a.png", 6, 4, lambda x, y: (255, 255, 255, 255))
        write_png(self.tmp / "b.png", 6, 4, lambda x, y: (0, 0, 0, 255) if (x, y) in {(1, 1), (3, 2)} else (255, 255, 255, 255))
        self.assertEqual(pictures.compare(self.tmp / "a.png", self.tmp / "b.png"), {"pixels": 2, "box": [1, 1, 3, 2]})

    def test_rgb_and_rgba_of_the_same_colors_match(self):
        write_png(self.tmp / "a.png", 3, 3, lambda x, y: (10, 20, 30), color=2)
        write_png(self.tmp / "b.png", 3, 3, lambda x, y: (10, 20, 30, 255))
        self.assertIsNone(pictures.compare(self.tmp / "a.png", self.tmp / "b.png"))

    def test_a_new_size_is_a_change(self):
        write_png(self.tmp / "a.png", 3, 3, lambda x, y: (1, 1, 1, 255))
        write_png(self.tmp / "b.png", 3, 4, lambda x, y: (1, 1, 1, 255))
        self.assertEqual(pictures.compare(self.tmp / "a.png", self.tmp / "b.png"), {"size": "3x3 to 3x4"})

    def test_a_file_that_is_not_a_png_is_refused(self):
        (self.tmp / "a.png").write_bytes(b"not a picture")
        with self.assertRaises(ValueError):
            pictures.read_png(self.tmp / "a.png")


class Refusals(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t200-pic-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_no_project_file_is_refused(self):
        bare = self.tmp / "bare"
        shutil.copytree(APP, bare)
        (bare / "ui-ux.json").unlink()
        res = run_pictures("--project", bare, "--before", bare / "site", "--after", bare / "site", "--out", self.tmp / "out")
        self.assertEqual(res.returncode, 2)
        self.assertIn("no project file", res.stderr)

    def test_an_out_folder_that_holds_other_files_is_refused(self):
        out = self.tmp / "out"
        (out / "before").mkdir(parents=True)
        (out / "before" / "keep.txt").write_text("made-up note", encoding="utf-8")
        res = run_pictures("--project", APP, "--before", APP / "site", "--after", APP / "site", "--out", out)
        self.assertEqual(res.returncode, 2)
        self.assertIn("not empty", res.stderr)
        self.assertTrue((out / "before" / "keep.txt").is_file())

    def test_an_empty_or_missing_out_folder_is_taken(self):
        self.assertIsNone(pictures.out_problem(self.tmp / "missing"))
        (self.tmp / "empty").mkdir()
        self.assertIsNone(pictures.out_problem(self.tmp / "empty"))

    def test_an_out_folder_from_an_earlier_run_is_taken(self):
        out = self.tmp / "out"
        (out / "before").mkdir(parents=True)
        (out / "pictures.json").write_text("{}", encoding="utf-8")
        self.assertIsNone(pictures.out_problem(out))

    def test_an_out_that_is_a_file_is_refused(self):
        (self.tmp / "file").write_text("x", encoding="utf-8")
        self.assertIn("not a folder", pictures.out_problem(self.tmp / "file"))

    def test_a_failed_run_leaves_no_old_summary(self):
        out = self.tmp / "out"
        out.mkdir()
        (out / "pictures.json").write_text('{"changed": ["old"]}', encoding="utf-8")
        res = run_pictures("--project", APP, "--before", self.tmp / "nope", "--after", APP / "site", "--out", out)
        self.assertEqual(res.returncode, 2)
        self.assertFalse((out / "pictures.json").exists())

    def test_a_missing_folder_is_refused(self):
        res = run_pictures("--project", APP, "--before", self.tmp / "nope", "--after", APP / "site", "--out", self.tmp / "out")
        self.assertEqual(res.returncode, 2)
        self.assertIn("not a folder or a URL", res.stderr)


@pytest.mark.browser
class BeforeAndAfter(unittest.TestCase):
    """A style change spoils the note screen. The ticket names no screen, and the command still lists it."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="t200-shots-"))
        cls.before = cls.tmp / "before-app"
        cls.after = cls.tmp / "after-app"
        shutil.copytree(APP, cls.before)
        shutil.copytree(APP, cls.after)
        css = cls.after / "site" / "style.css"
        css.write_text(css.read_text(encoding="utf-8").replace(".note-page { margin-top: 8px; }",
                                                               ".note-page { margin-top: 80px; }"), encoding="utf-8")
        cls.changed = cls.tmp / "changed.txt"
        cls.changed.write_text("site/style.css\n", encoding="utf-8")
        cls.out = cls.tmp / "out"
        cls.res = run_pictures("--project", cls.after, "--before", cls.before / "site", "--after", cls.after / "site",
                               "--out", cls.out, "--diff", cls.changed)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def test_it_ran(self):
        self.assertEqual(self.res.returncode, 0, self.res.stderr + self.res.stdout)

    def test_every_screen_is_taken_before_and_after_at_the_phone_size(self):
        for side in ("before", "after"):
            for name in ("board", "note", "settings"):
                shot = self.out / side / ("%s.png" % name)
                self.assertTrue(shot.is_file(), shot)
                width, height, _rows = pictures.read_png(shot)
                self.assertEqual((width, height), (375, 812))
        self.assertTrue(self.res.stdout.startswith("Pictures: 3 screens at 375x812, 1 changed"), self.res.stdout)

    def test_the_spoiled_screen_is_listed_though_the_diff_does_not_touch_it(self):
        lines = self.res.stdout.splitlines()
        note = [l for l in lines if l.startswith("- note: changed")]
        self.assertEqual(len(note), 1, self.res.stdout)
        self.assertIn("(the diff does not touch this screen)", note[0])
        self.assertIn("- board: same", lines)
        self.assertIn("- settings: same", lines)
        self.assertEqual(lines[-1], "Changed: note")

    def test_the_summary_file_names_the_changed_screens(self):
        summary = json.loads((self.out / "pictures.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["changed"], ["note"])
        self.assertEqual(summary["size"], "375x812")


@pytest.mark.browser
class Masks(unittest.TestCase):
    def test_a_marked_element_is_a_solid_block_in_both_pictures(self):
        tmp = Path(tempfile.mkdtemp(prefix="t200-mask-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        app = tmp / "app"
        shutil.copytree(APP, app)
        page = app / "site" / "index.html"
        page.write_text(page.read_text(encoding="utf-8").replace('id="out"', 'id="out" data-wt-mask'), encoding="utf-8")
        res = run_pictures("--project", app, "--before", app / "site", "--after", app / "site", "--out", tmp / "out")
        self.assertEqual(res.returncode, 0, res.stderr)
        report = json.loads((tmp / "out" / "after" / "board" / "report.json").read_text(encoding="utf-8"))
        self.assertTrue(report["masks"], report)
        self.assertIn("- board: same", res.stdout.splitlines())


if __name__ == "__main__":
    unittest.main()
