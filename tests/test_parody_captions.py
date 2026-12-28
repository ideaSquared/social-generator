import importlib.util
import unittest
from pathlib import Path

PAUSES = Path(__file__).resolve().parents[1] / '.claude/skills/elevenlabs/pauses.py'
spec = importlib.util.spec_from_file_location('elevenlabs_pauses', PAUSES)
pauses = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pauses)


def lost(*captions):
    return pauses.never_shown([(start, end, 'news', '', big) for start, end, big in captions])


class PauseTests(unittest.TestCase):
    def test_the_rest_never_comes(self):
        self.assertEqual(lost((0, 2, 'The vicar...| has left'), (3, 4, 'Is anybody still here?')), ['The vicar...| has left'])

    def test_the_rest_comes_when_it_is_said(self):
        self.assertEqual(lost((0, 1, 'It is...|\na duck'), (1, 2, 'It is...\na duck')), [])

    def test_the_rest_comes_word_by_word(self):
        self.assertEqual(lost((0, 1, 'This one...|\nwas a cake'), (1, 2, 'This one...\nwas a |cake'), (2, 3, 'This one...\nwas a cake')), [])
        self.assertEqual(lost((0, 1, 'This one...|\nwas a cake'), (1, 2, 'This one...\nwas a |cake')), ['This one...\nwas a |cake'])

    def test_too_late_is_as_bad_as_never(self):
        self.assertEqual(len(lost((0, 1, 'It is...| a duck'), (5, 6, 'It is... a duck'))), 1)

    def test_only_dots_are_missing(self):
        self.assertEqual(lost((0, 1, 'Bert|...'), (1, 2, 'Bert?')), [])


if __name__ == '__main__':
    unittest.main()
