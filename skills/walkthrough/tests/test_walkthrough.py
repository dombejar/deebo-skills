"""Tests for walkthrough.py test mode. Run: py -3.12 skills/walkthrough/tests/test_walkthrough.py
Needs Playwright + Chromium for the interpreter (see SKILL.md)."""
import functools
import http.server
import json
import os
import socket
import sys
import tempfile
import shutil
import subprocess
import threading
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import walkthrough  # noqa: E402

GOOD = [
    {"do": "goto", "url": "/", "caption": "Open the shop"},
    {"do": "expect", "text": "Fake shop", "caption": "See the title"},
    {"do": "fill", "role": "textbox", "name": "Your name", "value": "Ada", "caption": "Type a name"},
    {"do": "click", "role": "button", "name": "Save", "caption": "Press Save"},
    {"do": "expect", "text": "Saved: Ada", "caption": "See it saved"},
    {"do": "press", "key": "Enter", "caption": "Press Enter"},
    {"do": "wait", "text": "Loaded late", "caption": "Late text shows up"},
    {"do": "click", "selector": "#good", "caption": "Click by selector"},
    {"do": "click", "text": "Save", "caption": "Click by text"},
]
BAD = GOOD[:4] + [
    {"do": "click", "selector": "#broken", "caption": "Press the broken Send"},
    {"do": "expect", "text": "Sent!", "caption": "See it sent"},
    {"do": "expect", "text": "Fake shop", "caption": "never reached"},
]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class WalkthroughTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(Quiet, directory=str(HERE / "fixture_site"))
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def steps_file(self, steps):
        p = Path(self.tmp.name) / "steps.json"
        p.write_text(json.dumps({"steps": steps}))
        return str(p)

    def run_cli(self, steps, *extra):
        return walkthrough.main(["run", "--steps", self.steps_file(steps), "--out", str(self.out),
                                 "--mode", "test", *extra])

    def test_good_run_passes(self):
        self.assertEqual(self.run_cli(GOOD, "--start", self.url), 0)
        rep = json.loads((self.out / "report.json").read_text())
        self.assertTrue(rep["passed"])
        self.assertEqual([s["status"] for s in rep["steps"]], ["pass"] * len(GOOD))
        self.assertIn("PASS", (self.out / "summary.txt").read_text())

    def test_start_page_is_opened_and_bad_steps_exit_2(self):
        self.assertEqual(self.run_cli([{"do": "click", "role": "button", "name": "Save"}], "--start", self.url), 0)
        self.assertEqual(self.run_cli([{"do": "fill", "selector": "#name"}], "--start", self.url), 2)
        self.assertEqual(self.run_cli([None], "--start", self.url), 2)

    def test_broken_button_fails_at_that_step(self):
        self.assertEqual(self.run_cli(BAD, "--start", self.url), 1)
        rep = json.loads((self.out / "report.json").read_text())
        self.assertFalse(rep["passed"])
        self.assertEqual([s["status"] for s in rep["steps"]], ["pass"] * 4 + ["pass", "fail"])
        failed = rep["steps"][5]
        self.assertEqual(failed["index"], 6)
        self.assertEqual(failed["caption"], "See it sent")
        self.assertTrue((self.out / failed["screenshot"]).is_file())
        self.assertIn("step 6", (self.out / "summary.txt").read_text())
        self.assertEqual(len(rep["steps"]), 6)  # stops at the failure

    # ---- video mode ----
    def run_video(self, steps, *extra):
        return walkthrough.main(["run", "--steps", self.steps_file(steps), "--out", str(self.out), "--mode", "video",
                                 "--start", self.url, "--step-timeout", "8", *extra])

    @staticmethod
    def duration(path):
        r = subprocess.run([shutil.which("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip())

    def test_video_good_run(self):
        self.assertEqual(self.run_video(GOOD), 0)
        rep = json.loads((self.out / "report.json").read_text())
        mp4 = self.out / rep["video"]
        self.assertTrue(mp4.is_file())
        # nine steps, each held for its reading time (>= 2 s), minus nothing sped up here
        self.assertTrue(18 <= self.duration(mp4) <= 60, self.duration(mp4))
        caps = json.loads((self.out / rep["captions_json"]).read_text())
        self.assertEqual([c["caption"] for c in caps], [s["caption"] for s in GOOD])
        starts = [c["start"] for c in caps]
        self.assertEqual(starts, sorted(set(starts)))
        self.assertTrue(all(c["end"] > c["start"] for c in caps))
        self.assertLessEqual(caps[-1]["end"], self.duration(mp4) + 0.5)
        txt = (self.out / rep["captions_txt"]).read_text()
        self.assertTrue(all(s["caption"] in txt for s in GOOD))
        if os.environ.get("WALKTHROUGH_KEEP"):
            shutil.copy(mp4, os.environ["WALKTHROUGH_KEEP"])

    def test_video_overlay_draws_under_strict_csp(self):
        steps = [{"do": "goto", "url": "/strict.html", "caption": "Open the strict page"},
                 {"do": "click", "role": "button", "name": "Save", "caption": "Press Save"}]
        self.assertEqual(self.run_video(steps), 0)
        rep = json.loads((self.out / "report.json").read_text())
        self.assertEqual([s["overlay_ok"] for s in rep["steps"]], [True, True])
        if os.environ.get("WALKTHROUGH_KEEP"):
            shutil.copy(self.out / rep["video"], os.environ["WALKTHROUGH_KEEP"] + ".strict.mp4")

    def test_video_slow_screen_is_sped_up(self):
        steps = [{"do": "goto", "url": "/", "caption": "Open the shop"},
                 {"do": "click", "selector": "#slow", "caption": "Press Slow load"},
                 {"do": "wait", "text": "Slow done", "caption": "Wait for it"}]
        self.assertEqual(self.run_video(steps), 0)
        rep = json.loads((self.out / "report.json").read_text())
        final = self.duration(self.out / rep["video"])
        self.assertGreater(rep["raw_seconds"] - final, 2.0, (rep["raw_seconds"], final))

    def test_video_failure_makes_no_video(self):
        self.assertEqual(self.run_video(BAD), 1)
        self.assertEqual(list(self.out.glob("*.mp4")), [])
        rep = json.loads((self.out / "report.json").read_text())
        self.assertFalse(rep["passed"])
        self.assertNotIn("video", rep)
        self.assertTrue((self.out / rep["steps"][5]["screenshot"]).is_file())

    def test_launch_starts_waits_and_stops(self):
        port = free_port()
        cmd = f'"{sys.executable}" -m http.server {port} --bind 127.0.0.1 --directory "{HERE / "fixture_site"}"'
        code = self.run_cli(GOOD, "--launch", cmd, "--start", f"http://127.0.0.1:{port}/")
        self.assertEqual(code, 0)
        pid = json.loads((self.out / "report.json").read_text())["launch_pid"]
        self.assertFalse(walkthrough.pid_alive(pid))

    def test_launch_stopped_even_on_failure(self):
        port = free_port()
        cmd = f'"{sys.executable}" -m http.server {port} --bind 127.0.0.1 --directory "{HERE / "fixture_site"}"'
        code = self.run_cli(BAD, "--launch", cmd, "--start", f"http://127.0.0.1:{port}/")
        self.assertEqual(code, 1)
        pid = json.loads((self.out / "report.json").read_text())["launch_pid"]
        self.assertFalse(walkthrough.pid_alive(pid))

    def test_launch_never_ready_is_reported_and_stopped(self):
        cmd = f'"{sys.executable}" -c "import time; time.sleep(60)"'
        code = self.run_cli(GOOD, "--launch", cmd, "--start", f"http://127.0.0.1:{free_port()}/",
                            "--ready-timeout", "2")
        self.assertEqual(code, 2)
        pid = json.loads((self.out / "report.json").read_text())["launch_pid"]
        self.assertFalse(walkthrough.pid_alive(pid))

    def test_review_pack_oserror_does_not_fail_a_good_video(self):
        saved = (walkthrough.video.assemble, walkthrough.review_pack.build)

        def boom(*a):
            raise OSError("ffmpeg gone\nsecond line")
        walkthrough.video.assemble = lambda *a: None
        walkthrough.review_pack.build = boom
        self.out.mkdir(parents=True)
        try:
            report = {"steps": [{"index": 1, "caption": "x"}]}
            args = type("A", (), {"ffmpeg_path": "ffmpeg"})()
            walkthrough.finish_video(args, self.out, report, [{}], "raw", [(0.0, 1.0)], [], 1.0)
        finally:
            walkthrough.video.assemble, walkthrough.review_pack.build = saved
        self.assertEqual(report["review_pack_error"], "ffmpeg gone")
        self.assertNotIn("review_pack", report)


if __name__ == "__main__":
    unittest.main()
