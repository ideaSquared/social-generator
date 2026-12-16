"""Tests for trend_build.py: game trend videos built from footage on the owner's PC and sent to the app's Trends page.
No network and no game: the fake app from test_pull runs on 127.0.0.1, the clips are tiny ffmpeg test patterns, and the
text overlays are drawn with Pillow (one test renders a real overlay with Chrome when it is installed). ffmpeg makes the real
video, so its size, codec, silence and fast start are checked on the file that was uploaded."""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
import trend_build as tb
import test_pull
from test_pull import FakeApp, KEY, TOKEN

FFMPEG = shutil.which('ffmpeg') and shutil.which('ffprobe')
WHO = {'organisation': {'name': 'Example'}, 'workspaces': [
    {'id': 'w2', 'name': 'Games', 'timezone': 'Europe/London', 'scheduleSettingsSaved': True, 'brands': [
        {'id': 'b2', 'name': 'Wellyboot Games', 'accounts': [
            {'platform': 'tiktok', 'platformLabel': 'TikTok', 'name': 'wellyboot', 'displayName': '@wellyboot'},
            {'platform': 'instagram', 'platformLabel': 'Instagram', 'name': 'wellyboot', 'displayName': '@wellyboot'}]}]}]}
CONTENT = ('Hook: Only staying for one drink.\nBeats:\n- The farmer, at 2am\nClose: Muck In. Out now.\n'
           'Shots:\n- 0–2 s: yard — the farmer walks into the barn\n- 2-3.5 s: paddocks — the pig runs from the farmer\n\n'
           'Caption: One drink. #muckin #indiegame')


def game_trend(key='WB-T01', **kw):
    d = {'key': key, 'brand': 'Wellyboot Games', 'title': 'Only one drink', 'format': 'video', 'platform': 'TikTok',
         'alsoPostTo': ['Instagram'], 'campaign': None, 'pillar': 'Muck In', 'content': CONTENT, 'checkNotes': '', 'link': None,
         'plannedWeek': None, 'plannedWeekday': None, 'plannedDate': None, 'music': None, 'sources': [], 'revision': 1,
         'claimToken': TOKEN, 'leaseExpiresAt': '2030-01-01T00:30:00Z', 'kind': 'trend',
         'trendSound': 'https://www.tiktok.com/music/one-drink-1', 'trendUseBy': '2027-01-31', 'buildOn': 'local'}
    d.update(kw)
    return d


def make_clip(path, seconds, size='320x240'):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'testsrc=size={size}:rate=30:duration={seconds}',
                    '-f', 'lavfi', '-i', f'sine=frequency=440:duration={seconds}', '-shortest',
                    '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(path)], check=True)


def fake_overlay(text, last, png):
    """Stands in for Chrome: a transparent 1080x1920 PNG with a panel at the top."""
    im = Image.new('RGBA', (1080, 1920), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((72, 240, 1008, 520 if not last else 600), fill=(19, 38, 27, 224))
    im.save(png)


def ffprobe(path):
    p = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,codec_name,width,height:format=duration',
                        '-of', 'json', str(path)], stdout=subprocess.PIPE, text=True, check=True)
    return json.loads(p.stdout)


