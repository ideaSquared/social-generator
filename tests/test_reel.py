import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import media  # noqa: E402
import music  # noqa: E402
import reel  # noqa: E402
import render  # noqa: E402


class Snap(unittest.TestCase):
    def test_no_beat_unchanged(self):
        self.assertEqual(music.snap([1.3, 2.1], None), [1.3, 2.1])

    def test_cuts_land_on_beats(self):
        out = music.snap([1.6, 1.5, 1.8], 0.5)
        at = 0
        for d in out:
            at += d
            self.assertAlmostEqual(at / 0.5, round(at / 0.5), places=6)

    def test_never_below_minimum(self):
        self.assertTrue(all(d >= 1.2 for d in music.snap([0.4, 0.4, 0.4], 0.5, 1.2)))

    def test_tempos(self):
        tmp = tempfile.mkdtemp()
        try:
            Path(tmp, music.TEMPO_FILE).write_text(json.dumps({'A/x.mp3': 120, 'A/bad.mp3': 'fast', 'A/odd.mp3': 999}))
            t = music.load_tempos(tmp)
            self.assertEqual(t, {'A/x.mp3': 120.0})
            self.assertEqual(music.beat_seconds('A/x.mp3', t), 0.5)
            self.assertIsNone(music.beat_seconds('A/y.mp3', t))
            self.assertEqual(music.load_tempos(tmp + '/nowhere'), {})
        finally:
            shutil.rmtree(tmp)

    def test_shipped_tempo_file_covers_every_track(self):
        tempos = music.load_tempos()
        folder = music.music_dir()
        tracks = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.suffix.lower() in music.EXTS}
        self.assertEqual(set(tempos), tracks)


class Timing(unittest.TestCase):
    HOOK = 'Most rescue dogs wait 3 months for a home.'
    BEATS = ['Shelters are full across the UK', 'Adopting frees a space', 'Every dog gets vet checks first']

    def test_whole_frames_and_total(self):
        for beat in (None, 60 / 72, 60 / 108):
            secs = reel.lengths(self.HOOK, self.BEATS, beat)
            self.assertEqual(len(secs), 5)
            at = 0
            for s in secs:
                at += s
                self.assertAlmostEqual(at * reel.FPS, round(at * reel.FPS), places=2)
            self.assertTrue(7 <= sum(secs) <= 15, sum(secs))
            self.assertTrue(all(s >= reel.MIN_SCENE for s in secs[:-1]))

    def test_short_video_padded_to_minimum(self):
        self.assertGreaterEqual(sum(reel.lengths('Hi', ['Yes'])), reel.MIN_TOTAL - 0.01)

    def test_reveal(self):
        self.assertEqual(reel.reveal(1, 2.0), [0.0])
        r = reel.reveal(6, 2.0)
        self.assertEqual(r[0], 0.0)
        self.assertLessEqual(r[-1], 0.6 * 2.0)
        self.assertEqual(r, sorted(r))


