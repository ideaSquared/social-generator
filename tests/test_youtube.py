import csv, io, json, sys, tempfile, unittest
from contextlib import redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'checks'))
import captions, claims_check, package, publisher_push  # noqa: E402

SCRIPT = 'Hook: Buying a puppy?\nBeats:\n- See the mother\nClose: Walk away.\n\nCaption: General words.\nhttps://ideasquared.co.uk\n\n#A #B #C #D'
BLOCK = '\n\nCaption for YouTube:\nTitle: Red flags: puppy farms\nTags: puppy farm, lucys law, , puppy farm\n'


def row(content, fmt='Text-on-screen video'):
    return {'Asset ID': 'ADS-V01', 'Brand': 'AdoptDontShop', 'Format': fmt, 'Title': 'Red flags', 'Content': content,
            'Platform': 'TikTok', 'Also post to': 'Instagram, YouTube', 'Week / day': 'Week 1 · Fri'}


class Parts(unittest.TestCase):
    def test_title_tags_and_the_general_caption_as_description(self):
        caps = captions.captions_in(SCRIPT + BLOCK, False)
        self.assertEqual(captions.youtube_parts(caps), ('Red flags: puppy farms', ['puppy farm', 'lucys law'], ''))
        self.assertEqual(captions.caption_for('YouTube', caps), ('General words.\nhttps://ideasquared.co.uk\n\n#A #B #C\n', []))
        self.assertNotIn('Title:', captions.caption_for('TikTok', caps)[0])

    def test_its_own_description_is_used_without_the_title_and_tags(self):
        caps = captions.captions_in(SCRIPT + BLOCK + 'For YouTube only.\nTags: are talked about here', False)
        self.assertEqual(captions.caption_for('YouTube', caps)[0], 'For YouTube only.\nTags: are talked about here\n')

    def test_limits(self):
        self.assertEqual(captions.youtube_problems('t' * 100, ['a' * 100] * 4 + ['b' * 96]), [])          # 496 and 4 commas
        self.assertEqual(len(captions.youtube_problems('t' * 101, ['a' * 100] * 4 + ['b' * 97])), 2)
        self.assertEqual(len(captions.youtube_problems('t', ['a' * 100] * 4 + ['b ' + 'b' * 94])), 1)     # a space adds two quotes
        self.assertEqual(len(captions.youtube_problems('', [])), 2)
        self.assertEqual(len(captions.youtube_problems('a < b', ['x'])), 1)


class Flow(unittest.TestCase):
    def rules(self, r):
        return [x for x in claims_check.check_row(r, set()) if x[1] == 'youtube']

    def test_claims_check_warns_only_when_something_is_missing(self):
        self.assertEqual(self.rules(row(SCRIPT + BLOCK)), [])
        self.assertEqual(len(self.rules(row(SCRIPT))), 2)
        self.assertEqual(len(self.rules(row(SCRIPT + BLOCK, 'Text card'))), 1)
        self.assertEqual(self.rules(dict(row(SCRIPT), **{'Also post to': 'Instagram'})), [])

    def test_packaged_and_sent(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp); (out / 'v').mkdir()
            (out / 'v' / 'video.mp4').write_bytes(b'mp4')
            (out / 'manifest.json').write_text(json.dumps([{'asset': 'ADS-V01', 'brand': 'AdoptDontShop', 'title': 'x', 'folder': 'v',
                                                            'frames': 1, 'video': True, 'text': ['A'], 'footnote': ''}]))
            r = row(SCRIPT + BLOCK)
            with open(out / 's.csv', 'w', newline='', encoding='utf-8') as f:
                w = csv.DictWriter(f, list(r)); w.writeheader(); w.writerow(r)
            err = io.StringIO()
            with redirect_stderr(err):
                written, skipped, _ = package.run(out, out / 's.csv')
            self.assertEqual((written, skipped, err.getvalue()), (3, 0, ''))
            folder = out / 'posts' / 'AdoptDontShop' / 'YouTube' / 'ADS-V01'
            self.assertEqual((folder / 'ADS-V01_YouTube_title.txt').read_text(encoding='utf-8'), 'Red flags: puppy farms\n')
            self.assertEqual((folder / 'ADS-V01_YouTube_tags.txt').read_text(encoding='utf-8'), 'puppy farm, lucys law\n')
            self.assertTrue((folder / 'ADS-V01_YouTube.mp4').is_file())
            (post,), _ = publisher_push.build_posts([r], out)
            sent = {v['platform']: v for v in post.body['variants']}
            self.assertEqual(sent['YouTube']['youtube'], {'title': 'Red flags: puppy farms', 'tags': ['puppy farm', 'lucys law'],
                                                          'madeForKids': False, 'categoryId': '15'})
            self.assertTrue(all('youtube' not in v for p, v in sent.items() if p != 'YouTube'))        # the app refuses it on any other
            self.assertFalse(any('YouTube' in n for n in post.notes))

            # A draft with no YouTube block still answers "made for kids", or nobody can approve it (ADS-V68)
            (post,), _ = publisher_push.build_posts([dict(row(SCRIPT), Title='Cats < dogs')], out)
            sent = {v['platform']: v for v in post.body['variants']}
            self.assertEqual(sent['YouTube']['youtube'], {'title': 'Cats dogs', 'tags': ['A', 'B', 'C', 'D'], 'madeForKids': False, 'categoryId': '15'})
            (post,), _ = publisher_push.build_posts([dict(row(SCRIPT.split('#')[0]), Title='x' * 120)], out)
            sent = {v['platform']: v for v in post.body['variants']}
            self.assertEqual((sent['YouTube']['youtube']['title'], sent['YouTube']['youtube']['tags']), ('x' * 100, []))

            too_long = dict(r, Content=SCRIPT + '\n\nCaption for YouTube:\nTitle: ' + 't' * 101 + '\nTags: a, b\nWords.')
            (post,), _ = publisher_push.build_posts([too_long], out)
            sent = {v['platform']: v for v in post.body['variants']}
            self.assertNotIn('youtube', sent['YouTube'])
            self.assertTrue(any('made for kids' in n and 'over the 100 limit' in n for n in post.notes))

    def test_only_videos_go_to_youtube(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = row('Just words.', 'Text post')
            with open(Path(tmp) / 's.csv', 'w', newline='', encoding='utf-8') as f:
                w = csv.DictWriter(f, list(r)); w.writeheader(); w.writerow(r)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(package.run(tmp, Path(tmp) / 's.csv')[:2], (2, 1))


if __name__ == '__main__':
    unittest.main()