class Script(unittest.TestCase):
    def test_the_shot_list_is_read_with_any_dash_and_bad_lines_are_named(self):
        shots, problems = tb.shots_of(CONTENT)
        self.assertEqual(shots, [(0.0, 2.0, 'yard', 'the farmer walks into the barn'), (2.0, 3.5, 'paddocks', 'the pig runs from the farmer')])
        self.assertEqual(problems, [])
        shots, problems = tb.shots_of('Hook: h\nShots:\n- 0-3 s: overview\n- pig runs\n- 4-2 s: yard\n'
                                      '- 0 s - 2 s: shop - a pass\n- 2-3 s: the pig runs\n')
        self.assertEqual([(s.name, s.what) for s in shots], [('overview', ''), ('shop', 'a pass')])
        self.assertEqual(len(problems), 3)
        self.assertIn('"0-3 s: paddocks \u2014 what happens"', problems[0])

    def test_the_game_records_whole_seconds_rounded_up_and_at_least_one(self):
        S = tb.Shot
        self.assertEqual([tb.capture_seconds(S(0, e, 'x', '')) for e in (3, 3.2, 0.4, 2.999)], [3, 4, 1, 3])
        self.assertEqual(tb.shots_of('Hook: h\nBeats:\n- a')[0], [])

    def test_the_on_screen_text_is_hook_beats_close_and_never_the_shots(self):
        self.assertEqual(tb.on_screen(game_trend()), ['Only staying for one drink.', 'The farmer, at 2am', 'Muck In. Out now.'])
        self.assertEqual(tb.on_screen(game_trend(content='Shots:\n- 0-2 s: x\n\nCaption: c')), ['Only one drink'])

    def test_capture_placeholders_stay_one_argument_each_and_no_shell_is_used(self):
        args = tb.split_command('MuckIn.exe -capture {key} -shot {shot} -n {n} -seconds {seconds} -describe {description} -out "{out}"')
        filled = tb.fill(args, tb.values_for('WB-T01', 2, tb.Shot(2, 3.5, 'paddocks', 'the pig; rm -rf / "runs"'), '/tmp/a b/shot-02.mp4'))
        self.assertEqual(filled, ['MuckIn.exe', '-capture', 'WB-T01', '-shot', 'paddocks', '-n', '2', '-seconds', '2', '-describe',
                                  'the pig; rm -rf / "runs"', '-out', '/tmp/a b/shot-02.mp4'])

    def test_game_runs_the_capture_script_on_windows_and_the_exe_elsewhere(self):
        env = {'MUCKIN_EXE': r'B:\Game\MuckIn.exe', 'MUCKIN_CAPTURE_SCRIPT': r'B:\Game\tools\capture-shot.ps1'}
        args, problem = tb.game_command(env, windows=True)
        self.assertIsNone(problem)
        self.assertEqual(tb.fill(args, {'shot': 'yard', 'seconds': 3, 'out': r'C:\o\shot-01.mp4'}),
                         ['powershell', '-ExecutionPolicy', 'Bypass', '-File', r'B:\Game\tools\capture-shot.ps1', '-Exe',
                          r'B:\Game\MuckIn.exe', '-Shot', 'yard', '-Seconds', '3', '-Out', r'C:\o\shot-01.mp4'])
        args, _ = tb.game_command(env, windows=False)
        self.assertEqual(tb.fill(args, {'shot': 'yard', 'seconds': 3, 'out': '/o/shot-01.mp4'}),
                         [r'B:\Game\MuckIn.exe', '-muckin-capture', 'yard', '-muckin-capture-seconds', '3',
                          '-muckin-capture-out', '/o/shot-01.mp4'])
        self.assertIn('MUCKIN_EXE', tb.game_command({}, windows=True)[1])

    def test_the_text_shares_the_video_equally(self):
        self.assertEqual(tb.windows(3, 6), [(0, 2), (2, 4), (4, 6)])
        self.assertEqual(tb.windows(1, 3.5), [(0, 3.5)])

    def test_the_ffmpeg_command_is_vertical_silent_fast_start_and_cuts_each_clip(self):
        cmd = tb.video_command(['a.mp4', 'b.mov'], [2.0, 1.5], ['t1.png', 't2.png'], [(0, 1.75), (1.75, 3.5)], 'out.mp4')
        joined = ' '.join(cmd)
        self.assertEqual(cmd[cmd.index('a.mp4') - 3:cmd.index('a.mp4')], ['-t', '2.000', '-i'])
        self.assertIn('scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920', joined)
        self.assertIn('tpad=stop_mode=clone:stop_duration=1.500,trim=duration=1.500', joined)
        self.assertIn('concat=n=2:v=1:a=0', joined)
        self.assertIn("enable='between(t,1.750,3.499)'", joined)
        for flag in ('-an', '+faststart', 'libx264', 'yuv420p'):
            self.assertIn(flag, cmd)
        self.assertNotIn('-map 0:a', joined)


