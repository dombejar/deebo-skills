"""Tests for the phone size, the tap and gone steps, step times, a held request, frames and reduced motion.
Run: py -3.12 skills/walkthrough/tests/test_phone_steps.py. Needs Playwright + Chromium (see SKILL.md).
The stand-in pages are tests/fixture_site/feel.html and held.html. All data is made up."""
import functools
import http.server
import json
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import walkthrough  # noqa: E402

WIDE = [
    {"do": "goto", "url": "/feel.html", "caption": "Open the feel page"},
    {"do": "tap", "role": "button", "name": "Wide only", "caption": "Tap Wide only"},
    {"do": "expect", "text": "Wide answer", "caption": "See the wide answer"},
]
LATE = [
    {"do": "goto", "url": "/feel.html", "caption": "Open the feel page"},
    {"do": "tap", "role": "button", "name": "Answer late", "caption": "Tap Answer late"},
    {"do": "expect", "text": "Late answer", "caption": "See the late answer"},
]
HELD = [
    {"do": "goto", "url": "/held.html", "caption": "Open the held page"},
    {"do": "hold", "name": "client", "url": "**/api/fake-client.json", "caption": "Hold the client request"},
    {"do": "click", "role": "button", "name": "Load the client", "caption": "Press Load"},
    {"do": "expect", "text": "Loading the client", "caption": "See it loading"},
    {"do": "release", "name": "client", "caption": "Let the request go"},
    {"do": "expect", "text": "Loaded: Test Client 01", "caption": "See the client"},
    {"do": "gone", "text": "Loading the client", "caption": "The loading line is gone"},
]


