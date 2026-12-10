"""The plain-words check lets a stuck report say "I could not". Unfortunately is still blocked."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import prose


def test_could_not_passes():
    for text in ("I could not run the suite.", "I couldn't run the suite.", "I was unable to merge.", "I am unable to merge."):
        assert prose.problem(text) is None


def test_unfortunately_still_blocked():
    assert prose.problem("Unfortunately the suite failed.")


def test_word_limit_stays():
    assert prose.problem(" ".join(["word"] * 26))
