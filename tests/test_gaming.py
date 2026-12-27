"""The gaming tools: what a subtitle says, who says it, when, and what is bleeped. No recording, Chrome or ffmpeg needed."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw, ImageFont  # noqa: F401  (loaded before the patch below, which forgets what is loaded inside it)

SKILL = Path(__file__).resolve().parents[1] / '.claude' / 'skills' / 'gaming-short'
sys.path.insert(0, str(SKILL))
with mock.patch.dict(sys.modules):
    for name in ('common', 'build', 'people', 'prepare'): sys.modules.pop(name, None)      # other skills have a common.py and a build.py too
    import build, censor, common, people, prepare, subs
sys.path.remove(str(SKILL))

PEOPLE = {'me': dict(name='Me', also=None, colour='yellow', prints=[]), 'P1': dict(name='Sam', also='Sammy', colour='red', prints=[[1, 0]]),
          'P2': dict(name=None, also=None, colour='blue', prints=[[0, 1]], mixed=True)}
def words(text, start=10, each=.3): return [[start + i * each, start + i * each + .25, w] for i, w in enumerate(text.split())]
def said(cards): return [' '.join(w for _, w in c[2]) for c in cards]

class Swearing(unittest.TestCase):
    def test_only_swears(self):
        for w in 'fucking Shit, bullshit motherfuckers arsehole'.split(): self.assertTrue(censor.swears(w), w)
        for w in 'sucks class assets shot pass bridge scunthorpe cocktail Dickens'.split(): self.assertFalse(censor.swears(w), w)
        self.assertEqual(censor.mask('FUCKING'), 'F***ING')
        self.assertEqual(censor.mask('shit,'), 's**t,')

    def test_the_word_is_gone_and_the_rest_is_untouched(self):
        a = np.random.default_rng(1).normal(0, .1, (48000, 2)).astype(np.float32); b = censor.bleep(a, 48000, [(.4, .6)])
        self.assertTrue(np.array_equal(a[:16000], b[:16000]) and np.array_equal(a[31000:], b[31000:]))
        f = np.abs(np.fft.rfft(b[20400:28400, 0] * np.hanning(8000))); self.assertAlmostEqual(np.argmax(f) * 6, 1000, delta=6)
        self.assertLess(np.delete(f, slice(160, 174)).max(), f.max() / 100)

class Cards(unittest.TestCase):
    def test_split_where_told(self):
        self.assertEqual(said(build.cards(words('Every raids the same.'), 'Every raids|the same')), ['Every raids', 'the same'])

    def test_split_at_punctuation_and_length_without_full_stops(self):
        got = said(build.cards(words('I was bored. Then you do it again and again and again.')))
        self.assertEqual(got[0], 'I was bored'); self.assertTrue(all(len(t) <= 22 and not t.endswith('.') for t in got), got)

    def test_dots_may_stay(self): self.assertEqual(said(build.cards(words('Well...'))), ['Well...'])

    def test_wrong_words_stop_the_build(self):
        W = words('one two three'); self.assertEqual(build.find(W, 10, 11, 'two three'), W[1:])
        with self.assertRaises(SystemExit): build.find(W, 10, 11, 'something else entirely now')

class Timeline(unittest.TestCase):
    def setUp(self):
        self.heard = dict(mic=words('no way that is shit', 100), comms=words('hello there mate', 101.8), who=[[101.8, 102.65, 'P1', .8, .4, 'hello there mate']])

    def test_quote_and_pictures(self):
        E = dict(recording='r.mkv', beats=[dict(say=['me 100-100.6 no way', 'sammy 101.8-102.7'], cuts=[[5, .5, 10], [50]], before=.5, after=.2)])
        b = build.timeline(E, [], self.heard, PEOPLE)[0]
        self.assertEqual([c[2] for c in b.cuts], [30, b.frames - 30]); self.assertEqual([c.who for c in b.cards], ['me', 'P1'])
        self.assertAlmostEqual(b.cards[0].start, .5); self.assertAlmostEqual(b.cards[1].start, .5 + .6 + .06, places=2)

    def test_live_stretch_has_everybody(self):
        E = dict(recording='r.mkv', fix={'mate': 'mates'}, beats=[dict(play=[99, 104])]); b = build.timeline(E, [], self.heard, PEOPLE)[0]
        self.assertEqual({c.who for c in b.cards}, {'me', 'P1'}); self.assertEqual(b.cards[-1].words[-1][1], 'mates'); self.assertEqual(b.frames, 300)
        with self.assertRaises(SystemExit): build.timeline(dict(recording='r', beats=[dict(play=[0, 200])]), [], self.heard, PEOPLE)

    def test_chapters(self):
        T = [NS(at=0, frames=1200, chapter='Start'), NS(at=20, frames=1200, chapter='Middle'), NS(at=40, frames=1800, chapter='End')]
        self.assertEqual(build.chapters(T), '0:00 Start\n0:20 Middle\n0:40 End')
        T[1].chapter = None
        with self.assertRaises(SystemExit): build.chapters(T)

class Pictures(unittest.TestCase):
    def test_colour_place_and_stillness(self):
        for name, shape in subs.SHAPES.items():
            at = {}
            for who in ('me', 'P1', '?'):
                c = NS(who=who, words=[(0, 'Hello'), (.2, 'there')]); im = Image.new('RGBA', (shape.w, shape.bottom - shape.top)); subs.draw(im, c, 99, shape, PEOPLE)
                p = np.array(im); fill = common.COLOURS[PEOPLE[who]['colour']] if who in PEOPLE else common.WHITE; at[who] = np.argwhere((p[..., :3] == fill).all(-1) & (p[..., 3] == 255)); self.assertGreater(len(at[who]), 2000, (name, who))
            self.assertGreater(at['me'][:, 0].min(), at['P1'][:, 0].max(), name)
        self.assertNotEqual(subs.state(c, .05, ()), -1); self.assertEqual(subs.state(c, 1, ()), -1)

    def test_a_long_word_stays_in_the_picture(self):
        shape = subs.SHAPES['tall']; c = NS(who='P1', words=[(0, 'fucking'), (.1, 'everywhere')])
        for t in [i / 60 for i in range(40)]:
            im = Image.new('RGBA', (shape.w, shape.bottom - shape.top)); subs.draw(im, c, t, shape, PEOPLE, frozenset({'EVERYWHERE'})); a = np.array(im)[..., 3]; self.assertFalse(a[:, 0].any() or a[:, -1].any(), t)

class People(unittest.TestCase):
    def test_who(self):
        self.assertEqual(people.closest(np.array([.9, .1]), PEOPLE)[0], 'P1'); self.assertIsNone(people.closest(np.array([.1, .9]), PEOPLE)[0]); self.assertIsNone(people.closest(np.array([.2, .1]), PEOPLE)[0])
        self.assertEqual([common.person(x, PEOPLE) for x in ('me', 'Sam', 'P1')], ['me', 'P1', 'P1'])
        with self.assertRaises(SystemExit): common.person('nobody', PEOPLE)

    def test_moments(self):
        L = [[t, t + 1, 'Sam', 'okay'] for t in range(0, 1000, 10)]; L[50][3] = 'holy shit!'
        got = prepare.best(L, [300], lambda a, b: 0, 5); self.assertIn((300, 'CLIP THAT'), got); self.assertIn((500, 'lively'), got); self.assertEqual(prepare.said(words('please Clip that. now'), 'clip that'), [10.3])

class Example(unittest.TestCase):
    def test_example_is_an_edit(self):
        E = json.loads((SKILL / 'example.json').read_text(encoding='utf-8')); heard = dict(mic=words('Just three of them camping a bridge', 100.5, .2), comms=words("Every raid's the same", 475.1, .4), who=[])
        V = [dict(start=0, end=2, file='voice.wav', words=words('This is it', 0))]; self.assertEqual(len(build.timeline(E, V, heard, PEOPLE)), 5)

if __name__ == '__main__': unittest.main()