def png_size(path):
    head = Path(path).read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", head[16:24])


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class PhoneStepsTest(unittest.TestCase):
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

    def run_cli(self, steps, *extra, mode="test"):
        p = Path(self.tmp.name) / "steps.json"
        p.write_text(json.dumps({"steps": steps}))
        return walkthrough.main(["run", "--steps", str(p), "--out", str(self.out), "--mode", mode,
                                 "--start", self.url, *extra])

    def report(self):
        return json.loads((self.out / "report.json").read_text())

    # ---- size ----
    def test_wide_only_button_passes_on_desktop(self):
        self.assertEqual(self.run_cli(WIDE), 0)
        rep = self.report()
        self.assertEqual(rep["size"], {"name": "desktop", "width": 1440, "height": 900})

    def test_wide_only_button_fails_the_phone_run_at_that_step(self):
        self.assertEqual(self.run_cli(WIDE, "--size", "phone", "--step-timeout", "2"), 1)
        rep = self.report()
        self.assertEqual(rep["size"], {"name": "phone", "width": 375, "height": 812})
        self.assertEqual([s["status"] for s in rep["steps"]], ["pass", "fail"])
        self.assertEqual(rep["steps"][1]["caption"], "Tap Wide only")
        shot = self.out / rep["steps"][1]["screenshot"]
        self.assertEqual(png_size(shot), (375, 812))
        self.assertIn("step 2", (self.out / "summary.txt").read_text())

    def test_a_given_width_and_height(self):
        self.assertEqual(self.run_cli(WIDE, "--size", "500x700", "--step-timeout", "2"), 1)
        self.assertEqual(self.report()["size"], {"name": "500x700", "width": 500, "height": 700})
        self.assertEqual(self.run_cli(WIDE, "--size", "800x700"), 0)

    def test_a_bad_size_exits_2(self):
        for bad in ("tablet", "10x10", "x700", "375x"):
            self.assertEqual(self.run_cli(WIDE, "--size", bad), 2, bad)
            self.assertIn("--size", self.report()["summary"])

    # ---- step times ----
    def test_each_step_has_a_time_in_the_report_and_the_output(self):
        self.assertEqual(self.run_cli(LATE, "--size", "phone", "--step-timeout", "8"), 0)
        rep = self.report()
        for s in rep["steps"]:
            self.assertIsInstance(s["ms"], int)
            self.assertGreaterEqual(s["ms"], 0)
        # the button answers after a set 600 ms; the limit is 8 s, far away
        self.assertGreaterEqual(rep["steps"][2]["ms"], 500)
        self.assertLess(rep["steps"][2]["ms"], 6000)
        lines = (self.out / "summary.txt").read_text().splitlines()[1:]
        self.assertEqual(len(lines), 3)
        for line, s in zip(lines, rep["steps"]):
            self.assertIn(f"({s['ms']} ms)", line)

    def test_a_failed_step_has_a_time_too(self):
        self.assertEqual(self.run_cli(WIDE, "--size", "phone", "--step-timeout", "2"), 1)
        failed = self.report()["steps"][1]
        self.assertGreaterEqual(failed["ms"], 1500)

    # ---- held request and gone ----
    def test_a_held_request_gives_a_picture_of_the_loading_state(self):
        self.assertEqual(self.run_cli(HELD), 0)
        rep = self.report()
        release = rep["steps"][4]
        self.assertEqual(release["do"], "release")
        self.assertEqual(release["held"], 1)
        self.assertEqual(release["screenshot"], "held-step-5.png")
        self.assertEqual(png_size(self.out / release["screenshot"]), (1440, 900))
        self.assertTrue(all(s["status"] == "pass" for s in rep["steps"]))

    def test_a_held_request_can_fail(self):
        steps = HELD[:4] + [
            {"do": "release", "name": "client", "status": 503, "caption": "Fail the request"},
            {"do": "expect", "text": "Could not load the client", "caption": "See the failed state"},
            {"do": "gone", "text": "Loading the client", "caption": "The loading line is gone"},
        ]
        self.assertEqual(self.run_cli(steps, "--size", "phone"), 0)
        self.assertTrue((self.out / "held-step-5.png").is_file())

    def test_a_held_request_that_never_comes_fails_the_release(self):
        steps = HELD[:2] + [{"do": "release", "name": "client", "caption": "Let it go"}]
        self.assertEqual(self.run_cli(steps, "--step-timeout", "1"), 1)
        rep = self.report()
        self.assertEqual(rep["steps"][2]["status"], "fail")
        self.assertIn("client", rep["steps"][2]["error"])

    def test_gone_fails_when_the_part_stays(self):
        steps = [{"do": "goto", "url": "/feel.html", "caption": "Open"},
                 {"do": "gone", "role": "button", "name": "Answer late", "caption": "Button is gone"}]
        self.assertEqual(self.run_cli(steps, "--step-timeout", "1"), 1)
        self.assertEqual(self.report()["steps"][1]["status"], "fail")

    def test_bad_new_steps_exit_2(self):
        for bad in ({"do": "hold", "caption": "no url"},
                    {"do": "release", "caption": "no name"},
                    {"do": "tap", "caption": "no target"},
                    {"do": "gone", "caption": "no target"},
                    {"do": "release", "name": "nothing held", "caption": "never held"}):
            self.assertEqual(self.run_cli([{"do": "goto", "url": "/feel.html"}, bad]), 2, bad)

    # ---- frames ----
    def test_each_click_gives_a_strip_of_frames(self):
        steps = [{"do": "goto", "url": "/feel.html", "caption": "Open the feel page"},
                 {"do": "click", "role": "button", "name": "Move the box", "caption": "Move the box"},
                 {"do": "expect", "text": "Moved", "caption": "See it moved"},
                 {"do": "tap", "role": "button", "name": "Answer late", "caption": "Tap Answer late"},
                 {"do": "expect", "text": "Late answer", "caption": "See the late answer"}]
        self.assertEqual(self.run_cli(steps, "--frames", "--step-timeout", "8"), 0)
        rep = self.report()
        with_frames = [s for s in rep["steps"] if "frames" in s]
        self.assertEqual([s["index"] for s in with_frames], [2, 4])
        for s in with_frames:
            f = s["frames"]
            self.assertEqual(f["file"], f"frames-step-{s['index']}.png")
            self.assertEqual(len(f["at_ms"]), walkthrough.FRAMES)
            self.assertEqual(f["at_ms"], sorted(f["at_ms"]))
            w, h = png_size(self.out / f["file"])
            self.assertGreater(w, 3 * h)  # a strip: frames side by side

    def test_tap_to_answer_time_holds_with_frames_on(self):
        self.assertEqual(self.run_cli(LATE, "--frames", "--step-timeout", "8"), 0)
        tap, answer = self.report()["steps"][1:3]
        self.assertIsInstance(tap["frames_ms"], int)
        self.assertGreater(tap["frames_ms"], 0)
        # the button answers after a set 600 ms; the frames eat part of that wait
        self.assertGreaterEqual(tap["ms"] + tap["frames_ms"] + answer["ms"], 500)
        self.assertNotIn("frames_ms", answer)

    def test_no_frames_without_the_flag(self):
        self.assertEqual(self.run_cli(WIDE), 0)
        self.assertEqual(list(self.out.glob("frames-*")), [])

    # ---- reduced motion ----
    def test_reduced_motion_pass(self):
        steps = [{"do": "goto", "url": "/feel.html", "caption": "Open"},
                 {"do": "expect", "text": "Motion: reduced", "caption": "Motion is reduced"}]
        self.assertEqual(self.run_cli(steps, "--reduced-motion"), 0)
        self.assertTrue(self.report()["reduced_motion"])
        self.assertEqual(self.run_cli(steps, "--step-timeout", "1"), 1)
        self.assertFalse(self.report()["reduced_motion"])

    # ---- video mode stays as it is ----
    def test_video_mode_refuses_the_new_settings_and_steps(self):
        for extra in (("--size", "phone"), ("--frames",), ("--reduced-motion",)):
            self.assertEqual(self.run_cli(WIDE[:1], *extra, mode="video"), 2, extra)
            self.assertIn("test mode", self.report()["summary"])
        self.assertEqual(self.run_cli(WIDE, mode="video"), 2)
        self.assertIn("test mode", self.report()["summary"])

    def test_map_mode_refuses_the_new_settings(self):
        code = walkthrough.main(["run", "--mode", "map", "--map", "nowhere.md", "--entries", "a", "--out", str(self.out),
                                 "--start", self.url, "--size", "phone"])
        self.assertEqual(code, 2)
        self.assertIn("--steps", self.report()["summary"])


if __name__ == "__main__":
    unittest.main()