class Command(unittest.TestCase):
    def scenes(self):
        a = reel.Scene('hook', 'Hook', 2.0, media.Picked('/m/a.jpg', 'library'))
        b = reel.Scene('beat', 'Beat one', 2.0, media.Picked('/m/b.mp4', 'library'))
        b.clip_start = 1.0
        c = reel.Scene('beat', 'Beat two', 2.0)
        c.background = Path('/w/bg.png')
        e = reel.Scene('end', 'Close', 2.4)
        e.background = Path('/w/end.png')
        return [a, b, c, e]

    def test_inputs_and_graph(self):
        cmd = reel.command(self.scenes(), '/w/text.txt', '/o/video.mp4', 0, None)
        joined = ' '.join(cmd)
        P = lambda p: str(Path(p))                       # \\m\\b.mp4 on Windows
        self.assertIn(f'-ss 1.000 -t 2.0000 -i {P("/m/b.mp4")}', joined)
        self.assertIn(f'-i {P("/m/a.jpg")}', joined)
        self.assertIn(f'-i {P("/w/bg.png")}', joined)
        self.assertIn(f'-i {P("/w/end.png")}', joined)
        self.assertIn('-f concat -safe 0 -i /w/text.txt', joined)          # given as text, so kept as it is
        graph = cmd[cmd.index('-filter_complex') + 1]
        self.assertIn('concat=n=4:v=1:a=0[bg]', graph)
        self.assertIn('[bg][tx]overlay', graph)
        self.assertNotIn('xfade', graph)                  # hard cuts
        self.assertNotIn('[a]', graph)                    # silent
        self.assertEqual(cmd[cmd.index('-t', cmd.index('-filter_complex')) + 1], '8.400')

    def test_music(self):
        cmd = reel.command(self.scenes(), '/w/text.txt', '/o/v.mp4', 0, '/music/t.mp3', 12.0)
        graph = cmd[cmd.index('-filter_complex') + 1]
        self.assertIn('[5:a]atrim=start=12.000', graph)
        self.assertIn('-map [a]', ' '.join(cmd))

    def test_motion_varies(self):
        self.assertEqual(len({reel.motion(i, 2.0, 0) for i in range(4)}), 4)

    def test_concat_list(self):
        tmp = tempfile.mkdtemp()
        try:
            path = Path(tmp, 'l.txt')
            reel.concat_list([(Path(tmp, 'a.png'), 1.0), (Path(tmp, 'b.png'), 0.5)], path)
            lines = path.read_text().splitlines()
            self.assertEqual(lines[0], 'ffconcat version 1.0')
            self.assertEqual(lines[2], 'duration 1.000')
            self.assertEqual(lines[-1], lines[-3])        # the last file twice
            odd = Path(tmp, "O'Brien")
            odd.mkdir()
            reel.concat_list([(odd / 'a.png', 1.0)], path)
            self.assertIn("O'\\''Brien", path.read_text())
        finally:
            shutil.rmtree(tmp)

    def test_every_brand_has_a_style(self):
        self.assertEqual(set(reel.STYLE), set(render.T))
        for style in reel.STYLE.values():
            self.assertTrue(style['bg']())


HAVE_CHROME = bool(shutil.which(render.CHROME)) or os.path.exists(render.CHROME)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and HAVE_CHROME, 'needs Chrome, ffmpeg and ffprobe')
class EndToEnd(unittest.TestCase):
    def test_build(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            lib = tmp / 'media' / 'AdoptDontShop'
            lib.mkdir(parents=True)
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=640x360:d=5', str(lib / 'clip.mp4')], check=True)
            from PIL import Image
            Image.new('RGB', (800, 1200), (90, 140, 80)).save(lib / 'photo.jpg')
            (lib / 'mark.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4" fill="red"/></svg>')
            os.environ['MEDIA_DIR'] = str(tmp / 'media')
            d = {'hook': 'Most rescue dogs wait for a home.', 'beats': ['Shelters are full', 'Adopting frees a space'],
                 'close': 'Find your dog.', 'visuals': ['- file: photo.jpg', '- file: clip.mp4', '- file: mark.svg']}
            out = tmp / 'out'
            out.mkdir()
            said = []
            got = reel.build('AdoptDontShop', 'ADS-V99', d, out, warn=said.append)
            self.assertEqual(said, [])
            self.assertEqual(got['frames'], 4)
            self.assertEqual([v['source'] for v in got['visuals']], ['library', 'library', 'library'])
            p = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=width,height', '-of', 'json',
                                str(out / 'video.mp4')], capture_output=True, text=True, check=True)
            info = json.loads(p.stdout)
            self.assertEqual((info['streams'][0]['width'], info['streams'][0]['height']), (1080, 1920))
            self.assertAlmostEqual(float(info['format']['duration']), sum(got['scenes']), delta=0.1)
            self.assertEqual(sorted(x.name for x in (out / 'frames').iterdir()), [f'frame_0{i}.png' for i in range(1, 5)])
            self.assertTrue((out / 'cover.png').is_file())
            red = Image.open(out / 'frames' / 'frame_03.png').convert('RGB').getpixel((540, 960))
            self.assertGreater(red[0], red[1] + 80)               # the svg's red circle is drawn at the centre
            newest = max(x.stat().st_mtime for x in (out / 'frames').iterdir())
            self.assertGreaterEqual((out / 'video.mp4').stat().st_mtime, newest)
        finally:
            os.environ.pop('MEDIA_DIR', None)
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
