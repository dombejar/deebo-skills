"""scan.py on a made-up evidence folder: a clean file passes; a signed link or a cookie in any text file fails,
and the hit never prints the secret itself. Run from HQ:
    python -m pytest skills/content-intake/tests
The folder lives in a temp folder that is deleted at the end."""
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import scan  # noqa: E402

SIGNED = "https://scontent.cdninstagram.com/v/t50/clip.mp4?_nc_sid=a1b2c3&oh=00_AfB9xyzSECRET&oe=6740F00D"


class Scan(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="t63-scan-"))
        (self.dir / "frames").mkdir()
        (self.dir / "page-text.txt").write_text("NASA: new video from the camera roll.\n", encoding="utf-8")
        (self.dir / "metadata.json").write_text('{"evidence": "sampled frames"}\n', encoding="utf-8")
        # a JPEG whose bytes happen to hold a link: binary files are skipped, not misread as text
        (self.dir / "frames" / "frame-01.jpg").write_bytes(b"\xff\xd8\xff\x00" + SIGNED.encode())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_clean_folder_passes(self):
        self.assertEqual(scan.scan_paths([self.dir]), [])
        self.assertEqual(scan.main([str(self.dir)]), 0)

    def test_signed_link_and_cookie_fail_without_printing_them(self):
        (self.dir / "notes.md").write_text(f"source: {SIGNED}\n", encoding="utf-8")
        (self.dir / "frames" / "log.txt").write_text("x\nCookie: sessionid=4242SECRETVALUE\n", encoding="utf-8")
        hits = scan.scan_paths([self.dir])
        self.assertEqual(sorted((Path(f).name, n) for f, n, _, _ in hits), [("log.txt", 2), ("notes.md", 1)])
        printed = "\n".join(scan.format_hit(h) for h in hits)
        self.assertNotIn("SECRET", printed)
        self.assertEqual(scan.main([str(self.dir)]), 1)

    def test_a_reply_file_can_be_scanned_alone(self):
        reply = self.dir / "reply.txt"
        reply.write_text(f"Quick read. The clip is at {SIGNED}\n", encoding="utf-8")
        self.assertEqual(scan.main([str(reply)]), 1)

    def test_utf16_text_is_scanned_not_skipped(self):
        # Windows PowerShell 5.1's Out-File writes UTF-16 with a BOM; some tools write it without one
        (self.dir / "reply.txt").write_text(f"clip: {SIGNED}\n", encoding="utf-16")
        (self.dir / "deep" / "more").mkdir(parents=True)
        (self.dir / "deep" / "more" / "page-text.txt").write_text("sessionid=4242SECRETVALUE\n", encoding="utf-16-le")
        hits = scan.scan_paths([self.dir])
        self.assertEqual(sorted(Path(f).name for f, _, _, _ in hits), ["page-text.txt", "reply.txt"])

    def test_text_over_the_cap_fails_and_media_over_it_is_skipped(self):
        (self.dir / "big.txt").write_text("plain words\n" * 300, encoding="utf-8")
        (self.dir / "big.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"x" * 4000)
        with unittest.mock.patch.object(scan, "MAX_TEXT", 1000):
            hits = scan.scan_paths([self.dir])
        self.assertEqual([(Path(f).name, n) for f, n, _, _ in hits], [("big.txt", 0)])

    def test_missing_path_fails(self):
        self.assertEqual(scan.main([str(self.dir / "nope")]), 1)


if __name__ == "__main__":
    unittest.main()


