import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import media  # noqa: E402


def touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'x')
    return path


class ParseLine(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(media.parse_line('- stock: dog on a beach'), ('stock', 'dog on a beach'))
        self.assertEqual(media.parse_line('- file: dogs/bella.jpg'), ('file', 'dogs/bella.jpg'))
        self.assertEqual(media.parse_line('1. photo: a.png'), ('file', 'a.png'))
        self.assertEqual(media.parse_line('- brand'), ('brand', ''))
        self.assertEqual(media.parse_line('- none'), ('brand', ''))
        self.assertEqual(media.parse_line('- Stock: cat'), ('stock', 'cat'))
        self.assertEqual(media.parse_line('- a kitten asleep'), ('guess', 'a kitten asleep'))
        self.assertEqual(media.parse_line('- ai: a farm at dawn'), ('ai', 'a farm at dawn'))


class FakeStock:
    def __init__(self, path=None, error=None):
        self.path, self.error, self.asked = path, error, []

    def find(self, query, scene=0):
        self.asked.append(query)
        if self.error:
            raise media.StockError(self.error)
        return media.Picked(self.path, 'pixabay', {'id': 1, 'query': query}) if self.path else None


class Choose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib = self.root / 'AdoptDontShop'
        self.files = [touch(self.lib / n) for n in ('a.jpg', 'b.mp4', 'c.png')]
        touch(self.lib / 'cats' / 'tom.jpg')
        touch(self.lib / 'notes.txt')
        touch(self.root / '.stock' / 'pixabay-photo-1.jpg')
        self.said = []

    def tearDown(self):
        self.tmp.cleanup()

    def choose(self, lines, scenes, stock=None, key='ADS-V01', brand='AdoptDontShop'):
        return media.choose(brand, key, lines, scenes, stock=stock, root=self.root, warn=self.said.append)

    def test_library_only_photos_and_clips_no_hidden(self):
        names = [p.relative_to(self.lib).as_posix() for p in media.files_in(self.lib)]
        self.assertEqual(names, ['a.jpg', 'b.mp4', 'c.png', 'cats/tom.jpg'])
        self.assertEqual(media.files_in(self.root / 'nowhere'), [])

    def test_no_lines_uses_library_without_repeats_and_is_stable(self):
        picks = self.choose([], 4)
        files = [p.path for p in picks]
        self.assertEqual(len(set(files)), 4)
        self.assertEqual(files, [p.path for p in self.choose([], 4)])
        self.assertTrue(all(p.source == 'library' for p in picks))

    def test_other_key_starts_elsewhere(self):
        starts = {self.choose([], 1, key=f'ADS-V{n:02d}')[0].path for n in range(12)}
        self.assertGreater(len(starts), 1)

    def test_file_and_folder_and_brand(self):
        picks = self.choose(['- file: c.png', '- cats', '- brand'], 3)
        self.assertEqual(picks[0].path.resolve(), (self.lib / 'c.png').resolve())      # Windows: RUNNER~1 vs runneradmin
        self.assertEqual(picks[1].path.resolve(), (self.lib / 'cats' / 'tom.jpg').resolve())
        self.assertIsNone(picks[2].path)
        self.assertIsNone(picks[2].kind)
        self.assertEqual(self.said, [])

    def test_missing_file_warns_and_falls_back(self):
        picks = self.choose(['- file: gone.jpg'], 1)
        self.assertEqual(picks[0].source, 'library')
        self.assertIn('no photo or clip "gone.jpg"', self.said[0])

    def test_no_escape_from_library(self):
        touch(self.root / 'secret.jpg')
        picks = self.choose(['- file: ../secret.jpg'], 1)
        self.assertNotEqual(picks[0].path.resolve(), (self.root / 'secret.jpg').resolve())

    def test_stock_without_key_warns(self):
        picks = self.choose(['- stock: puppy'], 1)
        self.assertEqual(picks[0].source, 'library')
        self.assertIn('PIXABAY_API_KEY', self.said[0])

    def test_stock_used_and_guess_goes_to_stock(self):
        stock = FakeStock(self.root / '.stock' / 'pixabay-photo-1.jpg')
        picks = self.choose(['- stock: puppy', '- a cat asleep'], 2, stock=stock)
        self.assertEqual([p.source for p in picks], ['pixabay', 'pixabay'])
        self.assertEqual(stock.asked, ['puppy', 'a cat asleep'])

    def test_stock_failure_and_no_result_fall_back(self):
        picks = self.choose(['- stock: puppy'], 1, stock=FakeStock(error='HTTP 429'))
        self.assertEqual(picks[0].source, 'library')
        self.assertIn('HTTP 429', self.said[-1])
        picks = self.choose(['- stock: puppy'], 1, stock=FakeStock())
        self.assertIn('no stock result', self.said[-1])

    def test_no_library_gives_brand_background(self):
        picks = self.choose([], 2, brand='CreatrGrid')
        self.assertEqual([p.kind for p in picks], [None, None])

    def test_record(self):
        p = media.Picked(self.lib / 'a.jpg', 'library')
        self.assertEqual(p.record(self.root), {'source': 'library', 'file': 'AdoptDontShop/a.jpg'})
        self.assertEqual(media.Picked().record(self.root), {'source': 'brand'})


class PixabayTests(unittest.TestCase):
    def test_an_animal_in_the_query_must_be_in_the_tags(self):
        cow = {'id': 1, 'duration': 9, 'tags': 'cow, highland, animal',
               'videos': {'large': {'url': 'https://cdn/cow.mp4', 'width': 1920, 'height': 1080}}}
        puppy = {'id': 7, 'tags': 'puppies, pet', 'largeImageURL': 'https://cdn/pup.jpg'}
        px = media.Pixabay('K', self.cache, self.get_for([cow], [puppy]))
        got = px.find('shy dog in a kennel')
        self.assertEqual((got.kind, got.credit['id']), ('image', 7))        # not the cow clip
        self.assertIsNone(media.Pixabay('K', self.cache, self.get_for([cow], [])).find('lonely dog'))
        self.assertFalse(media.fits_query('dog and cat', {'tags': 'dog, cat, donkey, chicken'}))
        self.assertFalse(media.fits_query('shy dog', {'tags': 'dog, cartoon, animation'}))
        self.assertFalse(media.fits_query('shy dog', {'tags': 'dog, green screen'}))
        self.assertFalse(media.fits_query('big dog sleeping', {'tags': 'cat, dog, sleeping'}))
        self.assertTrue(media.fits_query('big dog sleeping', {'tags': 'dog, sleeping, pet'}))
        self.assertFalse(media.fits_query('cat drinking water', {'tags': 'cat, lion, water'}))
        self.assertEqual(media.animals_in('greyhound sleeping on a sofa'), {'dog'})
        self.assertEqual(media.animals_in('dog and cat on a sofa'), {'dog', 'cat'})
        self.assertEqual(media.animals_in('laptop code at night'), set())

    def test_parallel_builds_can_download_the_same_file(self):
        from concurrent.futures import ThreadPoolExecutor
        px = media.Pixabay('K', self.cache, lambda url, timeout=60: b'x' * 1000)
        with ThreadPoolExecutor(8) as pool:
            paths = list(pool.map(lambda _: px._download('https://example.test/a.mp4', 'a.mp4'), range(16)))
        self.assertEqual({p.name for p in paths}, {'a.mp4'})
        self.assertEqual([p.name for p in self.cache.iterdir()], ['a.mp4'])      # no .part left behind

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / '.stock'
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def get_for(self, videos, photos):
        def get(url, timeout=60):
            self.calls.append(url)
            if url.startswith(media.Pixabay.API + 'videos/'):
                return json.dumps({'hits': videos}).encode()
            if url.startswith(media.Pixabay.API):
                return json.dumps({'hits': photos}).encode()
            return b'file:' + url.encode()
        return get

    def test_prefers_a_long_enough_clip_and_caches(self):
        videos = [{'id': 1, 'duration': 2, 'tags': 'dog, pet', 'videos': {'large': {'url': 'https://cdn/v1.mp4', 'width': 1920, 'height': 1080}}},
                  {'id': 2, 'duration': 9, 'tags': 'dog, pet', 'pageURL': 'https://pixabay.com/videos/2', 'user': 'ann',
                   'videos': {'large': {'url': 'https://cdn/v2-large.mp4', 'width': 3840, 'height': 2160},
                              'medium': {'url': 'https://cdn/v2-medium.mp4', 'width': 1920, 'height': 1080},
                              'small': {'url': 'https://cdn/v2-small.mp4', 'width': 1280, 'height': 720}}}]
        px = media.Pixabay('SECRET', self.cache, self.get_for(videos, []))
        got = px.find('dog')
        self.assertEqual(got.kind, 'video')
        self.assertEqual(got.path.read_bytes(), b'file:https://cdn/v2-medium.mp4')
        self.assertEqual(got.credit['page'], 'https://pixabay.com/videos/2')
        self.assertIn('Pixabay Content License', got.credit['licence'])
        n = len(self.calls)
        again = media.Pixabay('SECRET', self.cache, self.get_for([], []))
        self.assertEqual(again.find('dog').path, got.path)
        self.assertEqual(len(self.calls), n)          # served from the cache
        self.assertFalse(any('SECRET' in p.read_text(errors='ignore') for p in self.cache.glob('*.json')))

    def test_falls_back_to_photo_and_skips_used(self):
        photos = [{'id': 7, 'tags': 'cat', 'largeImageURL': 'https://cdn/p7.jpg'}, {'id': 8, 'tags': 'cat, kitten', 'largeImageURL': 'https://cdn/p8.jpg'}]
        px = media.Pixabay('K', self.cache, self.get_for([], photos))
        a, b = px.find('cat'), px.find('cat')
        self.assertEqual((a.kind, b.kind), ('image', 'image'))
        self.assertNotEqual(a.path, b.path)
        self.assertIsNone(px.find('cat'))

    def test_error_hides_key(self):
        def get(url, timeout=60):
            raise media.StockError('HTTP 400 for ' + url)
        px = media.Pixabay('SECRET', self.cache, get)
        with self.assertRaises(media.StockError) as e:
            px.find('x')
        self.assertNotIn('SECRET', str(e.exception))

    def test_from_env(self):
        self.assertIsNone(media.Pixabay.from_env(self.tmp.name, env={}))
        self.assertIsNotNone(media.Pixabay.from_env(self.tmp.name, env={'PIXABAY_API_KEY': 'k'}))


if __name__ == '__main__':
    unittest.main()
