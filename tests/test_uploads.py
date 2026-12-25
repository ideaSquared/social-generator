import io, json, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publisher_push, uploads  # noqa: E402


def variant(platform, status, published=None, scheduled=None, planned=None):
    return {'platform': platform, 'status': status, 'publishedAt': published, 'scheduledAt': scheduled, 'plannedAt': planned}


class App:
    """The app's list, two pages long."""
    def __init__(self, variants, down=False):
        self.variants, self.down, self.calls = variants, down, []

    def _call(self, method, path):
        self.calls.append((method, path))
        if self.down:
            raise publisher_push.Unreachable('x')
        if 'cursor' not in path:
            return {'posts': [], 'nextCursor': 'a b'}
        return {'posts': [{'key': 'ADS-V01', 'title': 'Red flags <b>', 'variants': self.variants}], 'nextCursor': None}


class Uploads(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.out = Path(self.tmp.name) / 'out'
        for platform in ('TikTok', 'Instagram', 'YouTube'):
            d = self.source(platform); d.mkdir(parents=True)
            (d / f'ADS-V01_{platform}.mp4').write_bytes(b'mp4')
            (d / f'ADS-V01_{platform}_caption.txt').write_text('Words', encoding='utf-8')
        self.note('By: 2020-01-02\nCheck <this>.')

    def tearDown(self):
        self.tmp.cleanup()

    def source(self, platform):
        return self.out / 'archive/sent' / 'batch' / 'posts' / 'AdoptDontShop' / platform / 'ADS-V01'

    def note(self, text):
        (self.source('YouTube') / 'ADS-V01_YouTube_note.txt').write_text(text, encoding='utf-8')

    def run_it(self, *variants, down=False):
        app = App(list(variants), down)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            code = uploads.main(self.out, {}, app)
        self.assertTrue(all(m == 'GET' for m, _ in app.calls))
        return code, err.getvalue()

    def where(self, root):
        return sorted(d.relative_to(self.out / root).as_posix() for d in (self.out / root).rglob('*') if d.is_dir() and '_' in d.name)

    def test_posted_scheduled_and_unknown_go_to_the_right_place(self):
        self.run_it(variant('tiktok', 'published', '2020-01-01T00:00:00Z'), variant('instagram', 'scheduled', scheduled='2099-01-01T00:00:00Z'))
        self.assertEqual(self.where('3-uploaded'), ['TikTok/AdoptDontShop/ADS-V01_TikTok'])
        self.assertEqual(self.where('2-manual'), ['YouTube/AdoptDontShop/ADS-V01_YouTube'])
        page = (self.out / 'index.html').read_text(encoding='utf-8')
        for text in ('Red flags &lt;b&gt;', 'Check &lt;this&gt;.', 'Too late: was for 2 Jan 2020', 'Instagram: scheduled 1 Jan 2099', 'TikTok: uploaded 1 Jan 2020'):
            self.assertIn(text, page)

    def test_a_youtube_title_names_the_other_cards(self):
        (self.source('YouTube') / 'ADS-V01_YouTube_title.txt').write_text('New to the app', encoding='utf-8')
        app = App([]); app._call = lambda method, path: {'posts': [], 'nextCursor': None}
        with redirect_stdout(io.StringIO()):
            uploads.main(self.out, {}, app)
        self.assertEqual((self.out / 'index.html').read_text(encoding='utf-8').count('<h3>New to the app</h3>'), 3)

    def test_the_app_can_hand_a_video_back(self):
        self.run_it(variant('tiktok', 'ready_to_post'), variant('instagram', 'published', '2099-01-01T00:00:00Z'))
        self.assertEqual(self.where('2-manual'), ['TikTok/AdoptDontShop/ADS-V01_TikTok', 'YouTube/AdoptDontShop/ADS-V01_YouTube'])
        self.assertEqual(self.where('3-uploaded'), [])          # scheduled on Instagram itself, for later

    def test_what_the_app_cannot_post_is_there_from_the_start_with_its_day(self):
        self.note('Check it.')
        self.run_it(variant('tiktok', 'draft', planned='2099-01-02T18:00:00Z'), variant('instagram', 'draft', planned='2099-01-03T12:00:00Z'))
        self.assertEqual(self.where('2-manual'), ['TikTok/AdoptDontShop/ADS-V01_TikTok', 'YouTube/AdoptDontShop/ADS-V01_YouTube'])
        page = (self.out / 'index.html').read_text(encoding='utf-8')
        self.assertIn('Wait until 2 Jan 2099', page)            # TikTok's own day
        self.assertIn('Wait until 3 Jan 2099', page)            # YouTube is not in the app, so the video's day
        self.run_it(variant('tiktok', 'published', '2099-01-02T18:00:00Z'))
        self.assertEqual(self.where('2-manual'), ['Instagram/AdoptDontShop/ADS-V01_Instagram', 'YouTube/AdoptDontShop/ADS-V01_YouTube'])     # scheduled on TikTok itself

    def test_a_linkedin_post_waiting_for_approval_is_the_apps_to_post(self):
        now = '2026-01-01T00:00:00Z'
        found = uploads.statuses([{'key': 'ADS-V01', 'variants': [variant('linkedin', 'draft'), variant('tiktok', 'draft')]}], now)
        self.assertEqual((found['ADS-V01', 'LinkedIn'][0], found['ADS-V01', 'TikTok'][0]), ('waiting', 'by hand'))

    def test_a_dragged_folder_stays_uploaded_wherever_it_lands(self):
        self.run_it()
        (self.out / '2-manual/YouTube/AdoptDontShop/ADS-V01_YouTube').rename(self.out / '3-uploaded/ADS-V01_YouTube')
        for _ in range(2):
            self.run_it()
            self.assertEqual(self.where('3-uploaded'), ['YouTube/AdoptDontShop/ADS-V01_YouTube'])
            self.assertEqual(self.where('2-manual'), ['Instagram/AdoptDontShop/ADS-V01_Instagram', 'TikTok/AdoptDontShop/ADS-V01_TikTok'])

    def test_words_you_edit_are_kept_and_a_new_video_is_picked_up(self):
        self.run_it()
        d = self.out / '2-manual/YouTube/AdoptDontShop/ADS-V01_YouTube'
        words = d / 'ADS-V01_YouTube.txt'
        mine = words.read_text(encoding='utf-8').replace('Words', 'Mine\n\nand more')
        words.write_text(mine, encoding='utf-8')
        video = self.source('YouTube') / 'ADS-V01_YouTube.mp4'
        video.unlink(); video.write_bytes(b'new')
        self.run_it()
        self.assertEqual((d / 'ADS-V01_YouTube.mp4').read_bytes(), b'new')
        self.assertEqual(words.read_text(encoding='utf-8'), mine)
        self.assertIn('<pre>Mine\n\nand more</pre>', (self.out / 'index.html').read_text(encoding='utf-8'))

    def test_all_the_words_are_in_one_text_file(self):
        for what, words in (('title', 'A title'), ('tags', 'one, two'), ('category', 'Gaming'), ('alt', 'A dog')):
            (self.source('YouTube') / f'ADS-V01_YouTube_{what}.txt').write_text(words + '\n', encoding='utf-8')
        self.run_it()
        d = self.out / '2-manual/YouTube/AdoptDontShop/ADS-V01_YouTube'
        self.assertEqual([f.name for f in d.glob('*.txt')], ['ADS-V01_YouTube.txt'])
        self.assertEqual((d / 'ADS-V01_YouTube.txt').read_text(encoding='utf-8'),
                         '=== CHECK FIRST ===\nBy: 2020-01-02\nCheck <this>.\n\n=== TITLE ===\nA title\n\n=== DESCRIPTION ===\nWords\n\n'
                         '=== TAGS ===\none, two\n\n=== CATEGORY ===\nGaming\n\n=== ALT TEXT ===\nA dog\n')
        self.assertIn('=== CAPTION ===\nWords', (self.out / '2-manual/TikTok/AdoptDontShop/ADS-V01_TikTok/ADS-V01_TikTok.txt').read_text(encoding='utf-8'))

    def test_separate_files_from_before_are_merged_with_your_edits(self):
        for d in (self.out / '2-manual/YouTube/AdoptDontShop/ADS-V01_YouTube', self.out / '3-uploaded/X/AdoptDontShop/OLD-1_X'):     # the second has no source
            d.mkdir(parents=True)
            (d / f'{d.name}_caption.txt').write_text('Edited', encoding='utf-8')
            (d / 'my own.txt').write_text('Keep', encoding='utf-8')
        self.run_it()
        for d, heading in ((self.out / '2-manual/YouTube/AdoptDontShop/ADS-V01_YouTube', 'DESCRIPTION'), (self.out / '3-uploaded/X/AdoptDontShop/OLD-1_X', 'CAPTION')):
            self.assertEqual(sorted(f.name for f in d.glob('*.txt')), sorted([f'{d.name}.txt', 'my own.txt']))
            self.assertIn(f'=== {heading} ===\nEdited\n', (d / f'{d.name}.txt').read_text(encoding='utf-8'))

    def test_once_the_app_has_it_there_is_nothing_to_do_by_hand(self):
        self.run_it()
        self.run_it(variant('youtube', 'scheduled', scheduled='2099-01-01T00:00:00Z'))
        self.assertNotIn('YouTube/AdoptDontShop/ADS-V01_YouTube', self.where('2-manual'))
        self.assertTrue((self.source('YouTube') / 'ADS-V01_YouTube.mp4').is_file())     # the original is never touched

    def test_without_the_app(self):
        code, err = self.run_it(down=True)
        self.assertEqual(code, 1)                               # it never guesses that everything needs uploading
        self.assertFalse((self.out / '2-manual').exists())
        self.run_it(variant('tiktok', 'published', '2020-01-01T00:00:00Z'))
        code, err = self.run_it(down=True)
        self.assertEqual((code, self.where('3-uploaded')), (0, ['TikTok/AdoptDontShop/ADS-V01_TikTok']))
        self.assertIn('warning', err)


if __name__ == '__main__':
    unittest.main()
