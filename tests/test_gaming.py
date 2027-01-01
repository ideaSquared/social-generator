"""The gaming tools: what a subtitle says, who says it, when, and what is bleeped. No recording, Chrome or ffmpeg needed."""
import json
import sys
import tempfile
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
    import build, censor, check, common, follow, footage, lines, mix, people, prepare, subs, tighten
sys.path.remove(str(SKILL))

PEOPLE = {'me': dict(name='Me', also=None, colour='yellow', prints=[]), 'P1': dict(name='Sam', also='Sammy', colour='red', prints=[[1, 0]]),
          'P2': dict(name=None, also=None, colour='blue', prints=[[0, 1]], mixed=True)}
def words(text, start=10, each=.3): return [[start + i * each, start + i * each + .25, w] for i, w in enumerate(text.split())]
def said(cards): return [' '.join(w for _, w in c[2]) for c in cards]
def said_by(b): return [(c.who, c.start, c.until, c.words) for c in b.cards]

class Tighten(unittest.TestCase):
    def test_long_pauses_go_and_every_word_stays(self):
        sr = tighten.SR; tone = lambda s: (.3 * np.sin(np.arange(int(s * sr)) * .05) * np.clip(np.minimum(np.arange(int(s * sr)), np.arange(int(s * sr))[::-1]) / 200, 0, 1)).astype(np.float32); hush = lambda s: np.random.default_rng(1).normal(0, .001, int(s * sr)).astype(np.float32)
        a = np.concatenate([hush(.5), tone(.4), hush(1.2), tone(.3), hush(.05), tone(.2), hush(.8)]); found = tighten.speech(a)
        self.assertEqual(len(found), 2)                                                                                             # .05 s is not a pause
        self.assertTrue(found[0][0] <= .5 * sr and found[0][1] >= .9 * sr and found[1][0] <= 2.1 * sr and found[1][1] >= 2.65 * sr)    # no word loses its ends
        b = tighten.join([a]); self.assertLess(len(b) / sr, 1.5); self.assertAlmostEqual(float((b ** 2).sum() / (a ** 2).sum()), 1, delta=.02)
        self.assertLess(np.abs(np.diff(b)).max(), .02)                                                                              # no click at a join

