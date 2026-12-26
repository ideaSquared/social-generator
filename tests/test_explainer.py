import array
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'checks'))
import claims_check  # noqa: E402
import explainer  # noqa: E402
import render  # noqa: E402
import scenes  # noqa: E402
import voice  # noqa: E402

DRAFT = '''Hook: Pigs are not dirty.
Scenes:
- art: muddy-pig | It jumps in a puddle.
- myth: Pigs love being filthy > Pigs love being cool | It is not about the dirt.
- count: 90% of pigs | Nearly all of them.
- steps: First = Heat > Mud | Heat, then mud.
- takeaway: Save this > One > Two | One, then two.
Close: Mud or shower?
Visuals:
- art: muddy-pig

Caption: Which one?'''


def tone(text, name):
    """A stand-in for the voice: a quarter second of sound a word, and no word times."""
    return array.array('h', [3000, -3000] * (voice.RATE // 8 * len(text.split()))), None


class SceneLines(unittest.TestCase):
    def test_good(self):
        self.assertEqual(scenes.parse_line('- myth: A > B | Said.'), dict(type='myth', parts=['A', 'B'], say='Said.', long=False))
        self.assertTrue(scenes.parse_line('+ loop: A > B > C | Said.')['long'])
        self.assertEqual(scenes.COUNT.match('£1,200 a year').groups(), ('£', '1,200', '', 'a year'))
        self.assertEqual(scenes.COUNT.match('4.5% of it').groups(), ('', '4.5', '%', 'of it'))

    def test_bad(self):
        for line in ('dance: x | y', 'just words', 'stock: dog', 'stock: dog | ', 'myth: only one | y', 'steps: a > b > c > d > e | y',
                     'art: ../../secret | y', 'count: many dogs | y',
                     'send: You > Me | y', 'send: rocket = You > Me > Hi | y', 'loop: a > b | y'):
            with self.assertRaises(ValueError, msg=line):
                scenes.parse_line(line)


class Words(unittest.TestCase):
    def test_captions_keep_every_word_and_stop_at_sentences(self):
        for text in ('You sweat when you get hot. A pig barely can.', 'Here is what most people miss. Long is fine.', 'One.', 'A, b, c.'):
            out = explainer.chunks(text)
            self.assertEqual([w for c in out for w in c], text.split())
            for c in out:
                self.assertFalse(any(w[-1] in '.!?' for w in c[:-1]), c)

    def test_word_times(self):
        t = explainer.word_times('One two, three four.', 2.0)
        self.assertEqual(t[0], 0.0)
        self.assertEqual(t, sorted(t))
        self.assertLess(t[-1], 2.0)

    def test_sentences_are_spoken_apart(self):
        self.assertEqual(explainer.sentences('So excited? Skipped. I did it myself.'), ['So excited? Skipped.', 'I did it myself.'])
        samples, starts = explainer.speak_line('One two three. Four five six.', tone, 'any')
        self.assertEqual(len(starts), 6)
        self.assertAlmostEqual(starts[3], 0.75 + explainer.PAUSE, places=2)
        self.assertAlmostEqual(len(samples) / voice.RATE, 1.5 + explainer.PAUSE, places=2)

    def test_the_voice_says_when_words_start(self):
        said = lambda text, name: (tone(text, name)[0], [0.0, 0.1, 0.9][:len(text.split())])
        samples, starts = explainer.speak_line('One two three. Four five six.', said, 'any')
        self.assertEqual([round(t, 3) for t in starts], [round(t, 3) for t in [0.0, 0.1, 0.9, 0.75 + explainer.PAUSE + 0.0, 0.85 + explainer.PAUSE, 1.65 + explainer.PAUSE]])


class Voices(unittest.TestCase):
    def test_every_brand_has_one(self):
        self.assertEqual(set(voice.VOICES), set(explainer.LOOK))

    def test_each_brand_is_read_in_its_own_voice(self):
        asked = []

        class Model:
            def get_voices(self):
                return ['af_heart', 'bm_george']

            def create(self, text, voice, speed, lang):
                asked.append((voice, lang))
                return type('Audio', (), {'tolist': lambda self: [0.5] * 4800})(), 24000
        old, voice._model = voice._model, Model()
        try:
            self.assertEqual(voice.speak('Hi', 'af_heart')[1], None)         # a model without timings still speaks
            voice.speak('Hi', 'bm_george')
            with self.assertRaises(voice.VoiceError):
                voice.speak('Hi', 'nobody')
        finally:
            voice._model = old
        self.assertEqual(asked, [('af_heart', 'en-us'), ('bm_george', 'en-gb')])


class WordTimes(unittest.TestCase):
    """The model's phoneme times placed on the written words, with a stand-in model that spells each word as its letters."""
    SPOKEN = {'90%': 'nIntI pxsEnt', 'a': 'x', 'the': 'Dx'}

    class Model:
        has_timings = True

        def __init__(self, heard):
            self.heard = heard
            self.tokenizer = self

        def phonemize(self, word, lang):
            return WordTimes.SPOKEN.get(word.strip('.,').lower(), word) + ''.join(c for c in word if c in '.,')

        def get_voices(self):
            return ['af_heart']

        def create_timed(self, text, voice, speed, lang, sentence_pause, clause_pause):
            samples = [0.0] * 2400 + [0.5] * 4800 + [0.0] * 2400          # a tenth of a second of quiet in front
            spans = [type('T', (), dict(phoneme=p, start=0.1 + i / 10, end=0.2 + i / 10))() for i, p in enumerate(self.heard)]
            return type('Audio', (), {'tolist': lambda self: samples})(), 24000, spans

    def starts(self, text, heard):
        return voice.word_starts(self.Model(heard), text, 'en-us', [(p, 0.1 * i, 0.1 * i + 0.1) for i, p in enumerate(heard)])

    def test_words_found_by_their_sounds(self):
        self.assertEqual([round(t, 1) for t in self.starts('Go now.', 'Go now.')], [0.0, 0.3])
        got = self.starts('At 90% it is.', 'At nIntI pxsEnt it is.')
        self.assertEqual([round(t, 1) for t in got], [0.0, 0.3, 1.6, 1.9])     # "90%" is two spoken words, "it" still starts where it is said

    def test_a_reading_that_does_not_match_gives_no_times(self):
        self.assertIsNone(self.starts('Go now.', 'something else entirely'))

    def test_times_follow_the_trimmed_sound(self):
        old, voice._model = voice._model, self.Model('Hi.')
        try:
            samples, starts = voice.speak('Hi.', 'af_heart')
        finally:
            voice._model = old
        self.assertEqual(len(starts), 1)
        self.assertAlmostEqual(starts[0], 0.1 - (2400 - 240) / voice.RATE, places=2)     # the quiet at the front is cut off

    def test_an_older_model_file_is_fetched_again(self):
        with tempfile.TemporaryDirectory() as d:
            fetched = []
            names = dict(voice.FILES)
            voice.FILES = {'m.onnx': voice.hashlib.sha256(b'new').hexdigest()}
            Path(d, 'm.onnx').write_bytes(b'old')
            old = voice.urllib.request.urlretrieve, os.environ.get('KOKORO_DIR')
            voice.urllib.request.urlretrieve = lambda url, to: (fetched.append(url), Path(to).write_bytes(b'new'))
            os.environ['KOKORO_DIR'] = d
            try:
                voice.download()
                voice.download()
            finally:
                voice.FILES = names
                voice.urllib.request.urlretrieve = old[0]
                os.environ.pop('KOKORO_DIR') if old[1] is None else os.environ.__setitem__('KOKORO_DIR', old[1])
            self.assertEqual(len(fetched), 1)
            self.assertEqual(Path(d, 'm.onnx').read_bytes(), b'new')


class Pages(unittest.TestCase):
    def test_frames_cover_changes_only(self):
        p = explainer.Page('Hi there', 1.0, 3.0)
        p.box('x', 1.0)
        f = p.frames()
        self.assertEqual(f[0], 0)
        self.assertTrue(set(range(30, 41)) <= set(f))
        self.assertLess(max(f), 90)
        self.assertLess(len(f), 20)

    def test_nothing_starts_too_late_to_be_seen(self):
        p = explainer.Page('Hi', 1.0, 2.0)
        p.box('x', 5.0)
        self.assertLess(p.busy[-1][1], 2.0)

    def test_diagrams_move_and_keep_their_words(self):
        for kind, parts in (('send', ['phone = <You>', 'server = Them', 'key = Hi', 'eye = Snoop']), ('send', ['<You>', 'Them', 'Hi']), ('loop', ['<You>', 'B', 'C', 'D']),
                            ('timeline', ['1 day = <You>', 'B', 'C']), ('stack', ['<You>', 'B'])):
            with self.subTest(kind=kind, n=len(parts)):
                p = explainer.Page('Hi there', 2.0, 3.0)
                explainer.draw(p, 'CreatrGrid', dict(type=kind, parts=parts, say='Hi there'), False)
                body = ''.join(p.html)
                self.assertIn('&lt;You&gt;', body)
                self.assertNotIn('<You>', body)
                self.assertTrue(all(0 <= t < 3.0 for t, _ in p.sounds))
                self.assertGreater(len(p.frames()), 40)
        self.assertEqual(set(explainer.ICON), set(scenes.ICONS))

    def test_text_is_escaped(self):
        p = explainer.Page('a <b> c', 1.0, 2.0)
        explainer.draw(p, 'ideaSquared', dict(type='myth', parts=['<i>', 'y'], say='a <b> c'), False)
        self.assertNotIn('<i>', ''.join(p.html))
        self.assertNotIn('<b>', ''.join(p.html))


class Art(unittest.TestCase):
    def test_every_drawing_follows_the_rules(self):
        found = list(explainer.ART.glob('*/*.svg'))
        self.assertTrue(found)
        for path in found:
            with self.subTest(path.name):
                self.assertIn(path.parent.name, explainer.LOOK)
                self.assertRegex(path.stem, scenes.SAFE_ART)
                root = ET.fromstring(path.read_text(encoding='utf-8'))
                self.assertEqual(root.get('viewBox'), '0 0 900 900')
                tags = [e.tag.split('}')[-1] for e in root.iter()]
                text = path.read_text(encoding='utf-8')
                moves = '@keyframes' in text                    # a custom moving scene (.claude/skills/custom-scene)
                for bad in ('script', 'image', 'foreignObject', 'animate', 'animateTransform', 'animateMotion', 'set') + (() if moves else ('text',)):
                    self.assertNotIn(bad, tags)
                self.assertNotRegex(text.replace('xmlns="http://www.w3.org/2000/svg"', ''), r'https?:|@import|href="[^#]')
                if moves:
                    self.assertIn('var(--len)', text)
                else:
                    self.assertTrue(3 <= sum(e.tag.endswith('}g') for e in root) <= 5)

    def test_missing(self):
        with self.assertRaises(ValueError):
            explainer.art_file('ideaSquared', 'no-such-thing')


class Ink(unittest.TestCase):
    def test_marks_are_drawn_when_their_word_is_said(self):
        with tempfile.TemporaryDirectory() as tmp:
            svg = Path(tmp) / 'a.svg'
            svg.write_text('<svg><g class="part" data-out="w2"><path data-at="w1+.2" d="M0 0L9 9"/></g><text data-at="0.5">hi</text></svg>', encoding='utf-8')
            page = explainer.Page('one two three', 1.5, 2.0, [0.1, 0.4, 0.9])
            explainer.draw_ink(page, svg)
        body = ''.join(page.html)
        self.assertIn('<path style="--at:0.6s"', body)
        self.assertIn('style="--out:0.9s"', body)
        self.assertIn('<text style="--at:0.5s"', body)
        self.assertNotIn('data-at', body)
        self.assertEqual([n for _, n in page.sounds], ['pen'])      # two marks close together make one sound

    def test_marks_are_only_for_the_clip_they_were_drawn_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip, other, bare = (Path(tmp) / n for n in ('ring.mp4', 'other.mp4', 'bare.mp4'))
            for f in (clip, other, bare, clip.with_suffix('.svg'), other.with_suffix('.svg')):
                f.write_bytes(b'')
            said = []
            self.assertEqual(explainer.ink_marks(explainer.media.Picked(clip), 'ring.mp4', 'X1: scene 1', said.append), clip.with_suffix('.svg'))
            self.assertEqual(said, [])
            # The clip named is missing, so another one plays (or none): its own marks, or no file at all, must not be used.
            self.assertIsNone(explainer.ink_marks(explainer.media.Picked(other), 'ring.mp4', 'X1: scene 1', said.append))
            self.assertIsNone(explainer.ink_marks(explainer.media.Picked(), 'ring.mp4', 'X1: hook', said.append))
            self.assertIsNone(explainer.ink_marks(explainer.media.Picked(bare), 'bare.mp4', 'X1: scene 2', said.append))
        self.assertEqual(len(said), 3)
        self.assertIn('"ring.mp4" is not in the media folder', said[0])
        self.assertIn('bare.svg is not beside the clip', said[2])

    def test_an_ink_scene_without_marks_is_a_plain_clip(self):
        page = explainer.Page('one two', 1.0, 2.0, [0.1, 0.4])
        explainer.draw(page, 'ideaSquared', dict(type='ink', parts=['ring.mp4'], say='one two'), True)
        self.assertIn('class="scrim"', ''.join(page.html))
        self.assertNotIn('class="ink"', ''.join(page.html))


class Sound(unittest.TestCase):
    def test_effects_repeat_exactly(self):
        for name in ('whoosh', 'pop', 'ding', 'thud'):
            self.assertEqual(explainer.effect(name), explainer.effect(name))
            self.assertLess(max(abs(x) for x in explainer.effect(name)), 32767 * .34)

    def test_command(self):
        full = ' '.join(explainer.sound_command('s.mp4', 'e.wav', 'v.wav', 'o.mp4', 30.0, 't.mp3', 4.0))
        self.assertIn('[3:a]atrim=start=4.000', full)
        self.assertIn('volume=-17dB', full)
        self.assertIn('volume=1.50dB,alimiter', ' '.join(explainer.sound_command('s.mp4', 'e.wav', 'v.wav', 'o.mp4', 30.0, gain=1.5)))
        self.assertIn('amix=inputs=3', full)
        self.assertIn('-c:v copy', full)
        quiet = ' '.join(explainer.sound_command('s.mp4', 'e.wav', None, 'o.mp4', 30.0, 't.mp3'))
        self.assertIn('[2:a]atrim', quiet)
        self.assertIn('volume=0dB', quiet)


class Claims(unittest.TestCase):
    def rules(self, content):
        row = {'Brand': 'Wellyboot Games', 'Title': 'Pigs', 'Content': content, 'Asset ID': 'X1', 'Format': 'Text-on-screen video',
               'Check before posting': 'source'}
        return [(level, rule) for level, rule, _ in claims_check.check_row(row, set())]

    def test_good_draft(self):
        self.assertEqual(self.rules(DRAFT), [])

    def test_bad_scene_fails(self):
        self.assertIn(('ERROR', 'bad-scene'), self.rules(DRAFT.replace('- art: muddy-pig |', '- dance: pig |')))

    def test_warnings(self):
        self.assertIn(('WARNING', 'long-scene'), self.rules(DRAFT.replace('It jumps in a puddle.', 'word ' * 19)))
        more = DRAFT.replace('Close:', '+ loop: A > B > C | Round it goes.\n' * 6 + 'Close:')
        self.assertEqual(self.rules(more), [])                  # only the short cut's scenes are counted
        self.assertIn(('WARNING', 'scene-count'), self.rules(DRAFT.replace('- count: 90% of pigs | Nearly all of them.\n', '')))


class Build(unittest.TestCase):
    def test_parse(self):
        d = render.parse(DRAFT)
        self.assertEqual(len(d['scenes']), 5)
        fr, w, h = render.frames('Pigs', d)
        self.assertEqual((len(fr), w, h), (7, 1080, 1920))
        longer = render.parse(DRAFT.replace('Close:', '+ stack: A > B | Only on TikTok.\nClose:'))
        self.assertEqual((len(longer['scenes']), len(render.frames('Pigs', longer)[0])), (6, 7))

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and (shutil.which(str(render.CHROME)) or os.path.exists(str(render.CHROME))),
                         'needs Chrome and ffmpeg')
    def test_real_video(self):
        for speak, voiced in ((tone, True), (None, False)):
            d = render.parse(DRAFT.replace('Close:', '+ stack: A > B | Only on TikTok.\nClose:') if voiced else DRAFT)
            with self.subTest(voiced=voiced):
                tmp, said = tempfile.mkdtemp(), []

                def none(*_):
                    raise voice.VoiceError('no voice here')
                try:
                    m = explainer.build('Wellyboot Games', 'X1', d, tmp, warn=said.append, speak=speak or none)
                    info = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height:format=duration',
                                                      '-of', 'json', os.path.join(tmp, 'video.mp4')], capture_output=True, text=True).stdout)
                    self.assertEqual({s['codec_type'] for s in info['streams']}, {'video', 'audio'})
                    self.assertAlmostEqual(float(info['format']['duration']), sum(m['scenes']), delta=0.1)
                    self.assertEqual(len(list(Path(tmp, 'frames').iterdir())), 7)
                    self.assertTrue(Path(tmp, 'cover.png').is_file())
                    self.assertEqual(Path(tmp, 'video_long.mp4').is_file(), voiced)
                    if voiced:
                        self.assertEqual((len(m['long']), len(list(Path(tmp, 'frames_long').iterdir()))), (8, 8))
                    self.assertEqual(any('no narration' in x for x in said), not voiced)
                    if voiced:
                        self.assertAlmostEqual(explainer.loudness(os.path.join(tmp, 'video.mp4')), -14, delta=1)
                    self.assertEqual(m['voice'], voice.VOICES['Wellyboot Games'] if voiced else None)
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
