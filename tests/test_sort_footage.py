"""Sorting raw recordings: what a pick is, what filed videos still need, and the list. No recording needed, and ffmpeg only for the last tests."""
import contextlib
import importlib.util
import io
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy  # noqa: F401  (these are loaded before the patch below, which forgets what is loaded inside it)
from PIL import Image, ImageDraw, ImageFont  # noqa: F401

SKILL = Path(__file__).resolve().parents[1] / '.claude' / 'skills' / 'sort-footage' / 'sort.py'
with mock.patch.dict(sys.modules), mock.patch.object(sys, 'path', list(sys.path)):
    for name in ('common', 'build', 'lines', 'mix', 'subs', 'censor'): sys.modules.pop(name, None)      # other skills have a common.py and a build.py too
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
        got = sorted(S.taken(self.EDIT))                                                  # its narration and words are gone: where "What" was said and how long the picture at 80 stays cannot be known
        self.assertEqual(got, [(5, 9), (30.5, 32), (35, math.inf), (70, 72), (80, math.inf)])     # nothing is left of the beat for the picture at 90
    def test_the_cover(self):
        self.assertEqual(S.taken(dict(recording='rec.mkv', beats=[], cover=dict(at=410.5, x=0, words=['HEY']))), [(410.5, 410.6)])
        self.assertEqual(S.taken(dict(recording='rec.mkv', beats=[], cover=None)), [])
    def test_a_picture_without_a_length_lasts_for_the_rest_of_the_beat(self):
        beats = [dict(before=.5, after=1, say=['me 30-32 Three of them', 'me 40-60'], cuts=[[70, 2, 100], [80, None]]), dict(play=[100, 130], cuts=[[200, 4], [300, None]])]
        self.near(S.taken(dict(recording='rec.mkv', beats=beats)), [(30, 32), (40, 60), (70, 72), (80, 101.62), (100, 130), (200, 204), (300, 326)])
        long = dict(recording='rec.mkv', beats=[dict(say=['me 30-32'], cuts=[[70, 50], [500, None]])]); self.near(S.taken(long), [(30, 32), (70, 72.06)])           # a beat is as long as what is said in it
    def test_words_are_where_the_video_found_them(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); (d / 'vo').mkdir()
            for f, x in {'mic.words.json': [dict(words=[[816, 816.3, 'four'], [828, 828.3, 'Words,'], [828.4, 829, 'here.']])], 'comms.words.json': [dict(words=[[95, 95.2, 'words'], [99, 99.5, 'What?']])],
                         'vo/voice.json': [dict(start=0, end=12, words=[[0, 12, 'Hello']])]}.items(): (d / f).write_text(json.dumps(x), encoding='utf-8')
            E = dict(recording='rec.mkv', work=str(d), voice=['vo'], beats=[dict(say=['vo 1', 'me 816 words here', 'Sam 104 what'], cuts=[[700, None]])])
            with mock.patch.object(S, 'cast', lambda: dict(me=dict(name='Me'), P1=dict(name='Sam'))):
                got = S.taken(E, d); self.near(got, [(98.92, 99.6), (700, 714.05), (827.92, 829.1)])
                B = S.build.timeline(E, [dict(l, file='') for l in S.load(d / 'vo/voice.json')], dict(mic=S.load(d / 'mic.words.json')[0]['words'], comms=S.load(d / 'comms.words.json')[0]['words'], who=[]), S.cast())[0]
                self.assertIn((B.cuts[0][1], B.cuts[0][1] + B.cuts[0][2] / 60), got)                                                             # what build.py really shows
                gone = dict(E, beats=[dict(say=['me 816 other words'], cuts=[[700, None]])]); self.assertEqual(sorted(S.taken(gone, d)), [(700, math.inf), (801, math.inf)])
                self.assertIn((700, math.inf), S.taken(dict(E, voice=['moved']), d))
    def test_what_cannot_be_known_is_never_covered(self):
        self.assertEqual(S.lost(S.picks('LONG 0-9000 all'), dict(v=[(80, math.inf)])), [('v', 9000, math.inf)])
    def near(self, got, want):
        self.assertEqual(len(got), len(want), got)
        for g, w in zip(sorted(got), want): self.assertAlmostEqual(g[0], w[0], delta=.02); self.assertAlmostEqual(g[1], w[1], delta=.02)
    def test_an_edit_reads_the_words_beside_it(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'sent' / 'a' / 'edit.json'; (f.parent / 'vo').mkdir(parents=True); (f.parent / 'vo' / 'voice.json').write_text('[{"start": 1, "end": 4, "words": []}]', encoding='utf-8')
            f.write_text(json.dumps(dict(recording='rec.mkv', voice=['vo'], beats=[dict(say=['vo 1'], cuts=[[20, None]])])), encoding='utf-8'); self.near(S.used('rec.mkv', d)['a'], [(20, 23.07)])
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

class Cut(unittest.TestCase):
    """Without ffmpeg: a "file" holds the seconds of the recording that were copied into it"""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = Path(d.name); self.rec = self.d / 'rec.mkv'; self.rec.write_text('[0, 60]'); self.folder = self.d / 'clips'; self.copied = []
        def run(*a, **k): a = [*a]; s, n = (float(a[a.index(x) + 1]) for x in ('-ss', '-t')); self.copied.append((s, s + n)); Path(a[-1]).write_text(json.dumps([s - self.lead, s + n]))
        self.lead = 4; held = lambda f: json.loads(Path(f).read_text())
        for n, f in dict(run=run, used=lambda rec: {}, voices=lambda f: 3, seconds=lambda f: held(f)[1] - held(f)[0], last=lambda f: held(f)[1] - held(f)[0], begins=lambda rec, f, near: [held(f)[0]]).items():
            p = mock.patch.object(S, n, f); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(S.subprocess, 'run', lambda *a, **k: mock.Mock(returncode=0, stderr='')); p.start(); self.addCleanup(p.stop)
    def cut(self, text): (self.d / 'picks.txt').write_text(text, encoding='utf-8'); return self.said(S.cut, self.rec, self.d / 'picks.txt', self.folder)[1]
    def check(self): return self.said(S.check, self.folder)
    def said(self, f, *a):
        with contextlib.redirect_stdout(io.StringIO()) as o: r = f(*a)
        return r, o.getvalue()
    def list(self): return json.loads((self.folder / 'clips.json').read_text(encoding='utf-8'))
    def relist(self, drop=(), **k): J = self.list(); J['clips'][0].update(k); (self.folder / 'clips.json').write_text(json.dumps({x: y for x, y in J.items() if x not in drop}), encoding='utf-8')

    def test_a_pick_that_changed_is_cut_again(self):
        self.cut('SHORT 20-30 hey'); self.assertEqual(self.check()[0], 0)
        self.cut('SHORT 20-30 hey'); self.assertEqual(self.copied, [(20, 30)])                    # nothing changed: it stays as it is
        said = self.cut('SHORT 20-33 hey'); self.assertEqual(self.copied[1:], [(20, 33)]); self.assertIn('AGAIN: SHORT 01 hey', said); self.assertEqual(self.check()[0], 0)
        self.cut('SHORT 20.6-33 hey'); self.assertEqual(self.copied[2:], [(20.6, 33)])            # the same name: it only has whole seconds
        self.cut('SHORT 20.6-31 hey'); self.assertEqual(self.copied[3:], [(20.6, 31)])
    def test_a_short_file_from_an_older_list_is_found(self):
        self.cut('SHORT 20-30 hey'); self.relist(end=33, drop=['measured'])                       # what the old version wrote after the pick had changed
        bad, said = self.check(); self.assertEqual(bad, 1); self.assertIn('ends at 30.0', said)
        self.cut('SHORT 20-33 hey'); self.assertEqual(self.copied[1:], [(20, 33)]); self.assertEqual(self.check()[0], 0)
    def test_a_file_that_begins_too_late(self):
        self.cut('SHORT 20-30 hey'); f = next(self.folder.glob('SHORT*')); f.write_text('[20.9, 30]')
        bad, said = self.check(); self.assertEqual(bad, 1); self.assertIn('begins at 20.9', said)
    def test_a_copy_that_is_not_whole_does_not_replace_a_clip(self):
        self.cut('SHORT 20-30 hey'); f = next(self.folder.glob('SHORT*')); before = f.read_text(); self.lead = -2
        with self.assertRaises(SystemExit): self.cut('SHORT 20-33 hey')
        self.assertEqual(f.read_text(), before); self.assertEqual(self.list()['clips'][0]['end'], 30)
    def test_without_the_recording(self):
        self.cut('SHORT 20-30 hey'); self.rec.unlink(); self.assertEqual(self.check()[0], 0)      # deleted since: what cut measured still counts
        f = next(self.folder.glob('SHORT*')); f.write_text('[16, 25]'); self.assertEqual(self.check()[0], 1); f.write_text('[16, 30]')
        self.relist(drop=['measured']); bad, said = self.check(); self.assertEqual(bad, 1); self.assertIn('cannot tell', said)
    def test_starts_is_where_the_file_begins(self):
        self.cut('SHORT 20-30 hey'); self.assertEqual(self.list()['clips'][0]['starts'], 16)
        self.lead = 0; self.cut('SHORT 20-31 hey'); self.assertEqual(self.list()['clips'][0]['starts'], 20)
    def test_what_cannot_be_known_is_said(self):
        with mock.patch.object(S, 'used', lambda rec: dict(v=[(25, math.inf), (22, 24)], w=[(40, 41)])): said = self.cut('SHORT 20-60 hey')
        self.assertIn('WRONG: v ', said); self.assertIn('cannot tell', said); self.assertNotIn('WRONG: w', said)

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs ffmpeg and ffprobe')
class Real(unittest.TestCase):
    """A generated recording with key frames 5 s apart, cut and checked with ffmpeg"""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.tmp.cleanup); cls.d = Path(cls.tmp.name); mkv = cls.d / 'rec.mkv'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=160x90:r=25:d=40', '-f', 'lavfi', '-i', 'anoisesrc=d=40:a=.1:seed=1', '-f', 'lavfi', '-i', 'sine=880:d=40', '-map', '0', '-map', '1', '-map', '2',
                        '-c:v', 'mpeg4', '-g', '125', '-sc_threshold', '1000000000', '-c:a', 'aac', str(mkv)], check=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(mkv), '-map', '0', '-c', 'copy', str(cls.d / 'rec.mp4')], check=True)
    def go(self, kind, text):
        (self.d / 'picks.txt').write_text(text, encoding='utf-8'); folder = self.d / kind
        with mock.patch.object(S, 'used', lambda rec: {}), contextlib.redirect_stdout(io.StringIO()) as o: S.cut(self.d / f'rec.{kind}', self.d / 'picks.txt', folder); bad = S.check(folder)
        return bad, o.getvalue(), json.loads((folder / 'clips.json').read_text(encoding='utf-8'))['clips']
    def frame(self, f, at): return numpy.frombuffer(subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', str(at), '-i', str(f), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True, check=True).stdout, numpy.uint8).astype(int)
    def test_mkv_and_mp4(self):
        for kind, first in dict(mkv=10, mp4=13).items():
            with self.subTest(kind):
                bad, said, P = self.go(kind, 'SHORT 13-20 hey\nGROUP 0-4 first\nGROUP 33-99 last'); self.assertEqual(bad, 0, said); p = P[1]
                self.assertAlmostEqual(p['starts'], first, delta=.1); self.assertAlmostEqual(P[0]['starts'], 0, delta=.1)
                f, rec = self.d / kind / p['file'], self.d / f'rec.{kind}'; here = self.frame(f, 4.02); off = {k: numpy.abs(self.frame(rec, p['starts'] + 4.02 + k) - here).mean() for k in (-1, 0, 1)}
                self.assertEqual(min(off, key=off.get), 0); self.assertLess(off[0], 3)              # the same picture, that many seconds on
                bad, said, P = self.go(kind, 'SHORT 13-23 hey\nGROUP 0-4 first\nGROUP 33-99 last'); self.assertEqual(bad, 0, said); self.assertEqual(said.count('AGAIN'), 1); self.assertEqual(P[1]['file'], p['file'])
                J = json.loads((f.parent / 'clips.json').read_text(encoding='utf-8')); J['clips'][1]['end'] = 26; J.pop('measured'); (f.parent / 'clips.json').write_text(json.dumps(J), encoding='utf-8')      # as the old version left it
                with contextlib.redirect_stdout(io.StringIO()) as o: self.assertEqual(S.check(f.parent), 1)
                self.assertIn('WRONG SHORT', o.getvalue())
    def test_every_read_has_an_end(self):
        """Without one, ffprobe 9.1 gives no packets about once in twelve times, and no error"""
        real, asked = S.probe, []
        def probe(f, *what): asked.extend(b for a, b in zip(what, what[1:]) if a == '-read_intervals'); return real(f, *what)
        with mock.patch.object(S, 'probe', probe): self.go('mkv', 'SHORT 13-20 hey\nGROUP 0-4 first')
        self.assertTrue(asked); self.assertEqual([a for a in asked if a.endswith('%')], [])
    def test_a_pick_just_after_a_key_frame(self):
        bad, said, P = self.go('mkv', 'SHORT 15.05-20 hey'); self.assertEqual(bad, 0, said); f = self.d / 'mkv' / P[0]['file']
        off = {k: numpy.abs(self.frame(self.d / 'rec.mkv', k + 1.02) - self.frame(f, 1.02)).mean() for k in (10, 15)}; self.assertAlmostEqual(P[0]['starts'], min(off, key=off.get), delta=.1)
    def test_the_same_picture_twice(self):
        """A black screen: every key frame is the same, so the sound has to say where the file is from"""
        rec = self.d / 'black.mkv'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=black:s=160x90:r=25:d=30', '-f', 'lavfi', '-i', 'anoisesrc=d=30:a=.1:seed=1', '-c:v', 'mpeg4', '-g', '50', '-c:a', 'aac', str(rec)], check=True)
        f = self.d / 'cut.mkv'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '13', '-i', str(rec), '-t', '7', '-map', '0', '-c', 'copy', str(f)], check=True)
        B = S.begins(rec, f, 13); self.assertEqual(len(B), 1); self.assertAlmostEqual(B[0], 12, delta=.1)

if __name__ == '__main__': unittest.main()