class Sound(unittest.TestCase):
    def setUp(self):
        self.tone = lambda s, db, hz=300: np.repeat((10 ** (db / 20) * 2 ** .5 * np.sin(np.arange(int(s * mix.SR)) * 2 * np.pi * hz / mix.SR))[:, None], 2, 1).astype(np.float32)

    def test_the_rest_is_under_the_voice_and_never_turned_up(self):
        a = mix.duck(self.tone(12, -10), [(4, 8)], 20); e = mix.loud(a, .1)
        self.assertLess(e[406:794].max(), mix.VOICE - 19.5); self.assertAlmostEqual(e[200], mix.VOICE - mix.ALONE, delta=.5); self.assertAlmostEqual(e[1000], mix.VOICE - mix.ALONE, delta=.5)
        self.assertLess(np.abs(np.diff(e[50:-50])).max(), 2)                                                                        # it glides, it does not jump
        q = self.tone(3, -50); self.assertTrue(np.allclose(mix.duck(q.copy(), [(1, 2)], 20), q, atol=1e-5))

    def test_a_voice_loses_its_rumble_and_soft_words_come_up(self):
        a = mix.clear(np.concatenate([self.tone(1, -15), self.tone(1, -27)])); e = mix.loud(a, .1); self.assertTrue(5 < e[50] - e[150] < 8, e[50] - e[150])
        self.assertLess(mix.loud(mix.clear(self.tone(1, -20, 40) + self.tone(1, -20)))[50], -19); self.assertEqual(len(mix.clear(np.zeros((0, 2), np.float32))), 0)

    def test_a_shout_stays_a_little_louder_than_a_mumble(self):
        q = np.zeros((mix.SR // 2, 2), np.float32); a = np.concatenate([self.tone(1, -12), q, self.tone(1, -25), self.tone(1, -20)])
        e = mix.loud(mix.even(a, [(0, 1, 'Titans!'), (1.5, 2.5, 'dead.'), (2.5, 3.5, 'again')]), .1)
        for i, over in ((50, 2), (200, -3), (300, -1)): self.assertAlmostEqual(e[i], mix.VOICE + over, delta=.7)
        far = mix.loud(mix.even(self.tone(2, -45), [(0, 2, 'far')]), .1); self.assertAlmostEqual(far[100], -36, delta=.5)               # not without end: it would only bring up the noise
        b = mix.even(np.concatenate([self.tone(1, -20), q, self.tone(1, -20, 4000)]), [(0, 1, 'low.'), (1.5, 2.5, 'shrill')]); e = mix.loud(b, .1); self.assertAlmostEqual(e[50] - e[200], 2, delta=.7)
        n = self.tone(1, -45); self.assertIs(mix.even(n, []), n)

    def test_a_sound_is_cut_where_it_is_quiet(self):
        a = np.concatenate([self.tone(1, -20), self.tone(.1, -60), self.tone(1, -20)]); self.assertAlmostEqual(mix.gap(a, .8, 1.3), 1.05, delta=.03)

    def voices(self, said, only=None, real=None, mic=(), **beat):
        """The voices of a beat of 4.5 seconds, dB every 10 ms. said: [(start, end, person)] on Discord; real: where the sound is, if the transcript is a little out"""
        a = {}
        for t, S in (('mic', mic), ('comms', real or said)):
            a[t] = np.full((5 * mix.SR, 2), 1e-5, np.float32)
            for x, z, *_ in S: a[t][int(x * mix.SR):int(z * mix.SR)] = self.tone(5, -20)[int(x * mix.SR):int(z * mix.SR)]
        heard = dict(mic=[list(w) for w in mic], comms=[[x, z, 'word'] for x, z, _ in said], who=[[x, z, who] for x, z, who in said])
        b = dict(dict(play=[0, 4.5], game=0), **beat, **({'only': only} if only else {})); T = build.timeline(dict(recording='r', beats=[b], _lines={'0': dict(lines=beat.get('lines'), words=[[[1, 3, 'word']]])}), [], heard, PEOPLE)
        with mock.patch.object(mix, 'sound', lambda f, start=0, length=None: a[Path(f).stem][int(start * mix.SR):int((start + length) * mix.SR)].copy()): return mix.loud(mix.mix(T, dict(recording='r'), Path('.'))[0], .02)

    def test_a_short_word_of_somebody_else_is_not_heard_at_either_end(self):
        for x, z in ((3.05, 3.25), (3.3, 3.45), (.75, .95), (.6, .75)):
            e = self.voices([(1, 3, 'P1'), (x, z, 'P2')], ['Sam']); self.assertLess(e[int(x * 100) + 2:int(z * 100) - 2].max(), -60, (x, z)); self.assertGreater(e[105:295].min(), -25, (x, z))
        for x, z in ((3.4, 3.55), (.65, .8)):                            # a beat with its lines written out
            e = self.voices([(1, 3, 'P1'), (x, z, 'P2')], lines=['Sam: word']); self.assertLess(e[int(x * 100) + 2:int(z * 100) - 2].max(), -60, (x, z)); self.assertGreater(e[105:295].min(), -25, (x, z))
        for x in (3.1, .5):                                              # "clip that", to the end or from the start
            ends = x > 1; e = self.voices([], mic=[(1, 3, 'word'), (x, x + .2, 'clip'), (x + .2, x + .4, 'that')], play=[0, x + .45] if ends else [x - .05, 4.5]); at = 0 if ends else int(x * 100) - 5
            self.assertLess(e[int(x * 100) + 2 - at:int(x * 100) + 38 - at].max(), -60, x)

    def test_a_wanted_word_that_runs_past_its_time_is_whole(self):
        e = self.voices([(1, 3, 'P1')], ['Sam'], real=[(.75, 3.4)]); self.assertGreater(e[80:335].min(), -25)
        e = self.voices([(1, 3, 'P1'), (3.6, 3.8, 'P2')], ['Sam'], real=[(1, 3.4), (3.6, 3.8)]); self.assertGreater(e[105:335].min(), -25); self.assertLess(e[362:378].max(), -60)

    def test_when_somebody_talks(self):
        E = dict(recording='r', beats=[dict(say=['me 10 one two'], cuts=[[1]], after=3), dict(say=['Sam 20 hello mate'], cuts=[[1]])]); T = build.timeline(E, [], dict(mic=words('one two'), comms=words('hello mate', 20), who=[]), PEOPLE)
        self.assertEqual(len(mix.talking(T)), 2); self.assertEqual(len(mix.talking(T, 5)), 1); self.assertEqual(len(mix.talking(T, only='me')), 1); self.assertGreater(mix.talking(T, only='friends')[0][0], mix.talking(T, only='me')[0][1])
        def report(talk, rest): return '\n'.join(f't: {i / 10:.1f}  TARGET:-23 LUFS  M: {talk if i < 9 or i > 36 else rest}  S:-20' for i in range(1, 44))
        self.assertEqual(mix.judge(T, report(-14, -20), -15.5, -2), ([], [])); self.assertIn('talking is at', mix.judge(T, report(-9, -20), -14, -2)[0][0])
        self.assertEqual(mix.judge(T, report(-18, -24), -18.2, -6, -18), ([], [])); self.assertTrue(mix.judge(T, report(-14, -20), -14, -2, -18)[0])                  # an edit with its own `lufs`
        self.assertIn('louder than the talking', mix.judge(T, report(-14, -9), -14, -2)[1][0]); self.assertIn('peak', mix.judge(T, report(-14, -20), -14, 0)[0][0])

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

    def test_a_swear_is_covered_until_it_is_over(self):
        self.assertEqual(censor.spans([[1, 1.1, 'holy'], [1.2, 1.3, 'shit']]), [(1.2, 1.7)])                                   # its time stops too early
        self.assertEqual(censor.spans([[1.3, 1.5, 'off'], [1, 1.1, 'fuck']]), [(1, 1.25)]); self.assertEqual(censor.spans([[1, 1.8, 'shit'], [1.7, 2, 'mate']]), [(1, 1.8)])

class Check(unittest.TestCase):
    """The second listen, without the speech model"""
    def wrong(self, whole, again, live=False, said='on the roof'): return check.judge([NS(at=10, live=live, talk=[(0, 'mic', 100, 103, words(said, 100))])], whole, again)
    def test_a_missed_line_gets_a_second_chance(self):
        self.assertEqual(self.wrong([], lambda a, z: ['On', 'the', 'roof.']), []); self.assertIn('heard 0%', self.wrong([], lambda a, z: [])[0])
        self.assertEqual(self.wrong(words('on the roof', 10), lambda a, z: self.fail('it was heard the first time')), [])
    def test_a_cut_line_is_heard_where_it_was_cut(self):
        asked = []; check.judge([NS(at=10, live=False, talk=[(0, 'mic', 100, 103, words('on the roof', 97))])], [], lambda a, z: asked.append((round(a, 1), round(z, 1))) or []); self.assertEqual(asked, [(9.7, 13.3), (9, 14)])
    def test_every_bleep_is_heard_on_its_own(self):
        self.assertIn('does not cover', self.wrong(words('holy', 10), lambda a, z: ['Shit.'], said='holy shit')[0]); self.assertEqual(self.wrong(words('holy', 10), lambda a, z: ['holy', 's**t'], said='holy shit'), [])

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

    def test_a_dark_beat_can_be_brighter_than_the_rest(self):
        heard = dict(mic=[], comms=[], who=[]); E = dict(recording='r', bright=1.4, beats=[{'play': [1, 2]}, {'play': [3, 4], 'bright': 2}])
        self.assertEqual([b.bright for b in build.timeline(E, [], heard, PEOPLE)], [1.4, 2]); self.assertIn('gamma=2:', build.light(2)); self.assertEqual(build.light(None), 'eq=gamma=1.06')

    def test_live_stretch_has_everybody(self):
        E = dict(recording='r.mkv', fix={'mate': 'mates'}, beats=[dict(play=[99, 104])]); b = build.timeline(E, [], self.heard, PEOPLE)[0]
        self.assertEqual({c.who for c in b.cards}, {'me', 'P1'}); self.assertEqual(b.cards[-1].words[-1][1], 'mates'); self.assertEqual(b.frames, 300)
        E['beats'][0]['fix'] = {'mate': ''}; b = build.timeline(E, [], self.heard, PEOPLE)[0]; self.assertFalse({'mate', 'mates', ''} & {w for c in b.cards for _, w in c.words})       # a beat's own fix wins, "" leaves the word out
        with self.assertRaises(SystemExit): build.timeline(dict(recording='r', beats=[dict(play=[0, 200])]), [], self.heard, PEOPLE)

    def test_a_live_stretch_can_show_something_else(self):
        E = dict(recording='r.mkv', beats=[dict(play=[99, 104, 50], cuts=[[99, 2, 50], ['scene']])]); b = build.timeline(E, [], self.heard, PEOPLE)[0]; plain = build.timeline(dict(recording='r.mkv', beats=[dict(play=[99, 104, 50])]), [], self.heard, PEOPLE)[0]
        self.assertEqual(b.cuts, [('r.mkv', 99, 120, 50), ('scene', 0, 180, None)]); self.assertEqual(plain.cuts, [('r.mkv', 99, 300, 50)]); self.assertEqual((said_by(b), b.talk), (said_by(plain), plain.talk))

    def test_only_the_people_in_the_conversation(self):
        L = [(1, 2, 'A'), (2.1, 3, 'B'), (5, 6, 'A')]; self.assertEqual([(round(a, 2), round(z, 2)) for a, z in build.others(L, {'A'}, 0, 8)], [(0, .88), (2.1, 4.88), (6.2, 8)])
        E = dict(recording='r.mkv', beats=[dict(play=[99, 104], only=['me'])]); b = build.timeline(E, [], self.heard, PEOPLE)[0]
        self.assertEqual({c.who for c in b.cards}, {'me'}); self.assertEqual([w for _, track, _, _, W in b.talk if track == 'comms' for w in W], []); self.assertIn(('comms', 0, 5), b.hush)
        E['beats'][0]['only'] = ['Sam']; self.assertEqual({c.who for c in build.timeline(E, [], self.heard, PEOPLE)[0].cards}, {'P1'})
    def test_a_friends_voice_message_is_theirs(self):
        V = [dict(start=0, end=2, words=words('Hello there', 0), file='v.wav', who='P1')]; b = build.timeline(dict(recording='r', beats=[dict(say=['vo 1'], cuts=[[5]])]), V, self.heard, PEOPLE)[0]
        self.assertEqual({c.who for c in b.cards}, {'P1'})
    def test_a_phrase_is_corrected_in_its_own_time(self):
        L = build.correct([[1, 2, 'so'], [2, 3, 'look'], [3, 4, 'at'], [4, 6, 'DK,']], {'look at DK': 'have 250k', 'so': ''})
        self.assertEqual(L, [[2, 4, 'have'], [4, 6, '250k']])
    def test_chapters(self):
        T = [NS(at=0, frames=1200, chapter='Start'), NS(at=20, frames=1200, chapter='Middle'), NS(at=40, frames=1800, chapter='End')]
        self.assertEqual(build.chapters(T), '0:00 Start\n0:20 Middle\n0:40 End')
        T[1].chapter = None
        with self.assertRaises(SystemExit): build.chapters(T)

class Lines(unittest.TestCase):
    """Beats whose words are written out"""
    def beat(self, **more):
        b = dict(play=[100, 110], lines=['me: Where are you?', 'Sam @104-106: On the roof'], **more)
        E = dict(recording='r', beats=[b], _lines={'0': dict(lines=b['lines'], words=[words('Where are you?', 102), words('On the roof', 104)])})
        return build.timeline(E, [], dict(mic=[], comms=words('like this', 109), who=[[109, 109.5, 'P2']]), PEOPLE)
    def test_a_line_can_say_when(self):
        self.assertEqual(lines.line('Sam @104-106.5: On: the roof'), ('Sam', 'On: the roof', (104, 106.5))); self.assertEqual(lines.line('me: Hi'), ('me', 'Hi', None))
    def test_only_the_lines_are_shown_and_talk_after_them_is_silent(self):
        b = self.beat()[0]; self.assertEqual([(c.who, ' '.join(w for _, w in c.words)) for c in b.cards], [('me', 'Where are you?'), ('P1', 'On the roof')])
        h = [(a, z) for t, a, z in b.hush if t == 'comms']; self.assertTrue(any(a < 9 and z == 10 for a, z in h)); self.assertFalse(any(a < 4.5 < z for a, z in h))
    def test_a_long_sentence_is_cut_evenly(self):
        W = words("The start's a bit long-winded and boring. Yeah, mate."); self.assertEqual(said(build.cards(W, longest=34, whole=True)), ["The start's a bit", 'long-winded and boring', 'Yeah, mate'])
    def test_changed_lines_must_be_timed_again(self):
        with self.assertRaises(SystemExit): build.timeline(dict(recording='r', beats=[dict(play=[1, 2], lines=['me: Hi'])]), [], dict(mic=[], comms=[], who=[]), PEOPLE)
    def test_two_at_once_are_in_two_rows_and_a_visible_friend_is_followed(self):
        T = [NS(n=0, cards=[NS(who='me', start=0, until=2), NS(who='P1', start=1, until=3), NS(who='me', start=3, until=4)])]
        build.rows(T, {}); self.assertEqual([c.row for c in T[0].cards], [0, 1, 0])
        build.rows(T, {'0': {'P1': [[5, 5]]}}); self.assertEqual(list(T[0].follow), ['P1'])
    def test_a_name_tag_is_followed_smoothly_or_not_at_all(self):
        seen = [[(500 + i + (i % 2) * 4, 300, 20)] for i in range(60)]; seen[20] = []; P = follow.path(seen, (127, 2212))
        self.assertEqual(len(P), 60); self.assertLess(np.abs(np.diff(P[:, 0], 2)).max(), 1)
        self.assertIsNone(follow.path(seen[:30] + [[]] * 20 + seen[50:], (127, 2212))); self.assertIsNone(follow.path([[(127, 300, 20)]] * 60, (127, 2212)))

class Games(unittest.TestCase):
    """What is the same in every recording of a game"""
    def test_every_game_file_is_complete_and_inside_the_picture(self):
        for f in (SKILL / 'games').glob('*.json'):
            G = common.game(f.stem, 1280); W, H = 1280, 720
            for x, y, w, h in [*G['always blur'].values(), *G['blur'].values(), *G['ui'].values(), *G['tag']['not in']]: self.assertTrue(0 <= x < x + w <= W and 0 <= y < y + h <= H, (f.name, x, y, w, h))
        self.assertEqual(common.game(None, 1280), {})
    def test_only_the_blur_in_a_stretch_counts(self):
        b = [{'from': 5, 'until': 8}, {'from': 20, 'until': 30}]; self.assertEqual(build.hidden(b, 7, 12), b[:1]); self.assertEqual(build.hidden(None, 7, 12), [])
    def test_pieces_of_the_screen_fit_above_the_subtitles(self):
        self.assertEqual(build.pieces([], subs.SHAPES['tall'], 0, 'null'), 'null'); G = common.game('rob-run', 2560)['ui']
        for names in (['map'], ['health', 'map'], list(G)):
            g = build.pieces([G[n] for n in names], subs.SHAPES['tall'], 0, 'null')
            sizes = [tuple(map(int, s.split(':')[:2])) for s in g.split('scale=')[1:]]; xs = [int(s.split(':')[0]) for s in g.split('overlay=')[1:]]
            self.assertEqual(len(xs), len(names)); self.assertLessEqual(xs[-1] + sizes[-1][0], 1080 - 40); self.assertLess(380 + max(h for _, h in sizes), subs.SHAPES['tall'].top)

class Pictures(unittest.TestCase):
    def test_colour_place_and_stillness(self):
        for name, shape in subs.SHAPES.items():
            at = {}
            for who in ('me', 'P1', '?'):
                c = NS(who=who, words=[(0, 'Hello'), (.2, 'there')]); im = Image.new('RGBA', (shape.w, shape.bottom - shape.top)); subs.draw(im, c, 99, shape, PEOPLE)
                p = np.array(im); fill = common.COLOURS[PEOPLE[who]['colour']] if who in PEOPLE else common.WHITE; at[who] = np.argwhere((p[..., :3] == fill).all(-1) & (p[..., 3] == 255)); self.assertGreater(len(at[who]), 2000, (name, who))
            if name == 'tall': self.assertGreater(at['me'][:, 0].min(), at['P1'][:, 0].max())
            else: self.assertLess(abs(at['me'][:, 0].mean() - at['P1'][:, 0].mean()), 12)
        self.assertNotEqual(subs.state(c, .05, ()), -1); self.assertEqual(subs.state(c, 1, ()), -1)

    def test_files_are_within_what_the_platforms_take(self):
        t, w = subs.SHAPES['tall'], subs.SHAPES['wide']; self.assertLess(t.rate, 25); self.assertTrue(2 <= t.gop / build.FPS <= 5); self.assertEqual((w.h, w.gop / build.FPS), (1440, .5))
        for s in (t, w): self.assertEqual(subs.end(['Boring?'], s).size, (s.w, s.h))
    def test_a_long_word_stays_in_the_picture(self):
        shape = subs.SHAPES['tall']; c = NS(who='P1', words=[(0, 'fucking'), (.1, 'everywhere')])
        for t in [i / 60 for i in range(40)]:
            im = Image.new('RGBA', (shape.w, shape.bottom - shape.top)); subs.draw(im, c, t, shape, PEOPLE, frozenset({'EVERYWHERE'})); a = np.array(im)[..., 3]; self.assertFalse(a[:, 0].any() or a[:, -1].any(), t)

class People(unittest.TestCase):
    def test_who(self):
        self.assertEqual(people.closest(np.array([.9, .1]), PEOPLE)[0], 'P1'); self.assertIsNone(people.closest(np.array([.1, .9]), PEOPLE)[0]); self.assertIsNone(people.closest(np.array([.2, .1]), PEOPLE)[0])
        self.assertEqual([common.person(x, PEOPLE) for x in ('me', 'Sam', 'P1')], ['me', 'P1', 'P1'])
        with self.assertRaises(SystemExit): common.person('nobody', PEOPLE)

    def test_marks_are_found_and_kept_out(self):
        self.assertEqual(common.asides(words('please Clip that. now')), [(10.3, 10.85)]); self.assertEqual(common.asides(words('you click that button')), [])
        alone = words('oh no', 5) + words('Click that.', 10) + words('anyway', 14); self.assertEqual(len(common.asides(alone)), 1)
        heard = dict(mic=words('no way', 100) + words('clip that', 101.5), comms=[], who=[]); b = build.timeline(dict(recording='r', beats=[dict(play=[99, 104])]), [], heard, PEOPLE)[0]
        self.assertEqual(said([(0, 0, c.words) for c in b.cards]), ['no way']); self.assertEqual(b.hush[0][0], 'mic'); self.assertAlmostEqual(b.hush[0][1], 2.42)

    def test_rant(self):
        W = words('okay start rant. This game is dull end rant bye'); a, b = common.rant(W); self.assertAlmostEqual(a, W[3][0] - .2); self.assertAlmostEqual(b, W[6][1] + .3)
        self.assertEqual(common.rant(words('we start again')), (None, None)); self.assertEqual(common.rant(words('start the rant')), (None, None)); self.assertIsNotNone(common.rant(words('start my rant now it goes'))[0])

    def test_transcript(self):
        got = prepare.transcript([[1, 2, 'Sam', 'one'], [2.5, 3, 'Sam', 'two'], [4, 5, 'Kit', 'three']], [3.6]).splitlines(); self.assertEqual(got[0], '1 Sam: one two'); self.assertIn('MARKED', got[1]); self.assertEqual(got[2], '4 Kit: three')

class Notes(unittest.TestCase):
    def test_what_a_person_would_say(self):
        E = dict(recording='r', beats=[dict(say=['me 10 one two'], cuts=[[1]], before=2, after=55), dict(say=['Sam 20 hello mate'], cuts=[[1]])]); T = build.timeline(E, [], dict(mic=words('one two'), comms=words('hello mate', 20), who=[]), PEOPLE)
        n = '\n'.join(build.notes(T, PEOPLE, True)); [self.assertIn(x, n) for x in ('35 to 50', 'first 2.1 s', 'without a word', 'Sam has not said yes')]
        self.assertNotIn('Sam', '\n'.join(build.notes(T, {**PEOPLE, 'P1': {**PEOPLE['P1'], 'ok': True}}, True)))

class Footage(unittest.TestCase):
    def test_arguments(self):
        self.assertEqual(footage.wanted(['5', '7@300']), [(5, None), (7, 300)]); self.assertEqual([t for t, _ in footage.wanted(['10-20'])], [10, 12, 14, 16, 18, 20]); self.assertEqual(footage.picks('10-12.5 why not\n\n'), [(10, 12.5, 'why not')])

class Example(unittest.TestCase):
    def test_example_is_an_edit(self):
        E = json.loads((SKILL / 'example.json').read_text(encoding='utf-8')); heard = dict(mic=words('Just three of them camping a bridge', 100.5, .2), comms=words("Every raid's the same", 475.1, .4), who=[])
        V = [dict(start=0, end=2, file='voice.wav', words=words('This is it', 0))]; self.assertEqual(len(build.timeline(E, V, heard, PEOPLE)), 5)

if __name__ == '__main__': unittest.main()
