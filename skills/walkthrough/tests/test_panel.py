"""Tests for panel mode (recorder, marks, timeline, masks, gate) on fake inputs: no screen, no browser.
Run: py -3.12 skills/walkthrough/tests/test_panel.py   (needs ffmpeg)"""
import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import panel  # noqa: E402
import video  # noqa: E402
import walkthrough  # noqa: E402

FF = video.find_ffmpeg()
FAKE = ["-re", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=20"]  # stands in for the screen


class PureTest(unittest.TestCase):
    def test_even_rect(self):
        self.assertEqual(panel.even_rect(11, 13, 101, 99), (11, 13, 100, 98))  # origin kept so masks line up
        with self.assertRaises(ValueError):
            panel.even_rect(0, 0, 0, 50)

    def test_gate_stops_on_his_clicks(self):
        for t in ("Sign in with Google", "Log in", "Password", "Authorize app", "Allow access", "Grant permissions",
                  "Install on org", "Card number", "Pay now", "Start free trial", "Upgrade plan", "Enter verification code",
                  "https://accounts.google.com/o/oauth2/auth", "Continue with SSO"):
            self.assertTrue(panel.is_his_click(t), t)
        for t in ("Save", "Open settings", "Create project", "Next", ""):
            self.assertFalse(panel.is_his_click(t), t)

    def test_timeline_spans_wait_and_cut(self):
        marks = [{"t": 1.0, "caption": "A"}, {"t": 4.0, "caption": "B", "wait": True},
                 {"t": 14.0, "caption": "C", "cut": True}, {"t": 20.0, "caption": "D"}]
        tl = panel.timeline(marks, 24.0)
        self.assertEqual([(s["caption"], s["start"], s["end"]) for s in tl["spans"]],
                         [("A", 1.0, 4.0), ("B", 4.0, 14.0), ("D", 20.0, 24.0)])  # the cut step has no caption
        self.assertEqual(tl["quiet"], [(4.0 + video.QUIET_LEAD, 14.0)])
        # raw 0-1 (before first mark) and 14-20 (cut) are dropped; 1-4.6 normal, 4.6-14 sped up, 20-24 normal
        self.assertEqual(tl["plan"], [(1.0, 4.6, 1.0), (4.6, 14.0, video.SPEEDUP), (20.0, 24.0, 1.0)])

    def test_cover_leaves_no_gap(self):
        self.assertEqual(panel.cover([3.0, 3.4]), [3.0, 4.0])  # 3.5 to 3.9 is in a tile too
        self.assertEqual(panel.cover([3.0, 3.0, 3.5]), [3.0, 4.0])
        self.assertEqual(panel.cover([1.0, 5.0]), [1.0, 5.0])
        ts = [0.0, 0.3, 0.9, 1.7, 2.0, 6.2]
        tiles = panel.cover(ts)
        for t in ts:  # every frame of every moment's second sits in some tile
            for f in range(-12, 13):
                x = t + f * 0.04
                self.assertTrue(any(c - 0.5 - 1e-6 <= x <= c + 0.5 + 1e-6 for c in tiles), (t, x, tiles))

    def test_short_wait_is_not_sped_up(self):
        tl = panel.timeline([{"t": 0.0, "caption": "A", "wait": True}, {"t": 1.0, "caption": "B"}], 3.0)
        self.assertEqual(tl["quiet"], [])


@unittest.skipUnless(FF, "ffmpeg not found")
class RecordTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        if panel.recording(self.dir):
            panel.stop(self.dir)
        self.tmp.cleanup()

    def test_masks_are_solid_in_the_file(self):
        out = self.dir / "raw.mkv"
        cmd = panel.rec_cmd(FF, (0, 0, 320, 240), out, masks=[(40, 40, 100, 60)], source=FAKE, seconds=1)
        subprocess.run(cmd, capture_output=True, timeout=60, check=True)
        for box, solid in (("100:60:40:40", True), ("100:60:200:150", False)):
            r = subprocess.run([FF, "-i", str(out), "-vf", f"crop={box},signalstats,metadata=print", "-frames:v", "1",
                                "-f", "null", "-"], capture_output=True, text=True, timeout=60)
            ymax = int([l for l in r.stderr.splitlines() if "YMAX" in l][-1].split("=")[1])
            self.assertEqual(ymax <= 20, solid, f"{box} ymax={ymax}")  # black is 16 in video range, plus codec noise

    def test_start_mark_stop_assemble(self):
        panel.start(FF, self.dir, (0, 0, 320, 240), source=FAKE)
        self.assertTrue(panel.recording(self.dir))
        panel.mark(self.dir, "Open the page")
        time.sleep(1.2)
        panel.mark(self.dir, "Press the button")
        time.sleep(1.2)
        panel.stop(self.dir)
        self.assertFalse(panel.recording(self.dir))
        out = self.dir / "out"
        rep = panel.assemble(FF, self.dir, out)
        self.assertTrue((out / "walkthrough.mp4").stat().st_size > 1000)
        info = subprocess.run([FF, "-i", str(out / "walkthrough.mp4")], capture_output=True, text=True).stderr
        h, m, s = info.split("Duration: ")[1].split(",")[0].split(":")
        self.assertAlmostEqual(int(h) * 3600 + int(m) * 60 + float(s), rep["final_seconds"], delta=1.0)  # no lost tail
        caps = json.loads((out / "captions.json").read_text())
        self.assertEqual([c["caption"] for c in caps], ["Open the page", "Press the button"])
        self.assertEqual(rep["review_pack"]["tiles"], 2)
        self.assertTrue((out / "contact-sheet.png").exists())
        # the existing review command works on a panel run unchanged
        self.assertEqual(walkthrough.main(["review", "--out", str(out)]), 0)
        self.assertIn("Open the page", (out / "review-brief.md").read_text(encoding="utf-8"))

    def test_still_picks_the_tile_moment(self):
        panel.start(FF, self.dir, (0, 0, 320, 240), source=FAKE)
        panel.mark(self.dir, "Point at the issue")
        time.sleep(0.4)
        panel.still(self.dir)
        time.sleep(2.0)
        panel.mark(self.dir, "See the checklist")
        time.sleep(1.2)
        panel.stop(self.dir)
        rep = panel.assemble(FF, self.dir, self.dir / "out")
        caps = json.loads((self.dir / "out" / "captions.json").read_text())
        self.assertEqual([c["caption"] for c in caps], ["Point at the issue", "See the checklist"])  # no extra step
        self.assertAlmostEqual(caps[0]["still"], 0.4, delta=0.3)  # not the midpoint (~1.2 s)
        self.assertNotIn("still", caps[1])
        self.assertEqual(rep["review_pack"]["tiles"], 2)

    def test_time_limit_ends_cleanly(self):
        old, panel.MAX_SECONDS = panel.MAX_SECONDS, 2
        try:
            panel.start(FF, self.dir, (0, 0, 320, 240), source=FAKE)
        finally:
            panel.MAX_SECONDS = old
        panel.mark(self.dir, "Only step")
        time.sleep(4)
        self.assertFalse(panel.recording(self.dir))
        self.assertAlmostEqual(panel.stop(self.dir), 2.0, delta=1.0)  # stop after the limit still works
        panel.assemble(FF, self.dir, self.dir / "out")
        self.assertTrue((self.dir / "out" / "walkthrough.mp4").exists())

    def test_bad_recorder_is_an_error_at_start(self):
        with self.assertRaises(OSError):
            panel.start(str(self.dir / "no-such-ffmpeg"), self.dir, (0, 0, 320, 240))

    def test_recorder_opens_no_window(self):
        # a real run had a black console window over the pane: ffmpeg must start with CREATE_NO_WINDOW
        (self.dir / "rec-cmd.json").write_text(json.dumps(["ffmpeg"]))
        seen = {}

        class Done:
            def __init__(self, cmd, **kw):
                seen.update(kw)

            def poll(self):
                return 0

            def wait(self):
                return 0

        old, panel.subprocess.Popen = panel.subprocess.Popen, Done
        try:
            panel._rec(self.dir)
        finally:
            panel.subprocess.Popen = old
        if sys.platform == "win32":
            self.assertTrue(seen.get("creationflags", 0) & subprocess.CREATE_NO_WINDOW)

    def test_beat_gone_mid_check_is_not_recording(self):
        # the recorder deletes rec.beat as it ends; if that lands between a check and the read, it is "not recording"
        beat = self.dir / "rec.beat"
        beat.touch()
        real, seen = Path.stat, []

        def vanish(p, *a, **kw):  # the first look at rec.beat works, then the recorder deletes it
            if p.name == "rec.beat":
                seen.append(1)
                if len(seen) > 1:
                    p.unlink(missing_ok=True)
            return real(p, *a, **kw)

        Path.stat = vanish
        try:
            self.assertIn(panel.recording(self.dir), (True, False))  # must not raise FileNotFoundError
            self.assertFalse(panel.recording(self.dir))  # and once it is gone: not recording
        finally:
            Path.stat = real

    def test_press_clicks_when_the_ring_shows(self):
        # Dom saw the ring seconds before the page changed: press() must click in the same moment as the ring
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("needs Playwright")
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page()
            page.set_content('<button id="go" style="margin:200px" onclick="window.hit = {ring: '
                             '!!document.querySelector(\'.__wt_ring\'), at: performance.now()}">Go</button>')
            page.add_script_tag(path=str(Path(panel.__file__).with_name("overlay.js")))
            t0 = page.evaluate("performance.now()")
            r = page.evaluate("__wt.press(document.querySelector('#go'), 200)")
            hit = page.evaluate("window.hit")
            cur = page.evaluate("document.getElementById('__wt_cur').style.transform")
            b.close()
        self.assertTrue(hit and hit["ring"])  # the ring is on screen when the click lands
        self.assertLess(hit["at"] - t0, 1500)  # glide + short settle, no tool-call gap
        self.assertEqual(cur, f"translate({r['x'] + r['width'] / 2:g}px, {r['y'] + r['height'] / 2:g}px)")

    def gray(self, png):
        """(width, height, 8-bit gray pixels) of a PNG, with ffmpeg only."""
        r = subprocess.run([FF, "-hide_banner", "-i", str(png), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                           capture_output=True, timeout=60)
        w, h = map(int, re.search(rb", (\d+)x(\d+)", r.stderr).groups())
        return w, h, r.stdout

    def white_cells(self, png):
        w, h, px = self.gray(png)
        cw, ch = (w - 16) // 5, (h - 16) // 5  # 5 x 5 cells, 4 px red padding between
        n = 0
        for row in range(5):
            for col in range(5):
                x0, y0 = col * (cw + 4), row * (ch + 4)
                cell = [px[y * w + x] for y in range(y0, y0 + ch, 8) for x in range(x0, x0 + cw, 8)]
                n += sum(cell) / len(cell) > 230
        return n

    def test_tile_catches_a_flash_between_steps(self):
        # a real render showed an email for 0.4 s at a page change while one frame per step looked clean
        flash = ["-re", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=20,drawbox=x=0:y=0:w=320:h=240:"
                 "color=white:t=fill:enable='between(t,3.0,3.2)'"]
        panel.start(FF, self.dir, (0, 0, 320, 240), source=flash)
        panel.mark(self.dir, "Open the page")
        time.sleep(1.2)
        panel.mark(self.dir, "Press the button")
        time.sleep(3.5)
        panel.stop(self.dir)
        out = self.dir / "out"
        panel.assemble(FF, self.dir, out)
        mp4 = out / "walkthrough.mp4"
        ts = panel.moments(FF, mp4)
        caps = [c["start"] for c in json.loads((out / "captions.json").read_text())]
        for c in caps:  # every step start is a moment (or sits inside one's window)
            self.assertTrue(any(abs(c - t) <= 0.5 + 1e-6 for t in ts), (c, ts))
        found = [t for t in ts if all(abs(t - c) >= 0.5 for c in caps)]  # the flash is not at a step start
        self.assertTrue(found, ts)
        best = 0
        for t in found:
            panel.tile(FF, mp4, t, self.dir / f"t{t}.png")
            best = max(best, self.white_cells(self.dir / f"t{t}.png"))
        self.assertTrue(3 <= best <= 8, best)  # the 0.2 s flash, frame by frame (25 fps), and not the whole second

    def test_tile_cli_at_the_end_with_a_crop(self):
        mp4 = self.dir / "v.mp4"
        subprocess.run([FF, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:d=2",
                        "-pix_fmt", "yuv420p", str(mp4)], check=True, timeout=60)
        tiles = self.dir / "tiles"
        self.assertEqual(panel.main(["tile", "--video", str(mp4), "--out", str(tiles), "--at", "1.9",
                                     "--crop", "11", "21", "101", "51"]), 0)
        w, h, _ = self.gray(tiles / "tile-0001.90s.png")
        self.assertEqual((w, h), (5 * 101 + 16, 5 * 51 + 16))  # crop kept 1:1; a short last window still makes a tile
        self.assertEqual(panel.main(["tile", "--video", str(self.dir / "none.mp4"), "--out", str(tiles),
                                     "--at", "1"]), 2)  # a bad video is a plain error, no traceback

    def test_stop_without_recording_is_a_clear_error(self):
        with self.assertRaises(ValueError):
            panel.stop(self.dir)


if __name__ == "__main__":
    unittest.main()