class Footage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.shots = [tb.Shot(0, 2, 'yard', 'a'), tb.Shot(2, 3, 'shop', '')]

    def touch(self, *names):
        for n in names:
            (self.dir / 'WB-T01' / n).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / 'WB-T01' / n).write_bytes(b'x')

    def test_missing_clips_are_named_with_their_folder_length_and_what_to_record(self):
        clips, todo = tb.clips_in(self.dir, 'WB-T01', self.shots)
        self.assertIsNone(clips)
        self.assertEqual(todo, [f'{self.dir / "WB-T01" / "shot-01.mp4"}  (2 s: yard \u2014 a)', f'{self.dir / "WB-T01" / "shot-02.mp4"}  (1 s: shop)'])
        self.touch('shot-02.mov')
        self.assertEqual(tb.clips_in(self.dir, 'WB-T01', self.shots)[1], [f'{self.dir / "WB-T01" / "shot-01.mp4"}  (2 s: yard \u2014 a)'])

    def test_shot_files_in_any_video_format_are_used_in_shot_order(self):
        self.touch('shot-02.mov', 'shot-01.mkv', 'notes.txt')
        clips, todo = tb.clips_in(self.dir, 'WB-T01', self.shots)
        self.assertEqual([c.name for c in clips], ['shot-01.mkv', 'shot-02.mov'])

    def test_without_shot_files_the_first_videos_in_name_order_are_used(self):
        self.touch('take 10.mp4', 'take 2.mp4', 'take 3.mp4', 'readme.txt')
        clips, todo = tb.clips_in(self.dir, 'WB-T01', self.shots)
        self.assertEqual([c.name for c in clips], ['take 2.mp4', 'take 3.mp4'])
        shutil.rmtree(self.dir / 'WB-T01'); self.touch('take 1.mp4')
        self.assertIsNone(tb.clips_in(self.dir, 'WB-T01', self.shots)[0])


