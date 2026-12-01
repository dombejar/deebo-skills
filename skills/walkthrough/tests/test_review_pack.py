"""Tests for the review pack (contact sheet, review brief). Run: py -3.12 skills/walkthrough/tests/test_review_pack.py"""
import json
import math
import struct
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import review_pack  # noqa: E402
import walkthrough  # noqa: E402
import test_walkthrough as tw  # noqa: E402

GOOD, BAD = tw.GOOD, tw.BAD


def png_size(path):
    d = Path(path).read_bytes()
    assert d[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", d[16:24])


class ReviewPackTest(unittest.TestCase):
    # reuse the fixture-server setup and helpers without inheriting (and rerunning) the other tests
    setUpClass = classmethod(tw.WalkthroughTest.setUpClass.__func__)
    tearDownClass = classmethod(tw.WalkthroughTest.tearDownClass.__func__)
    setUp, tearDown = tw.WalkthroughTest.setUp, tw.WalkthroughTest.tearDown
    steps_file, run_video = tw.WalkthroughTest.steps_file, tw.WalkthroughTest.run_video

    def test_video_run_writes_contact_sheet_and_lists_pack(self):
        self.assertEqual(self.run_video(GOOD), 0)
        rep = json.loads((self.out / "report.json").read_text())
        pack = rep["review_pack"]
        self.assertEqual(pack["tiles"], len(GOOD))
        self.assertEqual(pack["captions_txt"], "captions.txt")
        w, h = png_size(self.out / pack["contact_sheet"])
        cols, rows = review_pack.COLS, math.ceil(len(GOOD) / review_pack.COLS)
        self.assertEqual(w, cols * review_pack.TILE_W + (cols + 1) * review_pack.PAD)
        self.assertGreater(h, rows * 300)  # readable: each tile is a real frame, not a thumbnail
        # the label sits above the whole frame, so it hides nothing from the privacy review (1440x900 scales to 640x400)
        self.assertEqual(h, rows * (400 + review_pack.LABEL_H) + (rows + 1) * review_pack.PAD)
        self.assertGreaterEqual(w, 1500)

    def test_review_writes_brief(self):
        self.run_video(GOOD)
        self.assertEqual(walkthrough.main(["review", "--out", str(self.out)]), 0)
        brief = (self.out / "review-brief.md").read_text(encoding="utf-8")
        for word in ("contact-sheet.png", "review.md", "private", "user path", "Test Client 01"):
            self.assertIn(word, brief)
        for word in ("pointer", "motion", "timing", "accurate"):  # the review asks only the privacy question
            self.assertNotIn(word, brief)
        self.assertIn("Press Save", brief)  # the caption list is inlined
        rep = json.loads((self.out / "report.json").read_text())
        self.assertEqual(rep["review_pack"]["review_brief"], "review-brief.md")
        self.assertEqual(rep["review_pack"]["review"], "review.md")

    def test_failed_run_has_no_pack_and_review_refuses(self):
        self.assertEqual(self.run_video(BAD), 1)
        self.assertFalse((self.out / "contact-sheet.png").exists())
        rep = json.loads((self.out / "report.json").read_text())
        self.assertNotIn("review_pack", rep)
        self.assertEqual(walkthrough.main(["review", "--out", str(self.out)]), 2)
        self.assertFalse((self.out / "review-brief.md").exists())


if __name__ == "__main__":
    unittest.main()
