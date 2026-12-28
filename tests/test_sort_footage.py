"""Sorting raw recordings: what a pick is, what filed videos still need, and the list. No recording or ffmpeg needed."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy  # noqa: F401  (loaded before the patch below, which forgets what is loaded inside it)

SKILL = Path(__file__).resolve().parents[1] / '.claude' / 'skills' / 'sort-footage' / 'sort.py'
with mock.patch.dict(sys.modules), mock.patch.object(sys, 'path', list(sys.path)):
    sys.modules.pop('common', None)      # other skills have a common.py too
    s = importlib.util.spec_from_file_location('sort_footage', SKILL); S = importlib.util.module_from_spec(s); s.loader.exec_module(S)

class Picks(unittest.TestCase):
    def test_a_pick(self):
        P = S.picks('# a note\nGROUP 90-95.5 what: a "day"?\n\nSHORT 10-40 hey boys | he is shot | cut 20-25\n')
        self.assertEqual([p['title'] for p in P], ['hey boys', 'what a day']); self.assertEqual(P[0]['why'], 'he is shot / cut 20-25'); self.assertEqual(P[1]['end'], 95.5)
    def test_a_line_that_is_not_a_pick_is_not_skipped(self):
        for l in ('SHRT 10-40 hey', 'SHORT 40-10 hey', 'SHORT 10-40', 'hey boys 10-40'):
            with self.assertRaises(SystemExit, msg=l): S.picks(l)

class Used(unittest.TestCase):
    EDIT = dict(recording='B:/old/place/rec.mkv', beats=[dict(play=[5, 9, 850]), dict(say=['vo 2 Hello', 'me 30.5-32 Three of them', 'Sam 50 What'], cuts=[[70, 2, 100], [80, None], [90], ['end']])])
    def test_every_second_an_edit_takes(self):
        self.assertEqual(sorted(S.taken(self.EDIT)), [(5, 9), (30.5, 32), (50, 55), (70, 72), (80, 89), (90, 99)])
    def test_the_recording_may_have_moved(self):
        with tempfile.TemporaryDirectory() as d:
            for n, e in dict(a=self.EDIT, b={**self.EDIT, 'recording': 'B:/other.mkv'}).items(): f = Path(d) / 'sent' / n / 'edit.json'; f.parent.mkdir(parents=True); f.write_text(json.dumps(e), encoding='utf-8')
            self.assertEqual(list(S.used('B:/new/rec.mkv', d)), ['a'])
    def test_what_no_clip_has(self):
        P = S.picks('GROUP 0-10 a\nGROUP 9-20 b\nGROUP 30-40 c')
        self.assertEqual(S.lost(P, dict(v=[(5, 18), (31, 40)])), []); self.assertEqual(S.lost(P, dict(v=[(15, 25), (50, 51)])), [('v', 20, 25), ('v', 50, 51)])

class List(unittest.TestCase):
    def test_shorts_come_first(self):
        P = [dict(p, file=p['title'] + '.mkv', length=9, starts=1.5, **{'in': ['v']}) for p in S.picks('GROUP 1-10 one\nSHORT 20-30 two | good')]; t = S.table('B:/x/rec.mkv', P)
        self.assertLess(t.index('two.mkv'), t.index('one.mkv')); self.assertIn('| two.mkv | 9 s | 1.5 | good | v |', t); self.assertNotIn('MAYBE', t)

if __name__ == '__main__': unittest.main()