@unittest.skipUnless(FFMPEG, 'needs ffmpeg')
class Building(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = tempfile.TemporaryDirectory()
        cls.two = Path(cls.store.name) / 'two.mp4'; make_clip(cls.two, 2.2)
        cls.short = Path(cls.store.name) / 'short.mp4'; make_clip(cls.short, 0.8, '240x320')

    @classmethod
    def tearDownClass(cls):
        cls.store.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.work, self.clips = Path(self.tmp.name) / 'out-trends', Path(self.tmp.name) / 'footage'
        patcher = mock.patch.object(test_pull, 'WHO', WHO); patcher.start(); self.addCleanup(patcher.stop)
        self.app = FakeApp(); self.app.keys_honoured = True; self.addCleanup(self.app.close)
        self.captured = []

    def record(self, key='WB-T01', short=False):
        for n, src in ((1, self.two), (2, self.short if short else self.two)):
            (self.clips / key).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, self.clips / key / f'shot-{n:02d}.mp4')

    def go(self, *args, drafts=None, capture_runner=None, extra_env=None, windows=None):
        if drafts is not None:
            self.app.queue = list(drafts)
        env = {'PUBLISHER_URL': self.app.url, 'PUBLISHER_IMPORT_KEY': KEY, **(extra_env or {})}
        o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(o):
            code = tb.main(['--out', str(self.work), '--clips', str(self.clips), *args], env=env, sleep=lambda s: None,
                           overlay=fake_overlay, capture_runner=capture_runner or self.fake_capture, windows=windows)
        text = o.getvalue()
        self.assertNotIn(KEY, text)
        return code, text

    def fake_capture(self, args, timeout):
        """The game's capture mode as a stand-in: writes a clip to the path after -out."""
        self.captured.append(args)
        make_clip(args[args.index('-out') + 1], 2.2)
        return 0, 'captured'

    def uploaded_video(self):
        found = list(self.work.glob('WB-T01/posts/Wellyboot Games/TikTok/WB-T01/WB-T01_TikTok.mp4'))
        self.assertEqual(len(found), 1)
        return found[0]

    def test_a_trend_with_recorded_clips_is_built_vertical_silent_and_sent_to_trends(self):
        self.record()
        code, text = self.go(drafts=[game_trend(), test_pull.card()])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.claims, [{'limit': 1, 'builder': self.app.claims[0]['builder'], 'keys': ['WB-T01'], 'buildOn': 'local'}])
        self.assertEqual([d['key'] for d in self.app.queue], ['ISQ-D01'])    # the home server's draft is never taken here
        for line in ('WB-T01  Only one drink  (Wellyboot Games)', 'sound: https://www.tiktok.com/music/one-drink-1  (use by 2027-01-31)',
                     'text 1: Only staying for one drink.', 'shot 2: 2-3.5 s (1.5 s): paddocks \u2014 the pig runs from the farmer',
                     'WB-T01  built, sent to Trends, to post by hand with its sound'):
            self.assertIn(line, text)
        post = self.app.posts['WB-T01']
        self.assertEqual((post['kind'], post['trendSound'], post['trendUseBy'], post['format']),
                         ('trend', 'https://www.tiktok.com/music/one-drink-1', '2027-01-31', 'video'))
        self.assertEqual([v['platform'] for v in post['variants']], ['TikTok', 'Instagram'])
        self.assertTrue(post['videoAssetId'] and post['coverMediaAssetId'])
        self.assertEqual(self.app.results[-1][0], 'WB-T01')
        self.assertEqual(self.app.results[-1][1]['outcome'], 'built')
        video = self.uploaded_video()
        self.assertEqual(self.app.videos[0]['bytes'], video.stat().st_size)
        info = ffprobe(video)
        streams = info['streams']
        self.assertEqual([(s['codec_type'], s['codec_name'], s['width'], s['height']) for s in streams], [('video', 'h264', 1080, 1920)])
        self.assertAlmostEqual(float(info['format']['duration']), 3.5, delta=0.15)
        head = video.read_bytes()[:4096]
        self.assertLess(head.find(b'moov'), video.read_bytes().find(b'mdat'))   # fast start: the index comes first
        self.assertTrue(list(self.work.glob('WB-T01/posts/Wellyboot Games/TikTok/WB-T01/*_cover.png')))

    def test_missing_footage_names_the_files_to_record_and_claims_and_reports_nothing(self):
        (self.clips / 'WB-T01').mkdir(parents=True)
        shutil.copyfile(self.two, self.clips / 'WB-T01' / 'shot-01.mp4')
        code, text = self.go(drafts=[game_trend()])
        self.assertEqual(code, 0, text)
        self.assertIn('WB-T01  waiting for footage. Record these clips, then run trend_build.py again:', text)
        self.assertIn(f'{self.clips / "WB-T01" / "shot-02.mp4"}  (1.5 s: paddocks \u2014 the pig runs from the farmer)', text)
        self.assertNotIn('shot-01.mp4  (', text)
        self.assertIn('1 draft(s) are waiting for footage; they stay waiting in the app.', text)
        self.assertEqual((self.app.claims, self.app.results, self.app.posts), ([], [], {}))
        self.assertEqual(len(self.app.queue), 1)

    def test_a_short_clip_holds_its_last_frame_and_says_so(self):
        self.record(short=True)
        code, text = self.go(drafts=[game_trend()])
        self.assertEqual(code, 0, text)
        self.assertIn('shot 2 is 0.8 s but should be 1.5 s, so its last frame is held to fill it', text)
        self.assertAlmostEqual(float(ffprobe(self.uploaded_video())['format']['duration']), 3.5, delta=0.15)
        self.assertEqual(self.app.results[-1][1]['messages'][0]['rule'], 'footage')

    def test_the_game_capture_command_makes_each_clip(self):
        code, text = self.go('--capture', 'MuckIn -capture {key} -shot {shot} -seconds {seconds} -describe {description} -out {out}',
                             drafts=[game_trend()])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.claims[0]['buildOn'], 'local')
        self.assertNotIn('keys', self.app.claims[0])
        self.assertEqual([a[:9] for a in self.captured], [
            ['MuckIn', '-capture', 'WB-T01', '-shot', 'yard', '-seconds', '2', '-describe', 'the farmer walks into the barn'],
            ['MuckIn', '-capture', 'WB-T01', '-shot', 'paddocks', '-seconds', '2', '-describe', 'the pig runs from the farmer']])
        self.assertTrue(self.captured[0][10].endswith(os.path.join('WB-T01', 'capture', 'shot-01.mp4')))
        self.assertIn('WB-T01  built, sent to Trends', text)

    def test_a_capture_that_writes_no_clip_leaves_the_draft_unreported(self):
        code, text = self.go('--capture', 'MuckIn -out {out}', drafts=[game_trend()], capture_runner=lambda a, t: (3, 'no scene\n'))
        self.assertEqual(code, 0, text)
        self.assertIn('WB-T01  waiting for footage: the game capture did not make every clip.', text)
        self.assertIn('shot 1 (yard \u2014 the farmer walks into the barn): the capture command failed, it exited with code 3: no scene', text)
        self.assertIn('stays claimed by this run until its 30 minutes end', text)
        self.assertEqual((self.app.results, self.app.posts), ([], {}))
        self.assertIn('1 waiting for footage', text)

    def game_capture(self, args, timeout):
        """The game's capture-shot.ps1 as a stand-in: a clip to -Out, or exit 1 with its one line for an unknown shot."""
        self.captured.append(args)
        if args[args.index('-Shot') + 1] == 'barn':
            return 1, 'Capture failed: no shot called barn\n'
        make_clip(args[args.index('-Out') + 1], int(args[args.index('-Seconds') + 1]))
        return 0, ''

    def test_game_runs_the_capture_script_per_shot_with_whole_seconds(self):
        env = {'MUCKIN_EXE': r'B:\GameDev\MuckIn.exe', 'MUCKIN_CAPTURE_SCRIPT': r'B:\GameDev\tools\capture-shot.ps1'}
        code, text = self.go('--game', drafts=[game_trend()], capture_runner=self.game_capture, extra_env=env, windows=True)
        self.assertEqual(code, 0, text)
        self.assertEqual([a[:12] for a in self.captured], [
            ['powershell', '-ExecutionPolicy', 'Bypass', '-File', r'B:\GameDev\tools\capture-shot.ps1', '-Exe',
             r'B:\GameDev\MuckIn.exe', '-Shot', 'yard', '-Seconds', '2', '-Out'],
            ['powershell', '-ExecutionPolicy', 'Bypass', '-File', r'B:\GameDev\tools\capture-shot.ps1', '-Exe',
             r'B:\GameDev\MuckIn.exe', '-Shot', 'paddocks', '-Seconds', '2', '-Out']])
        self.assertIn('WB-T01  built, sent to Trends', text)
        self.assertAlmostEqual(float(ffprobe(self.uploaded_video())['format']['duration']), 3.5, delta=0.15)

    def test_a_failed_game_capture_shows_its_line_and_leaves_the_draft(self):
        env = {'MUCKIN_EXE': r'B:\GameDev\MuckIn.exe', 'MUCKIN_CAPTURE_SCRIPT': r'B:\GameDev\tools\capture-shot.ps1'}
        content = CONTENT.replace('yard \u2014', 'barn \u2014')
        code, text = self.go('--game', drafts=[game_trend(content=content)], capture_runner=self.game_capture, extra_env=env,
                             windows=True)
        self.assertEqual(code, 0, text)
        self.assertIn('shot 1 (barn \u2014 the farmer walks into the barn): the capture command failed, it exited with code 1: '
                      'Capture failed: no shot called barn', text)
        self.assertEqual((self.app.results, self.app.posts), ([], {}))
        self.assertIn('1 waiting for footage', text)

    def test_game_needs_its_settings(self):
        code, text = self.go('--game')
        self.assertEqual(code, 2); self.assertIn('--game needs MUCKIN_EXE', text)
        code, text = self.go('--game', '--capture', 'x {out}', extra_env={'MUCKIN_EXE': 'MuckIn'})
        self.assertEqual(code, 2); self.assertIn('use --game or --capture, not both', text)

    def test_a_clip_ffmpeg_cannot_read_is_named_and_the_draft_is_left(self):
        self.record()
        (self.clips / 'WB-T01' / 'shot-02.mp4').write_bytes(b'not a video')
        code, text = self.go(drafts=[game_trend()])
        self.assertIn('is not a video ffmpeg can read: record shot 2 again (paddocks \u2014 the pig runs from the farmer)', text)
        self.assertEqual((self.app.results, self.app.posts), ([], {}))

    def test_a_draft_with_no_shots_is_claimed_and_reported_failed(self):
        code, text = self.go(drafts=[game_trend(content='Hook: h\nBeats:\n- b\n\nCaption: c')])
        self.assertEqual(code, 1, text)
        self.assertEqual(self.app.results[0][1]['outcome'], 'failed')
        self.assertIn('no "Shots:" list', self.app.results[0][1]['messages'][0]['detail'])

    def test_dry_run_lists_each_game_trend_and_its_footage_and_claims_nothing(self):
        self.record('WB-T02')
        code, text = self.go('--dry-run', drafts=[game_trend(), game_trend('WB-T02', claimToken='t2'), test_pull.card()])
        self.assertEqual(code, 0, text)
        self.assertIn('Dry run: 2 draft(s) need game footage. Nothing was claimed.', text)
        self.assertIn('footage missing, record:', text)
        self.assertIn(f'footage ready in {self.clips / "WB-T02"}', text)
        self.assertNotIn('ISQ-D01', text)
        self.assertEqual(self.app.claims, [])
        code, text = self.go('--dry-run', '--capture', 'MuckIn -shot {shot} -out {out}')
        self.assertIn('the game capture runs once per shot, the first: MuckIn -shot yard -out shot-01.mp4', text)

    def test_clean_deletes_the_built_draft_folder(self):
        self.record()
        code, text = self.go('--clean', drafts=[game_trend()])
        self.assertEqual(code, 0, text)
        self.assertFalse((self.work / 'WB-T01').exists())
        self.assertTrue((self.clips / 'WB-T01' / 'shot-01.mp4').is_file())   # the owner's recordings are never touched

    def test_options_are_checked(self):
        for args, words in ((['--capture', 'MuckIn -shot {shot}'], 'must write each clip to {out}'),
                            (['--limit', '0'], '--limit must be from 1 to 20'),
                            (['--capture', 'MuckIn "unclosed -out {out}'], 'not a command I can read')):
            code, text = self.go(*args)
            self.assertEqual(code, 2, text); self.assertIn(words, text)


