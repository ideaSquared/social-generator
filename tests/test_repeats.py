import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.claude/skills/talking-video'))
import repeats  # noqa: E402


class Repeats(unittest.TestCase):
    def test_a_start_that_is_said_again_after_a_pause_is_found(self):
        self.assertEqual(repeats.twice(['It is free.', 'Bread rises', 'Bread rises in the warm.']), [(2, 'bread rises')])

    def test_the_end_of_a_line_said_again_is_found(self):
        self.assertEqual(repeats.twice(['We tried it last year and it did...', 'It did that twice.']), [(1, 'it did')])

    def test_one_shared_word_or_a_new_line_is_not(self):
        self.assertEqual(repeats.twice(['I bake it.', 'It cools.', 'And we eat it.', 'And you?']), [])


if __name__ == '__main__':
    unittest.main()
