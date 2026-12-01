"""Tests for --voice. Run: py -3.12 skills/walkthrough/tests/test_voice.py
Uses the `fake` provider and a local fake ElevenLabs server only: these tests never call Higgsfield or ElevenLabs
(both cost credits)."""
import contextlib
import functools
import http.server
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import voice  # noqa: E402
import walkthrough  # noqa: E402

LONG = "Press the Save button to store your name"  # 40 chars: fake clip ~5.1 s, longer than its 3.6 s reading time
STEPS = [
    {"do": "goto", "url": "/", "caption": "Open the shop"},
    {"do": "click", "role": "button", "name": "Save", "caption": LONG},
    {"do": "expect", "text": "Fake shop", "caption": "See the title", "say": "Hi"},
]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


FAKE_KEY = "sk_fake_t69_0123456789abcdef"  # planted; must never land in a file


@contextlib.contextmanager
def fake_elevenlabs(status=200):
    """A local stand-in for api.elevenlabs.io: records (path, key, body) and answers with a short mp3 tone.
    The 401 body echoes the key, so the test proves the skill scrubs it."""
    with tempfile.TemporaryDirectory() as d:
        mp3 = Path(d) / "tone.mp3"
        subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "sine=frequency=330:duration=0.6", str(mp3)], check=True, timeout=60)
        audio, calls = mp3.read_bytes(), []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                key = self.headers.get("xi-api-key")
                calls.append((self.path, key, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                body = audio if status == 200 else json.dumps(
                    {"detail": {"status": "invalid_api_key", "message": f"bad key {key}"}}).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        srv.calls = calls
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with unittest.mock.patch.object(voice, "EL_URL", f"http://127.0.0.1:{srv.server_address[1]}"):
                yield srv
        finally:
            srv.shutdown()


def probe(path, *args):
    r = subprocess.run([shutil.which("ffprobe") or "ffprobe", "-v", "error", *args, str(path)],
                       capture_output=True, text=True, timeout=60)
    return r.stdout.strip()


class VoiceTest(unittest.TestCase):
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
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.out = Path(self.tmp.name) / "out"
        self.steps = Path(self.tmp.name) / "steps.json"
        self.steps.write_text(json.dumps({"steps": STEPS}))
        voice.MADE.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, *extra):
        code = walkthrough.main(["run", "--steps", str(self.steps), "--out", str(self.out), "--mode", "video",
                                 "--start", self.url, "--step-timeout", "8", "--voice", *extra])
        return code, json.loads((self.out / "report.json").read_text())

    def test_fake_voice_cached_timed_and_mixed(self):
        code, rep = self.go("--voice-provider", "fake")
        self.assertEqual(code, 0)
        self.assertEqual(sorted(voice.MADE), sorted([STEPS[0]["caption"], LONG, "Hi"]))  # `say` overrides the caption
        self.assertTrue(rep["voice"].startswith("fake fake: 3 clips, 3 new"), rep["voice"])
        mp4 = self.out / rep["video"]
        self.assertEqual(probe(mp4, "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0"), "audio")
        caps = json.loads((self.out / "captions.json").read_text())
        long_clip = 0.3 + 0.12 * len(LONG)
        self.assertGreaterEqual(caps[1]["end"] - caps[1]["start"], long_clip + 0.3)  # held for the clip, not the 3.6 s reading time
        self.assertGreaterEqual(caps[1]["end"] - caps[1]["start"] - (3.6 + 0.05), 0.5)
        # unchanged lines are not voiced again: same cache, zero new clips
        voice.MADE.clear()
        code, rep = self.go("--voice-provider", "fake")
        self.assertEqual(code, 0)
        self.assertEqual(voice.MADE, [])
        self.assertIn("3 clips, 0 new", rep["voice"])
        # one reworded line voices just that line
        STEPS2 = [dict(s) for s in STEPS]
        STEPS2[0]["caption"] = "Open the store"
        self.steps.write_text(json.dumps({"steps": STEPS2}))
        self.go("--voice-provider", "fake")
        self.assertEqual(voice.MADE, ["Open the store"])

    def test_failing_provider_falls_back_to_captions_only(self):
        class Broken(voice.Fake):
            def make(self, text, dest):
                raise voice.VoiceError("boom")
        voice.PROVIDERS["fake"] = Broken
        try:
            code, rep = self.go("--voice-provider", "fake")
        finally:
            voice.PROVIDERS["fake"] = voice.Fake
        self.assertEqual(code, 0)
        self.assertEqual(rep["voice"], "fallback: captions only (boom)")
        self.assertEqual(probe(self.out / rep["video"], "-select_streams", "a", "-show_entries", "stream=codec_type",
                               "-of", "csv=p=0"), "")
        self.assertTrue((self.out / "captions.json").is_file())

    def test_missing_hf_falls_back_and_does_not_sapi(self):
        with unittest.mock.patch.object(voice, "find_hf", return_value=None):
            code, rep = self.go("--voice-provider", "hf")
        self.assertEqual(code, 0)
        self.assertTrue(rep["voice"].startswith("fallback: captions only (Higgsfield CLI not found"), rep["voice"])

    def test_elevenlabs_voices_the_mp4_and_keeps_the_key_out_of_every_file(self):
        with fake_elevenlabs() as srv, unittest.mock.patch.dict("os.environ", {voice.EL_KEY: FAKE_KEY}):
            code, rep = self.go("--voice-provider", "elevenlabs", "--eleven-voice", "v-test", "--eleven-model", "m-test")
        self.assertEqual(code, 0)
        self.assertTrue(rep["voice"].startswith("elevenlabs m-test: 3 clips, 3 new"), rep["voice"])
        self.assertEqual(probe(self.out / rep["video"], "-select_streams", "a", "-show_entries", "stream=codec_type",
                               "-of", "csv=p=0"), "audio")
        self.assertEqual(len(srv.calls), 3)
        for path, key, body in srv.calls:
            self.assertEqual((path, key, body["model_id"]), ("/v1/text-to-speech/v-test?output_format=mp3_44100_128",
                                                             FAKE_KEY, "m-test"))
        for f in Path(self.tmp.name).rglob("*"):  # out dir and voice cache: the key is in no file
            if f.is_file():
                self.assertNotIn(FAKE_KEY.encode(), f.read_bytes(), f)

    def test_elevenlabs_without_a_key_falls_back_to_captions(self):
        with unittest.mock.patch.dict("os.environ", {voice.EL_KEY: ""}):
            code, rep = self.go("--voice-provider", "elevenlabs")
        self.assertEqual(code, 0)
        self.assertTrue(rep["voice"].startswith("fallback: captions only (ELEVENLABS_API_KEY not set"), rep["voice"])
        self.assertEqual(probe(self.out / rep["video"], "-select_streams", "a", "-show_entries", "stream=codec_type",
                               "-of", "csv=p=0"), "")

    def test_elevenlabs_refused_call_falls_back_and_says_why(self):
        with fake_elevenlabs(status=401) as srv, unittest.mock.patch.dict("os.environ", {voice.EL_KEY: FAKE_KEY}):
            code, rep = self.go("--voice-provider", "elevenlabs")
        self.assertEqual(code, 0)
        self.assertEqual(len(srv.calls), 1)  # stops at the first failed line
        self.assertTrue(rep["voice"].startswith("fallback: captions only (ElevenLabs HTTP 401"), rep["voice"])
        self.assertIn("invalid_api_key", rep["voice"])
        self.assertNotIn(FAKE_KEY, (self.out / "report.json").read_text())

    def test_elevenlabs_rejects_a_damaged_key_without_quoting_it(self):
        for bad in (FAKE_KEY + "\nmore", FAKE_KEY + "’"):  # a newline; a curly quote (not Latin-1)
            with unittest.mock.patch.dict("os.environ", {voice.EL_KEY: bad}):
                with self.assertRaises(voice.VoiceError) as cm:
                    voice.ElevenLabs("ffmpeg")
            self.assertNotIn(FAKE_KEY, str(cm.exception))
            self.assertNotIn("’", str(cm.exception))

    def test_find_hf_resolves_npm_shim_to_bundled_exe(self):
        d = Path(self.tmp.name) / "npm"
        exe = d / "node_modules" / "@higgsfield" / "cli" / "vendor" / "hf.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("")
        (d / "higgsfield.cmd").write_text("")
        self.assertEqual(voice.find_hf(str(d / "higgsfield.cmd")), str(exe))


if __name__ == "__main__":
    unittest.main()
