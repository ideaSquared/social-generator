import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import filing  # noqa: E402


class Filing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name).resolve(); self.out = self.root / 'out'
        self.sent = self.out / 'archive/sent'

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text='x'):
        f = self.root / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text if isinstance(text, str) else json.dumps(text), encoding='utf-8')
        return f

    def video(self, name='game', edit=None):
        for x in ('video.mp4', 'parts/a.mp4', 'clips/b.mp4'):
            self.write(f'out/1-review/{name}/{x}')
        if edit:
            self.write(f'out/1-review/{name}/edit.json', edit)
        return self.out / '1-review' / name

    def test_filed_with_its_voice_and_nothing_else_touched(self):
        other = self.write('elsewhere/voice.wav').parent
        self.write('out/4-voiceover-needed/9-game/VO-1.wav', 'me'); (self.out / '4-voiceover-needed/9-game/two').mkdir()
        readme = self.write('out/4-voiceover-needed/README.md', '| 9-game | a |\n| 10-game | b |\n')
        folder = self.video(edit=dict(voice=['../../4-voiceover-needed/9-game', '../../4-voiceover-needed/9-game/two', str(other)], beats=[dict(say=['me 1 hi'])]))
        to = filing.file_away(folder, self.out, '2026-01-02', 'tall', 41)
        self.assertEqual((to / 'voice/9-game/VO-1.wav').read_text(), 'me')
        self.assertTrue((other / 'voice.wav').exists() and (to / 'video.mp4').exists() and (to / 'clips/b.mp4').exists())
        self.assertFalse((to / 'parts').exists() or (self.out / '4-voiceover-needed/9-game').exists() or folder.exists())
        self.assertEqual(readme.read_text(encoding='utf-8'), '| 10-game | b |\n')
        self.assertEqual(filing.load(to / 'edit.json')['voice'], ['voice/9-game', 'voice/9-game/two', other.as_posix()])
        self.assertIn('2026-01-02,game,tall,41,me 1 hi', (self.sent / 'results.csv').read_text(encoding='utf-8'))

    def test_nothing_is_deleted_before_it_is_live(self):
        to = filing.file_away(self.video(), self.out, '2999-01-31', clips=True)
        self.assertEqual(filing.clear(self.out, '2999-01-30'), []); self.assertTrue((to / 'parts/a.mp4').exists())
        self.assertEqual({d.name for d in filing.clear(self.out, '2999-01-31')}, {'parts', 'clips'})
        self.assertEqual([f.name for f in to.iterdir() if f.name != 'filed.json'], ['video.mp4'])
        self.assertEqual(filing.clear(self.out, '2999-02-01'), [])

    def test_only_folders_a_build_makes_can_be_deleted(self):
        to = filing.file_away(self.video(), self.out, '2026-01-02'); kept = self.write('out/archive/sent/other/a.txt')
        filing.save(to / 'filed.json', {'live': '2026-01-02', 'clear': ['../other', 'voice', '']}); self.write('out/archive/sent/game/voice/me.wav')
        self.assertEqual(filing.clear(self.out), []); self.assertTrue(kept.exists() and (to / 'voice/me.wav').exists())

    def test_a_name_in_use_a_second_time_and_a_bad_day_move_nothing(self):
        self.write('out/archive/sent/game/video.mp4', 'old'); folder = self.video()
        with self.assertRaises(FileExistsError): filing.file_away(folder, self.out, '2026-01-02')
        with self.assertRaises(ValueError): filing.file_away(folder, self.out, '')
        self.assertTrue((folder / 'parts/a.mp4').exists()); self.assertEqual((self.sent / 'game/video.mp4').read_text(), 'old'); self.assertFalse((self.sent / 'results.csv').exists())

    def test_one_the_app_was_sent_is_filed_where_it_is(self):
        self.write('out/archive/sent/devlog/parts/a.mp4'); to = filing.file_away(self.sent / 'devlog', self.out, '2026-01-02')
        self.assertEqual(to, self.sent / 'devlog'); self.assertFalse((to / 'parts').exists())
        with self.assertRaises(FileExistsError): filing.file_away(to, self.out, '2026-01-02')

    def test_the_old_results_are_carried_on(self):
        self.write('out/archive/sent/gaming-results.csv', 'posted,video\n2025-12-27,rob\n'); filing.file_away(self.video(), self.out, '2026-01-02', opens='A title')
        said = (self.sent / 'results.csv').read_text(encoding='utf-8')
        self.assertTrue(said.startswith('posted,video\n2025-12-27,rob\n2026-01-02,game,,,A title')); self.assertFalse((self.sent / 'gaming-results.csv').exists())

    def test_a_recording_goes_in_its_games_folder_when_nothing_in_review_needs_it(self):
        rec = self.write('raw/a.mkv', 'r'); (self.root / 'raw/Game/work/a').mkdir(parents=True); E = dict(recording=rec.as_posix(), work=(self.root / 'raw/Game/work/a').as_posix())
        for x in ('1-review/b', 'archive/sent/a'): self.write(f'out/{x}/edit.json', E)
        self.assertIsNone(filing.shelve(E, self.out)); (self.out / '1-review/b/edit.json').unlink()
        to = filing.shelve(E, self.out); self.assertEqual(to, self.root / 'raw/Game/a.mkv'); self.assertEqual(to.read_text(), 'r')
        self.assertEqual(filing.load(self.sent / 'a/edit.json')['recording'], to.as_posix())

    def test_a_recording_in_its_games_folder_stays_there(self):
        rec = self.write('raw/Game/a.mkv')
        for work in ('raw/Game/work/a', 'raw/Game/work', 'raw/Game/2026-01-01-work/a', 'raw/Game/2026-01-01-work'):
            (self.root / work).mkdir(parents=True, exist_ok=True)
            self.assertIsNone(filing.shelve(dict(recording=rec.as_posix(), work=(self.root / work).as_posix()), self.out), work); self.assertTrue(rec.exists())

    def test_without_ffprobe_it_is_still_filed(self):
        with mock.patch('subprocess.run', side_effect=FileNotFoundError):
            to, recording = filing.finish(self.video(), self.out, '2026-01-02', self.out / '1-review/game/video.mp4', 'Title')
        self.assertTrue((to / 'video.mp4').exists()); self.assertIsNone(recording)


if __name__ == '__main__':
    unittest.main()
