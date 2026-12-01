"""Seam 1: fetch.py on two clips made here with ffmpeg, one with speech and one silent. Run from HQ:
    python -m pytest skills/content-intake/tests
No media is kept: both clips live in a temp folder that is deleted at the end."""
import importlib.util
import json
import os
import unittest.mock
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import fetch  # noqa: E402

FFMPEG = fetch.find_tool("ffmpeg", None, "INTAKE_FFMPEG")
WHISPER = fetch.find_whisper_python()
SPEECH = "The quick brown fox jumps over the lazy dog."


def ff(*args):
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", *map(str, args)], check=True, stdin=subprocess.DEVNULL)


def say(text, dest):
    """A spoken WAV. shortcut: Windows speech only (HQ's PC); add macOS `say` if the tests move to the Mac."""
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.SetOutputToWaveFile($env:T58_OUT); $s.Speak($env:T58_TEXT); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], check=True,
                   env={**os.environ, "T58_OUT": str(dest), "T58_TEXT": text}, stdin=subprocess.DEVNULL)


@unittest.skipUnless(FFMPEG, "ffmpeg not found")
class FixtureClips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="t58-"))
        cls.silent = cls.tmp / "silent.mp4"  # 22 s: 6 frames on a 4-wide sheet, so the last row is part-filled
        ff("-f", "lavfi", "-i", "testsrc=size=320x180:rate=5:duration=22", "-c:v", "libx264", "-pix_fmt",
           "yuv420p", cls.silent)
        cls.speech = None
        if os.name == "nt":
            say(SPEECH, cls.tmp / "speech.wav")
            cls.speech = cls.tmp / "speech.mp4"
            ff("-f", "lavfi", "-i", "testsrc=size=320x180:rate=5:duration=6", "-i", cls.tmp / "speech.wav",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", cls.speech)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_fetch(self, clip, name):
        out = self.tmp / name
        r = subprocess.run([sys.executable, "-I", HERE.parent / "fetch.py", clip, "--out", out, "--model", "base"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
        meta_text = (out / "metadata.json").read_text(encoding="utf-8")
        self.assertEqual(fetch.scan(meta_text), [], "saved metadata failed the credential scan")
        return r, out, json.loads(meta_text), r.stdout.strip().splitlines()[-1]

    def assert_nonempty(self, path):
        self.assertTrue(path.is_file() and path.stat().st_size > 0, f"{path.name} missing or empty")

    def test_clip_with_speech(self):
        if not self.speech:
            self.skipTest("no speech synthesiser here (Windows only)")
        if not WHISPER:
            self.skipTest("no Python with faster-whisper (set INTAKE_WHISPER_PYTHON)")
        r, out, meta, line = self.run_fetch(self.speech, "speech-out")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(line, "Evidence: full media and transcript (runtime 0:0%d). Failed: none."
                         % int(meta["runtime_s"]))
        for name in ("audio.wav", "transcript.txt", "contact-sheet.jpg", "metadata.json", "frames/frame-01.jpg"):
            self.assert_nonempty(out / name)
        self.assertIn("fox", (out / "transcript.txt").read_text(encoding="utf-8").lower())
        self.assertEqual(meta["evidence"], fetch.FULL)
        self.assertEqual(meta["source"], "speech.mp4")  # a file name, never a local path

    def test_silent_clip(self):
        r, out, meta, line = self.run_fetch(self.silent, "silent-out")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(line, "Evidence: full media, silent (no audio stream) (runtime 0:22). Failed: none.")
        self.assertFalse((out / "audio.wav").exists(), "a silent clip must make no audio file")
        self.assertFalse((out / "transcript.txt").exists(), "a silent clip must make no transcript")
        self.assert_nonempty(out / "contact-sheet.jpg")
        self.assertEqual(meta["frames"], 6)
        self.assertEqual(len(list((out / "frames").glob("frame-*.jpg"))), 6)
        self.assertIsNone(meta["audio_stream"])

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow not installed")
    def test_sheet_keeps_its_last_row(self):
        _, out, _, _ = self.run_fetch(self.silent, "sheet-out")
        from PIL import Image, ImageStat
        fw, fh = Image.open(out / "frames" / "frame-06.jpg").size
        sheet = Image.open(out / "contact-sheet.jpg").convert("L")
        self.assertEqual(sheet.size, (4 * fw, 2 * fh))  # 6 frames need 2 rows of 4
        cell = lambda col, row: ImageStat.Stat(sheet.crop((col * fw, row * fh, (col + 1) * fw, (row + 1) * fh))).mean[0]
        self.assertGreater(cell(1, 1), 30, "frame 6 is missing from the last row")
        self.assertLess(cell(3, 1), 5, "the unused cells should be blank")

    def test_failed_download_still_writes_a_clean_record(self):
        def blocked(url, ytdlp, ffmpeg, failed):  # an error message that holds an IP address
            failed.append("download: Unable to connect to 203.0.113.5")
            return None, {}
        with unittest.mock.patch.object(fetch, "download", blocked):
            meta = fetch.intake("https://example.com/v?token=abc", self.tmp / "blocked-out")
        saved = json.loads((self.tmp / "blocked-out" / "metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["evidence"], fetch.NOTHING)
        self.assertEqual(saved["failed"], ["[removed by the credential scan]"])
        self.assertEqual(saved["source"], "https://example.com/v")
        self.assertEqual(fetch.evidence_line(meta), "Evidence: nothing retrieved. Failed: [removed by the credential scan].")

    def carousel(self, name, colours, broken=()):
        """intake() on a made-up image carousel: yt-dlp is faked, and each slide's image is a solid colour made
        here. The entries are listed out of order, so slide order must come from playlist_index."""
        imgs = {}
        for c in colours:
            imgs[c] = self.tmp / f"{c}.png"
            if not imgs[c].exists():  # 4:5 like Instagram, except one square slide that must be padded
                ff("-f", "lavfi", "-i", f"color=c={c}:s={'200x200' if c == 'blue' else '400x500'}",
                   "-frames:v", "1", imgs[c])
        entries = [{"id": c, "playlist_index": i, "thumbnails": [
            {"url": f"https://cdn.example.com/{c}-small.jpg?oh=1&oe=2", "width": 150, "height": 150},
            {"url": f"https://cdn.example.com/{c}.heic?oh=1&oe=2", "width": 1080, "height": 1350}]}
            for i, c in enumerate(colours, 1)]
        info = {"_type": "playlist", "title": "Post by someone", "description": "A made-up carousel",
                "playlist_count": len(colours), "entries": entries[::-1]}

        def download(url, ytdlp, ffmpeg, failed):
            failed.append("download: ERROR: [Instagram] abc: No video formats found!")
            return None, info

        def get_image(url):
            c = url.split("/")[-1].split(".")[0]
            self.assertNotIn("-small", c, "the largest image must be fetched")
            if c in broken:
                raise OSError("HTTP Error 403: Forbidden")
            return imgs[c].read_bytes()

        with unittest.mock.patch.object(fetch, "download", download), \
                unittest.mock.patch.object(fetch, "get_image", get_image):
            meta = fetch.intake("https://www.instagram.com/p/abc/?igsh=x", self.tmp / name)
        out = self.tmp / name
        self.assertEqual(fetch.scan((out / "metadata.json").read_text(encoding="utf-8")), [])
        return meta, out, imgs

    def test_carousel_keeps_every_slide_in_order(self):
        colours = ["red", "lime", "blue", "yellow", "white"]
        meta, out, imgs = self.carousel("carousel-out", colours)
        self.assertEqual(fetch.evidence_line(meta), "Evidence: all images (slides 5 of 5). Failed: none.")
        for i, c in enumerate(colours, 1):  # PNG bytes under a .heic link: named by the bytes, kept as they are
            self.assertEqual((out / "slides" / f"slide-{i:02d}.png").read_bytes(), imgs[c].read_bytes())
        self.assert_nonempty(out / "contact-sheet.jpg")
        self.assertFalse((out / "frames").exists() or (out / "audio.wav").exists())
        if importlib.util.find_spec("PIL"):
            from PIL import Image
            sheet = Image.open(out / "contact-sheet.jpg").convert("RGB")
            self.assertEqual(sheet.size, (4 * 360, 2 * 450))  # 5 slides need 2 rows of 4
            self.assertGreater(sheet.getpixel((180, 675))[0], 200, "slide 5 is missing from the last row")
            r, g, b = sheet.getpixel((2 * 360 + 180, 225))
            self.assertTrue(b > 200 and r < 60, "slide 3 (blue) is not third on the first row")
            self.assertLess(sum(sheet.getpixel((2 * 360 + 180, 10))), 60, "a square slide should be padded")

    def test_carousel_with_a_blocked_slide(self):
        meta, out, _ = self.carousel("carousel-gap-out", ["red", "lime", "blue"], broken={"lime"})
        self.assertEqual(meta["evidence"], fetch.SOME_IMAGES)
        self.assertEqual(fetch.evidence_line(meta),
                         "Evidence: some images (slides missing) (slides 2 of 3). Failed: slide 2: HTTP Error 403: Forbidden.")
        self.assertEqual(sorted(p.name for p in (out / "slides").iterdir()), ["slide-01.png", "slide-03.png"])

    def test_local_image_is_one_slide(self):
        img = self.tmp / "drop.png"
        ff("-f", "lavfi", "-i", "color=c=red:s=300x300", "-frames:v", "1", img)
        meta = fetch.intake(img, self.tmp / "image-out")
        self.assertEqual(fetch.evidence_line(meta), "Evidence: all images (slides 1 of 1). Failed: none.")
        self.assertEqual((self.tmp / "image-out" / "slides" / "slide-01.png").read_bytes(), img.read_bytes())
        self.assertEqual(meta["source"], "drop.png")

    def test_site_cannot_point_a_slide_at_a_local_file(self):
        img = self.tmp / "secret.png"
        ff("-f", "lavfi", "-i", "color=c=red:s=50x50", "-frames:v", "1", img)
        failed = []
        (self.tmp / "file-link-out").mkdir()
        got = fetch.slides({"thumbnail": img.resolve().as_uri()}, FFMPEG, self.tmp / "file-link-out", failed)
        self.assertEqual((got, failed), ((0, 0, 1), ["slide 1: no web link to its image"]))

    def test_video_with_no_formats_is_not_an_image_post(self):
        def download(url, ytdlp, ffmpeg, failed):  # a Reel yt-dlp could not get: it has a cover and a duration
            failed.append("download: ERROR: [Instagram] abc: No video formats found!")
            return None, {"title": "Video by someone", "duration": 12.5,
                          "thumbnails": [{"url": "https://cdn.example.com/cover.jpg", "width": 1080, "height": 1920}]}
        with unittest.mock.patch.object(fetch, "download", download):
            meta = fetch.intake("https://www.instagram.com/reel/abc/", self.tmp / "reel-out")
        self.assertEqual(meta["evidence"], fetch.CAPTION)
        self.assertEqual(meta["failed"], ["download: ERROR: [Instagram] abc: No video formats found!"])
        self.assertFalse((self.tmp / "reel-out" / "slides").exists())

    def test_silent_frames_are_full_size(self):
        _, out, _, _ = self.run_fetch(self.silent, "full-out")
        r = subprocess.run([fetch.find_tool("ffprobe", None, None, near=FFMPEG), "-v", "error", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", out / "frames" / "frame-01.jpg"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(r.stdout.strip(), "320,180")  # the clip's own size, not the sheet's 360 wide

    def test_rerun_leaves_no_stale_audio(self):
        out = self.tmp / "reuse-out"
        out.mkdir()
        (out / "audio.wav").write_bytes(b"old")
        (out / "transcript.txt").write_text("old")
        _, out, meta, _ = self.run_fetch(self.silent, "reuse-out")
        self.assertFalse((out / "audio.wav").exists() or (out / "transcript.txt").exists())


class Metadata(unittest.TestCase):
    """The allowlist and the scrub, on a made-up yt-dlp info dict (no network)."""

    INFO = {
        "id": "abc123", "title": "A clip", "uploader": "Someone", "duration": 30,
        "webpage_url": "https://www.instagram.com/reel/abc123/?igsh=Zm9vYmFy&oh=00_AfSIG&oe=6740ABCD",
        "description": "Watch https://cdn.example.com/v.mp4?token=s3cr3tvalue&expires=1 and Cookie: sessionid=xyz",
        "tags": ["ok", "Bearer abcdefghijklmnopqrstuvwxyz0123"],
        "http_headers": {"Cookie": "sessionid=xyz"},
        "formats": [{"url": "https://scontent.cdninstagram.com/v.mp4?_nc_sid=1&oh=2&oe=3"}],
    }

    def test_only_allowlisted_and_clean(self):
        meta = fetch.clean_metadata(self.INFO)
        self.assertNotIn("http_headers", meta)
        self.assertNotIn("formats", meta)
        self.assertEqual(meta["webpage_url"], "https://www.instagram.com/reel/abc123/")
        self.assertEqual(meta["extractor_duration_s"], 30)
        self.assertNotIn("duration", meta)
        self.assertEqual(meta["tags"], ["ok"])
        self.assertEqual(fetch.scan(json.dumps(meta, indent=2)), [])

    def test_scan_catches_what_the_raw_info_holds(self):
        self.assertTrue(fetch.scan(json.dumps(self.INFO, indent=2)))

    def test_clean_url_keeps_only_the_video_id(self):
        self.assertEqual(fetch.clean_url("https://www.youtube.com/watch?v=jNQXAC9IVRw&si=abc#t=3"),
                         "https://www.youtube.com/watch?v=jNQXAC9IVRw")
        self.assertEqual(fetch.clean_url("https://youtu.be/jNQXAC9IVRw?si=abc"), "https://youtu.be/jNQXAC9IVRw")

    def test_timeout_is_a_failed_result(self):
        r = fetch.run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=1)
        self.assertEqual((r.returncode, fetch.why(r)), (-1, "timed out after 1 s"))

    def test_tools_ignore_a_callers_python_variables(self):
        # Hermes's code tool sets PYTHONPATH for its children; yt-dlp is a Python launcher that would read it
        bad = {"PYTHONHOME": os.devnull, "PYTHONPATH": os.devnull, "VIRTUAL_ENV": os.devnull}
        with unittest.mock.patch.dict(os.environ, bad):
            r = fetch.run([sys.executable, "-c", "import os; print(os.environ.get('PYTHONPATH'), 'ok')"])
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "None ok"))

    def test_why_keeps_the_error_line_not_the_advice_after_it(self):
        # yt-dlp's DRM refusal ends with advice; the diagnosis (blocked-downloads.md) needs the "[DRM]" line
        drm = ("[DRM] Extracting URL: https://open.spotify.com/episode/x\n"
               "ERROR: [DRM] The requested site is known to use DRM protection. It will NOT be supported.\n"
               "       Please DO NOT open an issue, unless you have evidence that the video is not DRM protected\n")
        self.assertIn("[DRM]", fetch.why(subprocess.CompletedProcess([], 1, "", drm)))
        self.assertEqual(fetch.why(subprocess.CompletedProcess([], 1, "", "warn\nlast line\n")), "last line")

    def test_image_ext_reads_the_bytes(self):
        self.assertEqual(fetch.image_ext(b"\xff\xd8\xff\xe0rest"), ".jpg")
        self.assertEqual(fetch.image_ext(b"RIFF\x00\x00\x00\x00WEBPVP8 "), ".webp")
        self.assertIsNone(fetch.image_ext(b"<html>"))

    def test_best_image_is_the_largest(self):
        e = {"thumbnails": [{"url": "a", "width": 1080, "height": 1350}, {"url": "b", "width": 320, "height": 400},
                            {"url": "c"}]}
        self.assertEqual(fetch.best_image(e), "a")
        self.assertEqual(fetch.best_image({"thumbnail": "t"}), "t")

    def test_sheet_plan(self):
        self.assertEqual(fetch.sheet_plan(3), (4, 4))
        self.assertEqual(fetch.sheet_plan(22), (6, 4))
        self.assertEqual(fetch.sheet_plan(3600), (16, 4))


if __name__ == "__main__":
    unittest.main()


