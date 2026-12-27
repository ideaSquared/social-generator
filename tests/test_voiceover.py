"""The voiceover skill: where a recording may be cut."""
import importlib.util
import unittest
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / '.claude/skills/voiceover/common.py'
spec = importlib.util.spec_from_file_location('voiceover_common', FILE)
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)


class Quiet(unittest.TestCase):
    def test_a_badly_timed_word_is_not_a_pause(self):
        # "15 quid" was timed as 15 ending at 0.75 and quid starting at 1.55, but the voice never stopped
        self.assertEqual(common.quiet([[0.2, 2.9]], .75, 1.55), 0)

    def test_a_real_pause_is_measured(self):
        self.assertAlmostEqual(common.quiet([[0, 1.0], [1.6, 3.0]], .9, 1.7), .6)

    def test_silence_before_the_next_word_counts(self):
        self.assertAlmostEqual(common.quiet([[0, 1.0]], .9, 1.7), .7)


if __name__ == '__main__':
    unittest.main()
