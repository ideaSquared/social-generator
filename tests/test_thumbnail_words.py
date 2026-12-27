"""The lettering of gaming thumbnails"""
import importlib.util
import tempfile
import unittest
from pathlib import Path

from PIL import Image

SKILLS = Path(__file__).resolve().parents[1] / '.claude' / 'skills'
def load(path):
    s = importlib.util.spec_from_file_location('x_' + Path(path).stem, SKILLS / path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
W = load('thumbnails/words.py')

class Words(unittest.TestCase):
    def wrong(self, *word): return W.word(Image.new('RGBA', (1920, 1080)), *word)
    def test_says_what_is_wrong_with_the_place(self):
        self.assertEqual(self.wrong('FINE', 200, (255, 200, 60), 70, 940, 2), []); self.assertEqual(self.wrong('FINE', 200, (255, 200, 60), 1700, 500, 0), ['CUT OFF: FINE'])
        self.assertEqual(self.wrong('OK', 200, (255, 200, 60), 1500, 900, 0), ['UNDER THE LENGTH: OK'])
    def test_a_picture_is_cropped_and_gets_its_words(self):
        with tempfile.TemporaryDirectory() as d:
            Image.new('RGB', (2560, 1440), (0, 0, 200)).save(Path(d) / 'a.png'); im, wrong = W.make(dict(picture='a.png', crop=[100, 100, 1280], words=[['HI', 200, 'yellow', 100, 300, 0]]), Path(d))
            self.assertEqual((im.size, wrong), ((1920, 1080), [])); self.assertIn(W.colour('yellow'), {c[:3] for _, c in im.getcolors(1 << 21)})
            with self.assertRaises(SystemExit): W.make(dict(picture='a.png', crop=[2000, 0, 1280], words=[]), Path(d))

if __name__ == '__main__': unittest.main()