@unittest.skipUnless(shutil.which(os.path.basename(tb.render.CHROME)) or os.path.exists(tb.render.CHROME), 'needs Chrome')
class RealOverlay(unittest.TestCase):
    def test_chrome_draws_an_outlined_caption_with_no_panel(self):
        with tempfile.TemporaryDirectory() as d:
            png = Path(d) / 'text_01.png'
            tb.chrome_overlay('Only staying for one drink.', True, png)
            with Image.open(png) as im:
                self.assertEqual((im.mode, im.size), ('RGBA', (1080, 1920)))
                self.assertEqual(im.getpixel((5, 5))[3], 0)                  # the game shows through
                self.assertEqual(im.getpixel((100, 260))[3], 0)              # no panel behind the text
                band = im.crop((0, 300, 1080, 540)).getdata()
                self.assertTrue(any(a > 200 and r > 240 and g > 240 for r, g, b, a in band))      # white letters
                self.assertTrue(any(a > 200 and r < 120 and 40 < g < 80 for r, g, b, a in band))  # brown outline

    def test_captions_wrap_at_24_characters(self):
        self.assertEqual(tb.caption_lines('The crops: just sitting there.'), ['The crops: just', 'sitting there.'])
        self.assertEqual(tb.caption_lines('Except the pig.'), ['Except the pig.'])
        self.assertTrue(all(len(l) <= 24 for l in tb.caption_lines('The elves have tried to kidnap me 3x this week.')))

    def test_a_relative_path_is_written_where_the_script_runs(self):
        # Chrome resolves a relative --screenshot path from its own folder, not ours, so the default
        # out-trends/ work folder failed with "Chrome could not make text_01.png".
        with tempfile.TemporaryDirectory() as d:
            here = os.getcwd()
            os.chdir(d)
            try:
                Path('overlays').mkdir()
                tb.chrome_overlay('Except the pig.', False, Path('overlays') / 'text_01.png')
                self.assertTrue((Path(d) / 'overlays' / 'text_01.png').is_file())
            finally:
                os.chdir(here)


if __name__ == '__main__':
    unittest.main()
