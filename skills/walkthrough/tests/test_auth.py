"""Tests for sign in once, then run hidden (login / run --auth / logout). Fake site and a scratch auth folder only.
Run: py -3.12 skills/walkthrough/tests/test_auth.py   (needs Playwright + Chromium; the video test needs ffmpeg)"""
import contextlib
import functools
import http.server
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import walkthrough  # noqa: E402
import test_walkthrough as tw  # noqa: E402  (module import, so pytest does not collect its tests twice)

SIGNED_IN = [{"do": "expect", "text": "Signed in as Test User 01", "caption": "See the signed-in page"}]


def cookie(value, expires):
    return {"name": "fake_session", "value": value, "domain": "127.0.0.1", "path": "/", "expires": expires,
            "httpOnly": False, "secure": False, "sameSite": "Lax"}


class AuthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(tw.Quiet, directory=str(HERE / "fixture_site"))
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.out = self.root / "out"
        self.auth = self.root / "auth"  # never the real ~/.walkthrough-auth
        self.old = os.environ.get("WALKTHROUGH_AUTH_DIR")
        os.environ["WALKTHROUGH_AUTH_DIR"] = str(self.auth)

    def tearDown(self):
        if self.old is None:
            os.environ.pop("WALKTHROUGH_AUTH_DIR", None)
        else:
            os.environ["WALKTHROUGH_AUTH_DIR"] = self.old
        self.tmp.cleanup()

    @staticmethod
    def sign_in(page):
        """Scripted stand-in for Dom: types made-up details, signs in, closes the window."""
        page.get_by_label("Email").fill("test.user01@example.test")
        page.get_by_label("Password").fill("not-a-real-password")
        page.get_by_role("button", name="Sign in").click()
        page.get_by_text("Signed in as Test User 01").wait_for()
        page.close()

    def run_cli(self, *extra, mode="test", steps=SIGNED_IN):
        p = self.root / "steps.json"
        p.write_text(json.dumps({"steps": steps}))
        return walkthrough.main(["run", "--steps", str(p), "--out", str(self.out), "--mode", mode,
                                 "--start", self.url + "account.html", *extra])

    def summary(self):
        return json.loads((self.out / "report.json").read_text())["summary"]

    def save_state(self, *cookies):
        self.auth.mkdir(parents=True, exist_ok=True)
        (self.auth / "fakeshop.json").write_text(json.dumps({"cookies": list(cookies), "origins": []}))

    def test_login_then_hidden_run_is_signed_in_then_logout(self):
        self.assertEqual(walkthrough.login("fakeshop", self.url + "login.html", person=self.sign_in, headless=True), 0)
        saved = self.auth / "fakeshop.json"
        names = [c["name"] for c in json.loads(saved.read_text())["cookies"]]
        self.assertIn("fake_session", names)
        self.assertEqual(self.run_cli("--auth", "fakeshop"), 0)
        leaked = [f.name for f in self.out.rglob("*") if f.is_file() and "fake_session" in f.read_text(errors="ignore")]
        self.assertEqual(leaked, [])  # the sign-in never lands in the output
        self.assertEqual(self.run_cli(), 1)  # the same run without it is sent to sign-in
        self.assertEqual(walkthrough.main(["logout", "--site", "fakeshop"]), 0)
        self.assertFalse(saved.exists())
        self.assertEqual(walkthrough.main(["logout", "--site", "fakeshop"]), 0)  # already gone: still fine

    def test_closing_before_sign_in_saves_nothing(self):
        with self.assertRaisesRegex(ValueError, "sign in before you close"):
            walkthrough.login("fakeshop", self.url + "login.html", person=lambda page: page.close(), headless=True)
        self.assertFalse((self.auth / "fakeshop.json").exists())
        self.save_state()  # an empty saved sign-in is refused too
        self.assertEqual(self.run_cli("--auth", "fakeshop"), 2)
        self.assertTrue(self.summary().startswith("sign in again"))

    def test_video_run_with_auth_records(self):
        self.save_state(cookie("ok", time.time() + 3600))
        self.assertEqual(self.run_cli("--auth", "fakeshop", "--step-timeout", "8", mode="video"), 0)
        self.assertTrue((self.out / "walkthrough.mp4").is_file())

    def test_auth_inside_a_git_repo_is_refused(self):
        for git in ("dir", "file"):  # a worktree has a .git file, not a folder
            repo = self.root / f"repo-{git}"
            repo.mkdir()
            (repo / ".git").mkdir() if git == "dir" else (repo / ".git").write_text("gitdir: elsewhere")
            os.environ["WALKTHROUGH_AUTH_DIR"] = str(repo / "auth")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(walkthrough.main(["login", "--site", "fakeshop", "--start", self.url]), 2)
            self.assertIn("git repo", err.getvalue())
            self.assertFalse((repo / "auth").exists())
            self.assertEqual(self.run_cli("--auth", "fakeshop"), 2)
            self.assertIn("git repo", self.summary())

    def test_expired_sign_in_is_one_plain_sentence(self):
        want = "sign in again: walkthrough.py login --site fakeshop --start <sign-in URL>"
        self.save_state(cookie("ok", time.time() - 60))  # expired by date: caught before the browser opens
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.run_cli("--auth", "fakeshop"), 2)
        self.assertEqual(self.summary(), want)
        self.assertNotIn("Traceback", out.getvalue() + err.getvalue())
        (self.out / "walkthrough.mp4").write_text("an older video")  # checked before old output is cleared
        self.assertEqual(self.run_cli("--auth", "fakeshop", mode="video"), 2)
        self.assertTrue((self.out / "walkthrough.mp4").exists())
        self.save_state(cookie("old", time.time() + 3600))  # in date, but the site sends us to its sign-in page
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.run_cli("--auth", "fakeshop"), 1)
        self.assertEqual(self.summary(), want)
        self.assertNotIn("Traceback", out.getvalue() + err.getvalue())

    def test_missing_sign_in_and_bad_names(self):
        self.assertEqual(self.run_cli("--auth", "nosuch"), 2)
        self.assertIn("login --site nosuch", self.summary())
        self.assertEqual(self.run_cli("--auth", ""), 2)  # empty is refused, never a silent unsigned run
        for bad in ("../x", "a/b", ".hidden", "", "nul", "COM1.x"):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(walkthrough.main(["login", "--site", bad, "--start", self.url]), 2, bad)
                self.assertEqual(walkthrough.main(["logout", "--site", bad]), 2, bad)
        self.assertFalse(self.auth.exists())
        self.assertEqual(walkthrough.main(["run", "--mode", "explainer", "--script", "x.json", "--out", str(self.out),
                                           "--auth", "fakeshop"]), 2)
        self.assertIn("--auth", self.summary())


if __name__ == "__main__":
    unittest.main()
