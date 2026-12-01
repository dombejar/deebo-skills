"""Explainer mode tests: fake voice provider only (never real Higgsfield)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import walkthrough  # noqa: E402
import video  # noqa: E402

SAMPLE = HERE.parent / "examples" / "ticket-spec-to-merged.json"


def duration(path):
    r = subprocess.run([shutil.which("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=60)
    return float(r.stdout.strip())


class ExplainerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.out = Path(self.tmp.name) / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, path, *extra):
        return walkthrough.main(["run", "--mode", "explainer", "--script", str(path), "--out", str(self.out), *extra])

    def test_sample_renders_voiced_video_with_every_beat_captioned(self):
        self.assertEqual(self.run_script(SAMPLE, "--voice", "--voice-provider", "fake", "--step-timeout", "8"), 0)
        rep = json.loads((self.out / "report.json").read_text())
        beats = json.loads(SAMPLE.read_text())["beats"]
        # every beat holds for max(reading time, fake clip + pad)
        want = sum(max(video.reading_time(b["say"]), 0.3 + 0.12 * len(b["say"]) + video.VOICE_PAD) for b in beats)
        got = duration(self.out / rep["video"])
        self.assertTrue(want <= got <= want + 6, (want, got))
        caps = json.loads((self.out / rep["captions_json"]).read_text())
        self.assertEqual([c["caption"] for c in caps], [b["say"] for b in beats])
        self.assertIn("fake", rep["voice"])
        self.assertTrue(all(r["overlay_ok"] for r in rep["steps"]))
        self.assertTrue((self.out / rep["review_pack"]["contact_sheet"]).is_file())
        self.assertEqual(rep["review_pack"]["tiles"], len(beats))
        if os.environ.get("WALKTHROUGH_KEEP"):
            shutil.copy(self.out / rep["video"], os.environ["WALKTHROUGH_KEEP"])

    def bad(self, script):
        p = Path(self.tmp.name) / "bad.json"
        p.write_text(json.dumps(script))
        self.assertEqual(self.run_script(p), 2)
        return json.loads((self.out / "report.json").read_text())["summary"]

    def test_unknown_draw_kind_exits_2_with_plain_error(self):
        msg = self.bad({"title": "T", "beats": [{"say": "Hi", "draw": [{"kind": "circle", "x": 1}]}]})
        self.assertIn("beat 1, draw 1: unknown draw kind 'circle'", msg)
        self.assertFalse((self.out / "walkthrough.mp4").exists())

    def test_bad_types_and_duplicate_ids_exit_2(self):
        box = {"kind": "box", "id": "a", "x": 1, "y": 1, "w": 5, "h": 5, "text": "A"}
        self.assertIn("w must be a number", self.bad({"title": "T", "beats": [{"say": "Hi", "draw": [{**box, "w": "5"}]}]}))
        self.assertIn("already drawn", self.bad({"title": "T", "beats": [{"say": "Hi", "draw": [box, box]}]}))
        self.assertIn("not a box", self.bad({"title": "T", "beats": [{"say": "Hi", "draw": [{"kind": "check", "at": [1, 2, 3]}]}]}))

    def test_arrow_to_undrawn_box_exits_2(self):
        msg = self.bad({"title": "T", "beats": [{"say": "Hi", "draw": [{"kind": "arrow", "from": "a", "to": "b"}]}]})
        self.assertIn("not a box drawn so far", msg)

    def test_say_and_text_must_be_strings(self):
        box = {"kind": "box", "id": "a", "x": 1, "y": 1, "w": 5, "h": 5, "text": "A"}
        for beat, want in (({"say": 5}, "beat 1: needs a non-empty 'say'"), ({"say": ["x"]}, "beat 1: needs a non-empty 'say'"),
                           ({"say": "Hi", "draw": [{**box, "text": 7}]}, "text must be text"),
                           ({"say": "Hi", "draw": [{**box, "sub": 7}]}, "sub must be text")):
            p = Path(self.tmp.name) / "s.json"
            p.write_text(json.dumps({"title": "T", "beats": [beat]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, want):
                import explainer
                explainer.load_script(p)


if __name__ == "__main__":
    unittest.main()
