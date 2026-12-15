"""Tests for publisher_push.py: rows to posts, what is sent, and every answer the app can give. No network: a fake app
runs on 127.0.0.1 and the real urllib code talks to it."""
import contextlib, csv, hashlib, io, json, math, os, sys, tempfile, threading, unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
import automate, publisher_push as pp, week
from captions import caption_for, captions_in

KEY = 'sp_import_SECRETSECRETSECRETSECRETSECRETSECRETSECRET'
HEAD = ['Week / day', 'Brand', 'Campaign', 'Platform', 'Also post to', 'Format', 'Asset ID', 'Pillar', 'Title', 'Content',
        'Check before posting', 'Link', 'Scheduled for']
CARD = ['Week 3 · Tue', 'ideaSquared', 'Spring launch', 'LinkedIn', 'Instagram', 'Stat card', 'ISQ-S01', 'Education', 'Three tips',
        'Caption: Plan the week.\nRead more at ideasquared.co.uk\n\n#a #b #c #d #e #f #g', 'Check the link opens.', 'https://ideasquared.co.uk/tips', '']
CAROUSEL = ['Week 3 · Wed', 'ideaSquared', '', 'LinkedIn', '', 'Graphic / carousel', 'ISQ-C01', 'Studio', 'A carousel',
            'Slides:\n1. One: two\n\nCaption: A carousel caption.', '', '', '']
VIDEO = ['Week 4 · Sun', 'CreatrGrid', '', 'TikTok', 'Instagram', 'Text-on-screen video', 'CG-V01', 'Demo', 'A video',
         'Hook: hi\n\nCaption: Watch this.', '', '', '']
TEXT = ['', 'AdoptDontShop', 'Seasonal', 'Facebook', '', 'Text post', 'ADS-T01', 'Care', 'Christmas pets', 'Be kind this Christmas.',
        'Post with the image christmas.png.', '', '24/12/2026']
CAROUSEL_IG = ['Week 3 · Wed', 'ideaSquared', '', 'LinkedIn', 'Instagram, Facebook', 'Graphic / carousel', 'ISQ-C01', 'Studio', 'A carousel',
               'Slides:\n1. One: two\n\nCaption: A carousel caption.', '', '', '']
WHO = {'organisation': {'name': 'Example'}, 'workspaces': [
    {'id': 'w1', 'name': 'Studio', 'timezone': 'Europe/London', 'scheduleSettingsSaved': True, 'brands': [
        {'id': 'b1', 'name': 'ideaSquared', 'accounts': [
            {'platform': 'instagram', 'platformLabel': 'Instagram', 'name': 'isq', 'displayName': '@isq'},
            {'platform': 'linkedin', 'platformLabel': 'LinkedIn', 'name': 'ISQ Page', 'displayName': 'ISQ Page'}]},
        {'id': 'b2', 'name': 'CreatrGrid', 'accounts': [
            {'platform': 'tiktok', 'platformLabel': 'TikTok', 'name': 'one', 'displayName': '@one'},
            {'platform': 'tiktok', 'platformLabel': 'TikTok', 'name': 'two', 'displayName': '@two'}]}]},
    {'id': 'w2', 'name': 'Adopt', 'timezone': 'Europe/London', 'scheduleSettingsSaved': False, 'brands': [
        {'id': 'b3', 'name': 'AdoptDontShop', 'accounts': [
            {'platform': 'facebook', 'platformLabel': 'Facebook', 'name': 'Adopt Page', 'displayName': 'Adopt Page'}]}]}]}


class FakeApp:
    """Scripted answers first (`force`), then a small honest imitation of the import API."""
    def __init__(self):
        self.requests, self.forced, self.posts, self.who = [], [], {}, WHO
        self.part_size, self.videos, self.uploads, self.video_warnings, self.fast_start = 1000, {}, {}, [], True
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), self._handler())
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def close(self): self.server.shutdown(); self.server.server_close()

    def force(self, method, prefix, status, body=None, headers=None, times=1, drop=False, filename=None):
        self.forced.append([method, prefix, status, body or {}, headers or {}, times, drop, filename])

    def of(self, method, prefix=''): return [r for r in self.requests if r['method'] == method and r['path'].startswith(prefix)]

    def answer(self, method, path, headers, body):
        for f in self.forced:
            if f[0] == method and path.startswith(f[1]) and f[5] > 0 and (f[7] is None or headers.get('X-Filename') == f[7]):
                f[5] -= 1
                return (None if f[6] else (f[2], f[4], f[3]))
        if path == '/api/v1/import/whoami': return 200, {}, self.who
        if path.startswith('/api/v1/import/media/video'):
            return self.video(method, path, headers, body)
        if path.startswith('/api/v1/import/media'):
            return 201, {}, {'mediaAssetId': 'media-' + hashlib.sha256(body).hexdigest()[:8], 'reused': False}
        if path.startswith('/api/v1/import/posts/') and method == 'PUT':
            key, data = path.rsplit('/', 1)[1], json.loads(body)
            mark = hashlib.sha256(body).hexdigest()
            old = self.posts.get(key)
            outcome = 'created' if old is None else 'unchanged' if old == mark else 'updated'
            self.posts[key] = mark
            return (201 if outcome == 'created' else 200), {}, {
                'outcome': outcome, 'key': key, 'webPath': f'/workspaces/w1/posts/{key}', 'message': f'{outcome.title()}.',
                'variants': [{'platform': v['platform'].lower(), 'status': 'imported', 'skipReason': None, 'warnings': []} for v in data['variants']],
                'warnings': []}
        return 404, {}, {'error': {'code': 'not_found', 'message': 'No such route.'}}

    def video(self, method, path, headers, body):
        """An imitation of IMPORT-API.md section 12: start, parts, status, complete, cancel, with a small part size."""
        rest = path.split('?')[0][len('/api/v1/import/media/video'):].strip('/').split('/')
        gone = (404, {}, error(404, 'not_found', 'No such upload.'))
        def view(uid, up):
            return {'uploadId': uid, 'state': up['state'], 'fileSize': up['size'], 'partSize': self.part_size,
                    'totalParts': up['total'], 'parts': [{'partNumber': n, 'size': len(b)} for n, b in sorted(up['parts'].items())],
                    'mediaAssetId': up.get('asset'), 'reused': False}
        if rest == ['start'] and method == 'POST':
            d = json.loads(body)
            if not d.get('sha256'): return 400, {}, error(400, 'validation_failed', 'sha256 is required.')
            if d['sha256'] in self.videos:
                return 200, {}, {'uploadId': None, 'state': 'completed', 'fileSize': d['fileSize'], 'mediaAssetId': self.videos[d['sha256']],
                                 'reused': True, 'warnings': list(self.video_warnings), 'fastStart': self.fast_start}
            uid = f'up-{len(self.uploads) + 1}'
            self.uploads[uid] = {'size': d['fileSize'], 'sha': d['sha256'], 'total': math.ceil(d['fileSize'] / self.part_size),
                                 'parts': {}, 'state': 'uploading', 'start': d}
            return 201, {}, view(uid, self.uploads[uid])
        up = self.uploads.get(rest[0]) if rest and rest[0] != 'start' else None
        if up is None: return gone
        if len(rest) == 1 and method == 'GET': return 200, {}, view(rest[0], up)
        if len(rest) == 1 and method == 'DELETE': del self.uploads[rest[0]]; return 200, {}, {}
        if len(rest) == 3 and rest[1] == 'parts' and method == 'PUT':
            n = int(rest[2])
            want = self.part_size if n < up['total'] else up['size'] - self.part_size * (up['total'] - 1)
            if not 1 <= n <= up['total'] or len(body) != want: return 400, {}, error(400, 'validation_failed', 'That part has the wrong length.')
            up['parts'][n] = body
            return 200, {}, {'partNumber': n, 'size': len(body)}
        if len(rest) == 2 and rest[1] == 'complete' and method == 'POST':
            missing = [n for n in range(1, up['total'] + 1) if n not in up['parts']]
            if missing: return 409, {}, error(409, 'conflict', f'Parts missing: {missing}.')
            whole = b''.join(up['parts'][n] for n in sorted(up['parts']))
            if hashlib.sha256(whole).hexdigest() != up['sha']: return 422, {}, error(422, 'validation_failed', 'The SHA-256 does not match.')
            up['state'], up['asset'], up['whole'] = 'completed', 'video-' + up['sha'][:8], whole
            self.videos[up['sha']] = up['asset']
            return 201, {}, {'mediaAssetId': up['asset'], 'fileSize': up['size'], 'fastStart': self.fast_start,
                             'warnings': list(self.video_warnings), 'coverMediaAssetId': None, 'reused': False}
        return 404, {}, error(404, 'not_found', 'No such route.')

    def _handler(app):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def serve(self, method):
                n = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(n) if n else b''
                app.requests.append({'method': method, 'path': self.path, 'headers': {k.lower(): v for k, v in self.headers.items()}, 'body': body})
                got = app.answer(method, self.path, self.headers, body)
                if got is None:
                    self.connection.close(); return
                status, headers, obj = got
                raw = json.dumps(obj).encode()
                self.send_response(status)
                for k, v in headers.items(): self.send_header(k, v)
                self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(raw)))
                self.end_headers(); self.wfile.write(raw)
            do_GET = lambda self: self.serve('GET')
            do_PUT = lambda self: self.serve('PUT')
            do_POST = lambda self: self.serve('POST')
            do_DELETE = lambda self: self.serve('DELETE')
        return H


def error(status, code, message, fields=None):
    return {'error': dict(code=code, message=message, **({'fields': fields} if fields else {}))}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name); self.out = self.dir / 'out'; self.csv = self.dir / 'posts.csv'
        self.app = FakeApp(); self.addCleanup(self.app.close)
        self.sleeps = []

    def sheet(self, *rows, head=HEAD):
        with open(self.csv, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(head); w.writerows(rows)

    def pack(self, brand, platform, aid, png=True, color=(200, 30, 30)):
        d = self.out / 'posts' / brand / platform / aid
        d.mkdir(parents=True, exist_ok=True)
        if png: Image.new('RGB', (8, 8), color).save(d / f'{aid}_{platform}.png')
        (d / f'{aid}_{platform}_caption.txt').write_text('x', encoding='utf-8')
        return d

    def slides(self, platform, names, aid='ISQ-C01', brand='ideaSquared', color=10):
        """Numbered slide PNGs as package.py writes them; names are the numbers, each slide gets its own colour."""
        d = self.out / 'posts' / brand / platform / aid
        d.mkdir(parents=True, exist_ok=True)
        for n in names:
            Image.new('RGB', (8, 8), (color, 20, int(n) % 250)).save(d / f'{aid}_{platform}_{n}.png')
        (d / f'{aid}_{platform}_caption.txt').write_text('x', encoding='utf-8')
        return d

    def pack_all(self):
        self.pack('ideaSquared', 'LinkedIn', 'ISQ-S01', color=(1, 2, 3)); self.pack('ideaSquared', 'Instagram', 'ISQ-S01', color=(9, 9, 9))
        self.pack('ideaSquared', 'LinkedIn', 'ISQ-C01', png=False)
        self.pack('CreatrGrid', 'TikTok', 'CG-V01', png=False); self.pack('CreatrGrid', 'Instagram', 'CG-V01', png=False)
        self.pack('AdoptDontShop', 'Facebook', 'ADS-T01', png=False)
        (self.out / 'product-shots').mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (8, 8), (5, 5, 5)).save(self.out / 'product-shots' / 'christmas.png')

    def go(self, *args, env=True, key=KEY, no_history=True):
        """Runs main(). A real send refuses without the Post tabs, so these tests, which are not about them, send with
        --no-history unless they pass --post-tabs (or no_history=False to test that refusal)."""
        if no_history and '--post-tabs' not in args and '--history-only' not in args:
            args = (*args, '--no-history')
        argv = [str(self.csv), '--out', str(self.out), *args]
        env = {'PUBLISHER_URL': self.app.url, 'PUBLISHER_IMPORT_KEY': key} if env is True else (env or {})
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            code = pp.main(argv, env=env, sleep=self.sleeps.append)
        self.assertNotIn(key, o.getvalue() + e.getvalue())
        return code, o.getvalue() + e.getvalue()

    def build(self, *rows, **kw):
        self.sheet(*rows); self.pack_all()
        with open(self.csv, newline='', encoding='utf-8') as f:
            return pp.build_posts(list(csv.DictReader(f)), self.out, **kw)


class Mapping(Base):
    def test_a_card_row_becomes_one_post_with_a_variant_per_platform(self):
        (post,), skipped = self.build(CARD)
        self.assertEqual(skipped, [])
        self.assertEqual(post.key, 'ISQ-S01')
        b = post.body
        self.assertEqual({k: b[k] for k in ('brand', 'campaign', 'title', 'format', 'pillar', 'checkNotes', 'link', 'plannedWeek', 'plannedWeekday')},
                         dict(brand='ideaSquared', campaign='Spring launch', title='Three tips', format='card', pillar='Education',
                              checkNotes='Check the link opens.', link='https://ideasquared.co.uk/tips', plannedWeek=3, plannedWeekday=2))
        self.assertEqual([v['platform'] for v in b['variants']], ['LinkedIn', 'Instagram'])
        self.assertNotIn('mediaAssetId', b)

    def test_captions_are_the_generators_own(self):
        (post,), _ = self.build(CARD)
        caps = captions_in(CARD[9], False)
        for v in post.body['variants']:
            self.assertEqual(v['caption'], caption_for(v['platform'], caps)[0].strip())
        self.assertIn('Link in bio.', post.body['variants'][1]['caption'])       # Instagram: the link swapped
        self.assertIn('ideasquared.co.uk', post.body['variants'][0]['caption'])  # LinkedIn keeps it

    def test_week_and_day_become_week_and_weekday_one_to_seven(self):
        for text, want in (('Week 3 · Tue', (3, 2)), ('Week 12 · Sun', (12, 7)), ('Week 1 · Mon', (1, 1)), ('week 2 - Fri', (2, 5))):
            self.assertEqual(pp.slot_for({'Week / day': text})[0], {'plannedWeek': want[0], 'plannedWeekday': want[1]}, text)

    def test_seasonal_rows_send_the_fixed_date(self):
        for text in ('2026-12-24', '24/12/2026', '24 Dec 2026', 'Dec 24, 2026', '24th December 2026', '2026-12-24 09:00'):
            self.assertEqual(pp.slot_for({'Scheduled for': text})[0], {'plannedDate': '2026-12-24'}, text)
        (post,), _ = self.build(TEXT)
        self.assertEqual(post.body['plannedDate'], '2026-12-24'); self.assertNotIn('plannedWeek', post.body)

    def test_a_slot_that_cannot_be_read_is_left_out_with_a_note(self):
        for row in ({'Scheduled for': 'sometime soon'}, {'Week / day': 'Week 3'}, {}):
            slot, note = pp.slot_for(row)
            self.assertEqual(slot, {}); self.assertTrue(note)
        self.assertEqual(pp.slot_for({'Scheduled for': '31/02/2026'})[0], {})

    def test_week_wins_over_a_date_when_both_are_there(self):
        self.assertEqual(pp.slot_for({'Week / day': 'Week 2 · Mon', 'Scheduled for': '2026-12-24'})[0], {'plannedWeek': 2, 'plannedWeekday': 1})

    def test_card_image_is_the_instagram_one_else_the_first_platform(self):
        (post,), _ = self.build(CARD)
        self.assertEqual(post.image, self.out / 'posts/ideaSquared/Instagram/ISQ-S01/ISQ-S01_Instagram.png')
        import shutil; shutil.rmtree(self.out / 'posts/ideaSquared/Instagram')
        with open(self.csv, newline='') as f:
            (post,), _ = pp.build_posts(list(csv.DictReader(f)), self.out)
        self.assertEqual([v['platform'] for v in post.body['variants']], ['LinkedIn'])
        self.assertEqual(post.image.name, 'ISQ-S01_LinkedIn.png')

    def test_text_post_sends_the_product_shot_named_in_the_notes(self):
        (post,), _ = self.build(TEXT)
        self.assertEqual(post.image, self.out / 'product-shots' / 'christmas.png')
        self.assertEqual(post.body['format'], 'text')

    def test_text_post_without_a_shot_note_or_with_a_missing_file_has_no_image(self):
        (post,), _ = self.build(TEXT[:10] + ['Nothing here.'] + TEXT[11:])
        self.assertIsNone(post.image); self.assertEqual(post.notes, [])
        (post,), _ = self.build(TEXT[:10] + ['Post with the image gone.png'] + TEXT[11:])
        self.assertIsNone(post.image); self.assertTrue(any('gone.png' in n for n in post.notes))

    def test_a_shot_name_cannot_point_outside_the_shots_folder(self):
        (self.dir / 'secret.png').write_bytes(b'x')
        (post,), _ = self.build(TEXT[:10] + ['Post with the image ../../secret.png'] + TEXT[11:])
        self.assertIsNone(post.image)

    def test_carousels_without_slide_files_and_videos_send_no_media_and_keep_their_format(self):
        posts, _ = self.build(CAROUSEL, VIDEO)
        self.assertEqual([(p.key, p.body['format'], p.image) for p in posts], [('ISQ-C01', 'carousel', None), ('CG-V01', 'video', None)])
        self.assertEqual([v['platform'] for v in posts[1].body['variants']], ['TikTok', 'Instagram'])

    def test_rows_that_cannot_be_sent_are_reported_with_a_reason(self):
        bad_id = ['', 'ideaSquared', '', 'LinkedIn', '', 'Text post', 'bad id!', '', 'T', 'x', '', '', '']
        text_only = ['', 'ideaSquared', '', 'LinkedIn', '', 'Text post', 'Text only', '', 'T', 'x', '', '', '']
        unpacked = ['Week 1 · Mon', 'ideaSquared', '', 'LinkedIn', '', 'Text post', 'ISQ-L99', '', 'T', 'x', '', '', '']
        odd = ['', 'ideaSquared', '', 'LinkedIn', '', 'Podcast', 'ISQ-P01', '', 'T', 'x', '', '', '']
        posts, skipped = self.build(CARD, CARD, bad_id, text_only, unpacked, odd)
        self.assertEqual([p.key for p in posts], ['ISQ-S01'])
        reasons = dict(skipped)
        self.assertIn('more than one row', reasons['ISQ-S01']); self.assertIn('no usable Asset ID', reasons['bad id!'])
        self.assertIn('no usable Asset ID', reasons['Text only']); self.assertIn('not packaged', reasons['ISQ-L99'])
        self.assertIn('Podcast', reasons['ISQ-P01'])

    def test_a_card_whose_image_is_missing_is_skipped(self):
        self.sheet(CARD); self.pack('ideaSquared', 'LinkedIn', 'ISQ-S01', png=False)
        with open(self.csv, newline='') as f:
            posts, skipped = pp.build_posts(list(csv.DictReader(f)), self.out)
        self.assertEqual(posts, []); self.assertIn('card image not found', skipped[0][1])

    def test_missing_optional_columns_are_tolerated(self):
        head = ['Brand', 'Platform', 'Format', 'Asset ID', 'Title', 'Content']
        row = ['ideaSquared', 'LinkedIn', 'Graphic / carousel', 'ISQ-C01', 'T', 'Caption: Hello.']
        self.sheet(row, head=head); self.pack('ideaSquared', 'LinkedIn', 'ISQ-C01', png=False)
        with open(self.csv, newline='') as f:
            (post,), _ = pp.build_posts(list(csv.DictReader(f)), self.out)
        self.assertEqual(sorted(post.body), ['brand', 'format', 'title', 'variants'])
        self.assertTrue(post.notes)                                              # no slot, said plainly

    def test_a_link_that_is_not_https_is_left_out(self):
        (post,), _ = self.build(CARD[:11] + ['http://example.com'] + CARD[12:])
        self.assertNotIn('link', post.body); self.assertTrue(any('https' in n for n in post.notes))

    def test_a_platform_without_a_caption_is_left_out_and_a_post_with_none_is_skipped(self):
        row = CAROUSEL[:9] + ['Slides:\n1. One: two'] + CAROUSEL[10:]
        posts, skipped = self.build(row)
        self.assertEqual(posts, []); self.assertIn('no caption', skipped[0][1])

    def test_only_and_brand_filters(self):
        posts, _ = self.build(CARD, CAROUSEL, VIDEO, only={'ISQ-C01', 'CG-V01'})
        self.assertEqual([p.key for p in posts], ['ISQ-C01', 'CG-V01'])
        posts, _ = self.build(CARD, CAROUSEL, VIDEO, brand_filter='creatrgrid')
        self.assertEqual([p.key for p in posts], ['CG-V01'])

    def test_only_status_keeps_just_the_matching_rows_in_any_case(self):
        head = HEAD + ['Status']
        rows = [CARD + ['Draft'], CAROUSEL + ['Scheduled'], VIDEO + ['  draft ']]
        self.sheet(*rows, head=head); self.pack_all()
        with open(self.csv, newline='', encoding='utf-8') as f:
            all_rows = list(csv.DictReader(f))
        posts, _ = pp.build_posts(all_rows, self.out, only_status={'draft'})
        self.assertEqual([p.key for p in posts], ['ISQ-S01', 'CG-V01'])
        posts, _ = pp.build_posts(all_rows, self.out, only_status={'scheduled', 'draft'})
        self.assertEqual(len(posts), 3)

    def test_only_status_on_the_command_line_sends_only_draft_rows(self):
        self.sheet(CARD + ['Scheduled'], CAROUSEL + ['Draft'], head=HEAD + ['Status']); self.pack_all()
        self.slides('Instagram', ['01'])
        code, text = self.go('--only-status', 'Draft')
        self.assertEqual(sorted(self.app.posts), ['ISQ-C01'])
        self.assertNotIn('ISQ-S01', text)

    def test_without_only_status_every_row_is_sent_whatever_its_status(self):
        self.sheet(CARD + ['Scheduled'], CAROUSEL + ['Draft'], head=HEAD + ['Status']); self.pack_all()
        self.slides('Instagram', ['01'])
        self.go()
        self.assertEqual(sorted(self.app.posts), ['ISQ-C01', 'ISQ-S01'])

    def test_an_x_caption_over_the_limit_carries_the_generators_warning(self):
        row = ['', 'ideaSquared', '', 'X', '', 'Text post', 'ISQ-X01', '', 'T', 'a' * 300, '', '', '']
        self.sheet(row); self.pack('ideaSquared', 'X', 'ISQ-X01', png=False)
        with open(self.csv, newline='') as f:
            (post,), _ = pp.build_posts(list(csv.DictReader(f)), self.out)
        self.assertTrue(any('over the 280 limit' in n for n in post.notes))


class CarouselSlides(Base):
    def post(self, *rows):
        self.sheet(*rows)
        with open(self.csv, newline='', encoding='utf-8') as f:
            posts, skipped = pp.build_posts(list(csv.DictReader(f)), self.out)
        return posts[0]

    def puts(self): return {r['path'].rsplit('/', 1)[1]: json.loads(r['body']) for r in self.app.of('PUT')}

    def test_slides_are_found_in_numeric_order_not_text_order(self):
        self.pack('ideaSquared', 'LinkedIn', 'ISQ-C01', png=False)
        self.slides('Instagram', ['1', '2', '10', '3', '11'])
        post = self.post(CAROUSEL_IG)
        self.assertEqual([i.name for i in post.images],
                         [f'ISQ-C01_Instagram_{n}.png' for n in (1, 2, 3, 10, 11)])
        self.assertEqual([n for n in post.notes if 'slide' in n], [])

    def test_package_style_two_digit_names_sort_and_other_files_are_ignored(self):
        d = self.slides('Instagram', ['01', '02', '03'])
        (d / 'ISQ-C01_Instagram_alt.txt').write_text('alt'); (d / 'ISQ-C01_Instagram.png').write_bytes(b'x')
        (d / 'ISQ-C01_Instagram_04.pdf').write_bytes(b'x'); (d / 'ISQ-C01_Instagram_x1.png').write_bytes(b'x')
        post = self.post(CAROUSEL_IG)
        self.assertEqual([i.name for i in post.images], [f'ISQ-C01_Instagram_0{n}.png' for n in (1, 2, 3)])

    def test_the_instagram_folder_is_preferred(self):
        self.slides('Facebook', ['01', '02'], color=50); self.slides('Instagram', ['01', '02', '03'])
        post = self.post(CAROUSEL_IG)
        self.assertEqual({i.parent.parent.name for i in post.images}, {'Instagram'}); self.assertEqual(len(post.images), 3)

    def test_without_instagram_images_the_first_other_platform_with_numbered_images_is_used(self):
        self.pack('ideaSquared', 'Instagram', 'ISQ-C01', png=False)                 # folder exists but has no slides
        self.slides('Facebook', ['01', '02'])
        post = self.post(CAROUSEL_IG)
        self.assertEqual([i.name for i in post.images], ['ISQ-C01_Facebook_01.png', 'ISQ-C01_Facebook_02.png'])

    def test_linkedin_is_never_a_source_of_slides(self):
        self.slides('LinkedIn', ['01', '02'])                                         # even if numbered files are there
        post = self.post(CAROUSEL)
        self.assertEqual(post.images, []); self.assertTrue(any('no numbered slide images' in n for n in post.notes))

    def test_more_than_ten_slides_sends_ten_and_says_the_rest_were_not_sent(self):
        self.slides('Instagram', [f'{n:02d}' for n in range(1, 13)])
        post = self.post(CAROUSEL_IG)
        self.assertEqual(len(post.images), 10); self.assertEqual(post.images[-1].name, 'ISQ-C01_Instagram_10.png')
        note, = [n for n in post.notes if '12 slides' in n]
        self.assertIn('at most 10', note); self.assertIn('not sent: ISQ-C01_Instagram_11.png, ISQ-C01_Instagram_12.png', note)

    def test_no_slides_sends_none_and_says_so(self):
        self.pack('ideaSquared', 'LinkedIn', 'ISQ-C01', png=False)
        self.sheet(CAROUSEL); code, text = self.go()
        self.assertEqual(code, 0); self.assertEqual(self.app.of('POST'), [])
        put, = self.puts().values()
        self.assertNotIn('mediaAssetId', put); self.assertNotIn('mediaAssetIds', put)
        self.assertIn('no numbered slide images', text); self.assertIn('by hand', text); self.assertNotIn('image sent', text)

    def test_the_request_body_has_the_ids_in_slide_order_and_each_image_is_uploaded_in_order(self):
        self.slides('Instagram', ['01', '02', '10'])
        self.sheet(CAROUSEL_IG); code, text = self.go()
        self.assertEqual(code, 0, text)
        uploads = self.app.of('POST')
        self.assertEqual([u['headers']['x-filename'] for u in uploads],
                         ['ISQ-C01_Instagram_01.png', 'ISQ-C01_Instagram_02.png', 'ISQ-C01_Instagram_10.png'])
        self.assertTrue(all(u['path'] == '/api/v1/import/media?brand=ideaSquared' for u in uploads))
        want = ['media-' + hashlib.sha256(u['body']).hexdigest()[:8] for u in uploads]
        put, = self.puts().values()
        self.assertEqual(put['mediaAssetIds'], want); self.assertEqual(len(set(want)), 3)
        self.assertNotIn('mediaAssetId', put); self.assertEqual(put['format'], 'carousel')
        self.assertIn('3 images sent', text)                                          # per post and in the summary

    def test_one_image_posts_still_use_the_single_id(self):
        self.sheet(CARD); self.pack_all(); self.go()
        put, = self.puts().values()
        self.assertIn('mediaAssetId', put); self.assertNotIn('mediaAssetIds', put)

    def test_a_carousel_with_one_slide_sends_that_one_image_as_a_single_id(self):
        self.slides('Instagram', ['01']); self.sheet(CAROUSEL_IG); self.go()
        put, = self.puts().values(); self.assertIn('mediaAssetId', put); self.assertNotIn('mediaAssetIds', put)

    def test_video_still_sends_no_file(self):
        self.slides('Instagram', ['01', '02'], aid='CG-V01', brand='CreatrGrid')
        self.pack('CreatrGrid', 'TikTok', 'CG-V01', png=False)
        self.sheet(VIDEO); self.go()
        self.assertEqual(self.app.of('POST'), []); self.assertNotIn('mediaAssetIds', self.puts()['CG-V01'])

    # ---- state file
    def test_an_unchanged_carousel_is_not_sent_again(self):
        self.slides('Instagram', ['01', '02']); self.sheet(CAROUSEL_IG); self.go()
        before = len(self.app.requests)
        code, text = self.go()
        self.assertEqual(code, 0); self.assertIn('1 unchanged', text); self.assertEqual(len(self.app.requests) - before, 1)   # whoami only

    def test_reordering_two_slides_sends_the_post_again(self):
        d = self.slides('Instagram', ['01', '02', '03']); self.sheet(CAROUSEL_IG); self.go()
        a, b = d / 'ISQ-C01_Instagram_01.png', d / 'ISQ-C01_Instagram_02.png'
        first, second = a.read_bytes(), b.read_bytes()
        a.write_bytes(second); b.write_bytes(first)
        code, text = self.go()
        self.assertIn('1 updated', text); self.assertEqual(len(self.app.of('PUT')), 2)
        ids = [json.loads(r['body'])['mediaAssetIds'] for r in self.app.of('PUT')]
        self.assertEqual(ids[1][:2], ids[0][1::-1]); self.assertEqual(ids[1][2], ids[0][2])

    def test_replacing_one_slide_sends_the_post_again(self):
        self.slides('Instagram', ['01', '02']); self.sheet(CAROUSEL_IG); self.go()
        Image.new('RGB', (8, 8), (250, 250, 250)).save(self.out / 'posts/ideaSquared/Instagram/ISQ-C01/ISQ-C01_Instagram_02.png')
        code, text = self.go(); self.assertIn('1 updated', text); self.assertEqual(len(self.app.of('PUT')), 2)

    def test_adding_or_removing_a_slide_sends_the_post_again(self):
        self.slides('Instagram', ['01', '02']); self.sheet(CAROUSEL_IG); self.go()
        self.slides('Instagram', ['03']); self.assertIn('1 updated', self.go()[1])
        (self.out / 'posts/ideaSquared/Instagram/ISQ-C01/ISQ-C01_Instagram_03.png').unlink()
        self.assertIn('1 updated', self.go()[1]); self.assertEqual(len(self.app.of('PUT')), 3)

    def test_a_carousel_pushed_before_slides_were_sent_is_sent_once_more(self):
        self.pack('ideaSquared', 'LinkedIn', 'ISQ-C01', png=False); self.slides('Instagram', ['01', '02'])
        post = self.post(CAROUSEL_IG)
        old = hashlib.sha256(json.dumps({'body': post.body, 'image': None}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        self.out.mkdir(exist_ok=True)
        (self.out / '.publisher.json').write_text(json.dumps({'url': self.app.url, 'posts': {'ISQ-C01': {'hash': old, 'outcome': 'created', 'at': 'x'}}}))
        code, text = self.go()
        self.assertIn('1 created', text); self.assertEqual(len(self.app.of('PUT')), 1)       # not "unchanged"
        self.assertEqual(len(self.puts()['ISQ-C01']['mediaAssetIds']), 2)
        self.assertIn('1 unchanged', self.go()[1])                                            # and only once

    def test_the_same_slides_in_the_same_order_hash_the_same_and_one_card_image_hashes_as_before(self):
        post = pp.Post('K', 'B', 'T', 'card', {'a': 1}, [])
        old = hashlib.sha256(json.dumps({'body': {'a': 1}, 'image': hashlib.sha256(b'x').hexdigest()}, sort_keys=True).encode()).hexdigest()
        self.assertEqual(pp.fingerprint(post, [b'x']), old)
        self.assertNotEqual(pp.fingerprint(post, [b'x', b'y']), pp.fingerprint(post, [b'y', b'x']))
        self.assertEqual(pp.fingerprint(post, [b'x', b'y']), pp.fingerprint(post, [b'x', b'y']))

    # ---- dry run
    def test_dry_run_lists_every_slide_in_order(self):
        self.slides('Instagram', ['01', '02', '10']); self.sheet(CAROUSEL_IG)
        code, text = self.go('--dry-run', env=False)
        self.assertEqual(code, 0); self.assertEqual(self.app.requests, [])
        lines = text.splitlines(); i = next(n for n, l in enumerate(lines) if 'images: 3' in l)
        self.assertEqual([l.split('. ', 1)[0].strip() for l in lines[i + 1:i + 4]], ['1', '2', '3'])
        self.assertTrue(lines[i + 1].endswith('ISQ-C01_Instagram_01.png') and lines[i + 3].endswith('ISQ-C01_Instagram_10.png'))
        self.assertFalse((self.out / '.publisher.json').exists())

    def test_dry_run_shows_the_notes_for_too_many_and_for_no_slides(self):
        self.slides('Instagram', [f'{n:02d}' for n in range(1, 12)]); self.sheet(CAROUSEL_IG)
        self.assertIn('at most 10', self.go('--dry-run', env=False)[1])
        import shutil; shutil.rmtree(self.out / 'posts/ideaSquared/Instagram'); self.pack('ideaSquared', 'LinkedIn', 'ISQ-C01', png=False)
        self.sheet(CAROUSEL); text = self.go('--dry-run', env=False)[1]
        self.assertIn('image: none', text); self.assertIn('no numbered slide images', text)

    def test_dry_run_marks_an_unchanged_carousel(self):
        self.slides('Instagram', ['01', '02']); self.sheet(CAROUSEL_IG); self.go()
        self.assertIn('would not be sent again', self.go('--dry-run')[1])

    # ---- errors
    def test_an_upload_error_on_a_middle_slide_refuses_that_post_and_the_run_carries_on(self):
        self.slides('Instagram', ['01', '02', '03']); self.pack_all(); self.sheet(CAROUSEL_IG, CARD)
        self.app.force('POST', '/api/v1/import/media', 415, error(415, 'unsupported_media', 'Interlaced PNGs are not supported.'),
                       filename='ISQ-C01_Instagram_02.png')
        code, text = self.go()
        self.assertEqual(code, 1)
        self.assertIn('ISQ-C01  refused', text); self.assertIn('ISQ-C01_Instagram_02.png: Interlaced PNGs are not supported. (HTTP 415)', text)
        self.assertEqual(list(self.puts()), ['ISQ-S01'])                              # no PUT for the refused post; the card went
        self.assertIn('ISQ-S01  created', text); self.assertIn('1 created, 1 refused', text)
        self.assertNotIn('ISQ-C01', json.loads((self.out / '.publisher.json').read_text())['posts'])   # tried again next time

    def test_413_names_the_slide_too(self):
        self.slides('Instagram', ['01', '02']); self.sheet(CAROUSEL_IG)
        self.app.force('POST', '/api/v1/import/media', 413, error(413, 'payload_too_large', 'The image is over 8 MB.'),
                       filename='ISQ-C01_Instagram_01.png')
        code, text = self.go(); self.assertEqual(code, 1); self.assertIn('ISQ-C01_Instagram_01.png: The image is over 8 MB.', text)

    def test_a_slide_over_8_mb_is_refused_before_anything_is_uploaded(self):
        d = self.slides('Instagram', ['01', '02'])
        (d / 'ISQ-C01_Instagram_02.png').write_bytes(b'0' * (pp.MAX_IMAGE + 1)); self.sheet(CAROUSEL_IG)
        code, text = self.go()
        self.assertEqual(code, 1); self.assertIn('ISQ-C01_Instagram_02.png is over 8 MB', text); self.assertEqual(self.app.of('POST'), [])

    def test_a_network_error_on_a_slide_stops_the_run_as_before(self):
        self.slides('Instagram', ['01', '02']); self.sheet(CAROUSEL_IG)
        self.app.force('POST', '/api/v1/import/media', 0, drop=True, times=9)
        code, text = self.go(); self.assertEqual(code, 1); self.assertIn('lost contact', text); self.assertEqual(self.app.of('PUT'), [])

    def test_the_key_is_never_printed_even_when_a_message_echoes_it(self):
        self.slides('Instagram', ['01', '02']); self.sheet(CAROUSEL_IG)
        self.app.force('POST', '/api/v1/import/media', 415, error(415, 'unsupported_media', f'bad {KEY}'), filename='ISQ-C01_Instagram_02.png')
        code, text = self.go()                                                         # go() asserts the key is absent
        self.assertEqual(code, 1); self.assertIn('[key]', text)


class Sending(Base):
    def test_first_send_creates_each_post_and_uploads_only_what_cards_and_shots_need(self):
        self.sheet(CARD, CAROUSEL, VIDEO, TEXT); self.pack_all()
        code, text = self.go()
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.app.of('GET', '/api/v1/import/whoami')), 1)
        self.assertEqual(len(self.app.of('POST', '/api/v1/import/media')), 2)          # the card and the product shot
        puts = {r['path'].rsplit('/', 1)[1]: json.loads(r['body']) for r in self.app.of('PUT')}
        self.assertEqual(sorted(puts), ['ADS-T01', 'CG-V01', 'ISQ-C01', 'ISQ-S01'])
        self.assertTrue(puts['ISQ-S01']['mediaAssetId'].startswith('media-') and puts['ADS-T01']['mediaAssetId'].startswith('media-'))
        self.assertNotIn('mediaAssetId', puts['ISQ-C01']); self.assertNotIn('mediaAssetId', puts['CG-V01'])
        self.assertIn('4 created', text)

    def test_requests_carry_the_key_and_the_right_headers(self):
        self.sheet(CARD); self.pack_all(); self.go()
        up, = self.app.of('POST')
        self.assertEqual(up['headers']['authorization'], f'Bearer {KEY}')
        self.assertEqual(up['headers']['content-type'], 'image/png'); self.assertEqual(up['headers']['x-filename'], 'ISQ-S01_Instagram.png')
        self.assertEqual(up['path'], '/api/v1/import/media?brand=ideaSquared')
        self.assertEqual(up['body'][:4], b'\x89PNG')
        put, = self.app.of('PUT')
        self.assertEqual(put['headers']['content-type'], 'application/json'); self.assertEqual(put['headers']['authorization'], f'Bearer {KEY}')

    def test_a_second_run_sends_nothing_and_force_sends_again(self):
        self.sheet(CARD, CAROUSEL); self.pack_all(); self.go()
        before = len(self.app.requests)
        code, text = self.go()
        self.assertEqual(code, 0); self.assertIn('2 unchanged', text)
        self.assertEqual(len(self.app.requests) - before, 1)                          # only whoami
        code, text = self.go('--force')
        self.assertIn('2 unchanged', text)                                            # the app says unchanged too
        self.assertEqual(len(self.app.of('PUT')), 4)

    def test_state_file_holds_hashes_and_never_the_key(self):
        self.sheet(CARD); self.pack_all(); self.go()
        raw = (self.out / '.publisher.json').read_text()
        state = json.loads(raw)
        self.assertEqual(state['url'], self.app.url); self.assertEqual(list(state['posts']), ['ISQ-S01'])
        self.assertEqual(len(state['posts']['ISQ-S01']['hash']), 64)
        self.assertNotIn(KEY, raw); self.assertNotIn('Plan the week', raw)

    def test_a_changed_caption_title_or_image_is_sent_again(self):
        self.sheet(CARD); self.pack_all(); self.go()
        self.sheet(CARD[:8] + ['New title'] + CARD[9:]); code, text = self.go()
        self.assertIn('1 updated', text)
        self.pack('ideaSquared', 'Instagram', 'ISQ-S01', color=(77, 77, 77)); code, text = self.go()
        self.assertIn('1 updated', text); self.assertEqual(len(self.app.of('PUT')), 3)

    def test_a_change_of_address_starts_again(self):
        self.sheet(CARD); self.pack_all(); self.go()
        state = json.loads((self.out / '.publisher.json').read_text()); state['url'] = 'https://elsewhere.example'
        (self.out / '.publisher.json').write_text(json.dumps(state))
        self.go(); self.assertEqual(len(self.app.of('PUT')), 2)

    def test_a_damaged_state_file_is_ignored(self):
        self.sheet(CARD); self.pack_all(); self.out.mkdir(exist_ok=True); (self.out / '.publisher.json').write_text('{nope')
        code, _ = self.go(); self.assertEqual(code, 0); self.assertEqual(len(self.app.of('PUT')), 1)

    def test_a_refused_post_is_not_remembered_so_it_is_tried_again(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 409, error(409, 'conflict', 'It has been published.'))
        self.assertEqual(self.go()[0], 1)
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(self.app.of('PUT')), 2)

    def test_reopened_and_updated_outcomes_are_named_plainly(self):
        self.sheet(CARD, CAROUSEL); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/ISQ-S01', 200, {'outcome': 'reopened_for_approval', 'message': 'Back to approval.', 'variants': []})
        self.app.force('PUT', '/api/v1/import/posts/ISQ-C01', 200, {'outcome': 'updated', 'message': 'Updated.', 'webPath': '/workspaces/w1/posts/1', 'variants': []})
        code, text = self.go()
        self.assertEqual(code, 0)
        self.assertIn('ISQ-S01  reopened for approval', text); self.assertIn('ISQ-C01  updated', text)
        self.assertIn(self.app.url + '/workspaces/w1/posts/1', text)
        self.assertIn('1 reopened for approval', text)

    def test_variant_skips_and_warnings_are_printed(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 201, {'outcome': 'created', 'message': 'Created.', 'warnings': ['No schedule settings saved.'], 'variants': [
            {'platform': 'linkedin', 'status': 'skipped', 'skipReason': 'no LinkedIn account for ideaSquared', 'warnings': []},
            {'platform': 'instagram', 'status': 'imported', 'warnings': ['The caption is 2400 characters. Instagram allows 2200.']}]})
        code, text = self.go()
        self.assertEqual(code, 0)
        self.assertIn('linkedin: skipped, no LinkedIn account for ideaSquared', text)
        self.assertIn('instagram: warning, The caption is 2400 characters', text); self.assertIn('warning: No schedule settings saved.', text)

    def test_409_is_reported_not_retried_and_the_other_posts_still_go(self):
        self.sheet(CARD, CAROUSEL); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/ISQ-S01', 409, error(409, 'conflict', 'A post made in the app has this code.'))
        code, text = self.go()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.app.of('PUT', '/api/v1/import/posts/ISQ-S01')), 1); self.assertEqual(self.sleeps, [])
        self.assertIn('ISQ-S01  refused', text); self.assertIn('A post made in the app has this code.', text)
        self.assertIn('1 created, 1 refused', text)

    def test_422_prints_the_apis_field_messages(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 422, error(422, 'validation_failed', 'Cannot place this post.',
                       [{'path': 'brand', 'message': 'No brand matches "ideaSquared".'}, {'path': 'variants.0.account', 'message': 'Name one of: one, two.'}]))
        code, text = self.go()
        self.assertEqual(code, 1)
        self.assertIn('brand: No brand matches', text); self.assertIn('variants.0.account: Name one of: one, two.', text)

    def test_a_refused_upload_refuses_the_post(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('POST', '/api/v1/import/media', 415, error(415, 'unsupported_media', 'Interlaced PNGs are not supported.'))
        code, text = self.go()
        self.assertEqual(code, 1); self.assertIn('Interlaced PNGs', text); self.assertEqual(self.app.of('PUT'), [])

    def test_a_bad_key_stops_the_run_and_says_so(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('GET', '/api/v1/import/whoami', 401, error(401, 'unauthenticated', 'A valid import key is needed.'), times=5)
        code, text = self.go()
        self.assertEqual(code, 1); self.assertIn('401', text); self.assertIn('System > Import keys', text)
        self.assertEqual(len(self.app.requests), 1)

    def test_a_key_revoked_midway_stops_the_rest(self):
        self.sheet(CARD, CAROUSEL); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 401, error(401, 'unauthenticated', 'x'))
        code, text = self.go()
        self.assertEqual(code, 1); self.assertIn('refused (401)', text); self.assertIn('2 not sent', text)

    def test_429_waits_for_retry_after_then_carries_on(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 429, error(429, 'too_many_attempts', 'Slow down.'), {'Retry-After': '7'})
        code, text = self.go()
        self.assertEqual(code, 0); self.assertEqual(self.sleeps, [7]); self.assertIn('1 created', text)

    def test_429_with_a_long_wait_stops_without_waiting(self):
        self.sheet(CARD, CAROUSEL); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 429, error(429, 'too_many_attempts', 'Slow down.'), {'Retry-After': '900'}, times=9)
        code, text = self.go()
        self.assertEqual(code, 1); self.assertEqual(self.sleeps, []); self.assertIn('900 seconds', text); self.assertIn('2 not sent', text)
        self.assertEqual(len(self.app.of('PUT')), 1)

    def test_429_that_keeps_coming_stops_after_two_waits(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 429, error(429, 'x', 'x'), {'Retry-After': '3'}, times=9)
        code, _ = self.go()
        self.assertEqual(code, 1); self.assertEqual(self.sleeps, [3, 3]); self.assertEqual(len(self.app.of('PUT')), 3)

    def test_a_5xx_is_retried_with_backoff_then_succeeds(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 500, error(500, 'internal_error', 'Something went wrong.'), times=2)
        code, text = self.go()
        self.assertEqual(code, 0); self.assertEqual(self.sleeps, [2, 4])

    def test_a_5xx_that_persists_is_an_error_for_that_post_only(self):
        self.sheet(CARD, CAROUSEL); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/ISQ-S01', 500, error(500, 'internal_error', 'Something went wrong.'), times=9)
        code, text = self.go()
        self.assertEqual(code, 1); self.assertIn('ISQ-S01  errored', text); self.assertIn('1 created, 1 errored', text)
        self.assertEqual(len(self.app.of('PUT', '/api/v1/import/posts/ISQ-S01')), 3)

    def test_a_dropped_connection_is_retried_then_the_run_stops(self):
        self.sheet(CARD, CAROUSEL); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 0, drop=True, times=9)
        code, text = self.go()
        self.assertEqual(code, 1); self.assertEqual(self.sleeps, [2, 4]); self.assertIn('lost contact', text); self.assertIn('2 not sent', text)

    def test_an_unreachable_app_is_reported_and_sends_nothing(self):
        self.sheet(CARD); self.pack_all(); self.app.close()
        code, text = self.go()
        self.assertEqual(code, 1); self.assertIn('Could not reach', text); self.assertEqual(self.sleeps, [2, 4])

    def test_a_redirect_is_not_followed(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('GET', '/api/v1/import/whoami', 302, {}, {'Location': 'https://evil.example/'})
        code, text = self.go()
        self.assertEqual(code, 1); self.assertIn('redirect', text.lower()); self.assertEqual(len(self.app.requests), 1)

    def test_the_key_is_hidden_even_if_the_app_echoes_it(self):
        self.sheet(CARD); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/', 409, error(409, 'conflict', f'Bad key {KEY}'))
        code, text = self.go()
        self.assertIn('[key]', text)

    def test_rows_for_a_brand_the_app_does_not_have_are_left_out_with_one_line_per_brand(self):
        ghost = lambda aid: ['', 'Ghost Brand', '', 'LinkedIn', '', 'Text post', aid, '', 'T', 'x', '', '', '']
        self.sheet(CARD, TEXT, ghost('GH-1'), ghost('GH-2'), ghost('GH-3'), ['', 'Ghost Brand', '', 'LinkedIn', '', 'Text post',
                                                                              'Text only', '', 'T', 'x', '', '', '']); self.pack_all()
        code, text = self.go()
        self.assertEqual(code, 0, text)                                                 # the skips do not change the exit code
        self.assertIn("Skipped 4 rows for brand 'Ghost Brand': no brand with that name in the app.", text)
        self.assertEqual(text.count('Ghost Brand'), 1)                                  # one line, not one per row
        self.assertNotIn('GH-1', text); self.assertNotIn('Text only', text)
        self.assertEqual(sorted(r['path'].rsplit('/', 1)[1] for r in self.app.of('PUT')), ['ADS-T01', 'ISQ-S01'])
        self.assertIn('4 rows left out for brands the app does not have', text)

    def test_a_brand_the_app_has_but_cannot_place_is_still_warned_about(self):
        self.sheet(CARD, VIDEO); self.pack_all()
        _, text = self.go()
        self.assertIn("warning: brand 'CreatrGrid': 2 TikTok accounts", text)

    def test_only_and_brand_limit_what_is_sent(self):
        self.sheet(CARD, CAROUSEL, VIDEO); self.pack_all()
        self.go('--only', 'ISQ-C01'); self.assertEqual([r['path'][-7:] for r in self.app.of('PUT')], ['ISQ-C01'])
        self.go('--brand', 'creatrgrid'); self.assertEqual(self.app.of('PUT')[-1]['path'][-6:], 'CG-V01')

    def test_skipped_rows_are_listed_and_do_not_fail_the_run(self):
        self.sheet(CARD, ['', 'ideaSquared', '', 'LinkedIn', '', 'Text post', 'Text only', '', 'T', 'x', '', '', '']); self.pack_all()
        code, text = self.go()
        self.assertEqual(code, 0); self.assertIn('Text only  skipped', text); self.assertIn('1 skipped', text)

    def test_an_empty_run_says_so(self):
        self.sheet(); code, text = self.go()
        self.assertEqual(code, 0); self.assertIn('Nothing to send', text)


class DryRunAndCheck(Base):
    def test_dry_run_prints_what_would_be_sent_and_calls_nothing(self):
        self.sheet(CARD, CAROUSEL, TEXT); self.pack_all()
        code, text = self.go('--dry-run', env=False)                                   # no settings needed
        self.assertEqual(code, 0); self.assertEqual(self.app.requests, [])
        for want in ('ISQ-S01  brand=ideaSquared  campaign=Spring launch  format=card  slot=week 3, Tue',
                     'LinkedIn %d chars, Instagram %d chars' % tuple(len(v['caption']) for v in self.build(CARD)[0][0].body['variants']),
                     'ISQ-S01_Instagram.png', 'format=carousel', 'image: none', 'slot=2026-12-24', 'christmas.png'):
            self.assertIn(want, text)
        self.assertFalse((self.out / '.publisher.json').exists())

    def test_dry_run_marks_what_is_unchanged_since_the_last_send(self):
        self.sheet(CARD); self.pack_all(); self.go()
        _, text = self.go('--dry-run'); self.assertIn('would not be sent again', text)
        _, text = self.go('--dry-run', '--force'); self.assertNotIn('would not be sent again', text)

    def test_dry_run_lists_skips(self):
        self.sheet(CARD); _, text = self.go('--dry-run')                               # nothing packaged
        self.assertIn('not packaged', text)

    def test_check_shows_the_mapping_and_flags_what_has_no_match(self):
        self.sheet(CARD, VIDEO, TEXT, ['', 'Ghost Brand', '', 'LinkedIn', '', 'Text post', 'GH-1', '', 'T', 'x', '', '', ''])
        code, text = self.go('--check')
        self.assertEqual(code, 1); self.assertEqual([r['method'] for r in self.app.requests], ['GET'])
        self.assertIn('Brand ideaSquared: Instagram @isq, LinkedIn ISQ Page', text)
        self.assertIn('ideaSquared -> workspace Studio / brand ideaSquared (Instagram: @isq; LinkedIn: ISQ Page)', text)
        self.assertIn("brand 'CreatrGrid': 2 TikTok accounts (one, two)", text)
        self.assertIn("brand 'CreatrGrid': no Instagram account", text); self.assertIn('Ghost Brand -> NO MATCH (skipped)', text)
        self.assertIn('2 thing(s) to fix before sending:', text)                         # the unknown brand is not one of them
        self.assertIn("Skipped (left out of every send, not an error):\n  - Skips 1 row for brand 'Ghost Brand': no brand with "
                      'that name in the app.', text)
        self.assertNotIn("'Ghost Brand': no brand or single-brand", text)

    def test_a_brand_the_app_does_not_have_alone_does_not_fail_the_check(self):
        self.sheet(CARD, ['', 'Ghost Brand', '', 'LinkedIn', '', 'Text post', 'GH-1', '', 'T', 'x', '', '', ''])
        code, text = self.go('--check')
        self.assertEqual(code, 0, text); self.assertIn('Everything in the sheet has a match.', text)
        self.assertIn("Skips 1 row for brand 'Ghost Brand'", text)

    def test_check_passes_when_everything_matches(self):
        self.sheet(CARD)
        code, text = self.go('--check')
        self.assertEqual(code, 0); self.assertIn('Everything in the sheet has a match.', text)

    def test_check_matches_names_the_way_the_app_does(self):
        who = {'workspaces': [{'name': 'Solo Workspace', 'brands': [{'name': 'Only', 'accounts': []}]}, {'name': 'Two', 'brands': [{'name': 'A'}, {'name': 'B'}]}]}
        self.assertEqual(len(pp.match_brand('ONLY', who)), 1); self.assertEqual(len(pp.match_brand('solo-workspace', who)), 1)
        self.assertEqual(pp.match_brand('Two', who), [])                               # a workspace with two brands is not a name for either

    def test_check_with_a_bad_key(self):
        self.sheet(CARD); self.app.force('GET', '/', 401, error(401, 'unauthenticated', 'x'))
        code, text = self.go('--check'); self.assertEqual(code, 1); self.assertIn('401', text)


class Settings(Base):
    def test_missing_settings_exit_2_and_name_what_is_missing(self):
        self.sheet(CARD)
        for env, word in (({}, 'PUBLISHER_URL and PUBLISHER_IMPORT_KEY'), ({'PUBLISHER_URL': self.app.url}, 'PUBLISHER_IMPORT_KEY'),
                          ({'PUBLISHER_IMPORT_KEY': KEY}, 'PUBLISHER_URL')):
            code, text = self.go(env=env)
            self.assertEqual(code, 2); self.assertIn(word, text)
        self.assertEqual(self.app.requests, [])

    def test_a_plain_http_address_is_refused_except_on_this_computer(self):
        self.sheet(CARD)
        code, text = self.go(env={'PUBLISHER_URL': 'http://social.example.com', 'PUBLISHER_IMPORT_KEY': KEY})
        self.assertEqual(code, 2); self.assertIn('https://', text)
        code, text = self.go(env={'PUBLISHER_URL': 'https://social.example.com/some/path', 'PUBLISHER_IMPORT_KEY': KEY})
        self.assertEqual(code, 2)

    def test_missing_csv(self):
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            self.assertEqual(pp.main([str(self.dir / 'nope.csv')], env={}), 2)

    def test_the_key_is_not_in_the_source_of_the_output_for_any_path(self):
        self.sheet(CARD, CAROUSEL); self.pack_all()
        self.app.force('PUT', '/api/v1/import/posts/ISQ-C01', 500, error(500, 'internal_error', 'Something went wrong.'), times=9)
        self.go(); self.go('--force'); self.go('--dry-run'); self.go('--check')       # go() asserts the key never appears


class Videos(Base):
    """The packaged mp4 and cover are uploaded in parts and the post is sent with videoAssetId (IMPORT-API.md section 12)."""
    VID = ['Week 4 · Sun', 'ideaSquared', '', 'Instagram', 'TikTok', 'Text-on-screen video', 'ISQ-V01', 'Demo', 'A video',
           'Hook: hi\n\nCaption: Watch this.', '', '', '']
    PART = '/api/v1/import/media/video/'

    def setUp(self):
        super().setUp()
        self.data = bytes((i * 7 + 3) % 251 for i in range(2500))          # three parts of 1000, 1000 and 500 bytes

    def pack_video(self, data=None, platforms=('Instagram', 'TikTok'), cover=True, aid='ISQ-V01', brand='ideaSquared'):
        for platform in platforms:
            d = self.pack(brand, platform, aid, png=False)
            (d / f'{aid}_{platform}.mp4').write_bytes(self.data if data is None else data)
            if cover:
                Image.new('RGB', (8, 8), (1, 200, 1)).save(d / f'{aid}_{platform}_cover.png')

    def puts(self): return {r['path'].rsplit('/', 1)[1]: json.loads(r['body']) for r in self.app.of('PUT', '/api/v1/import/posts/')}
    def part_puts(self): return self.app.of('PUT', self.PART)
    def state(self): return json.loads((self.out / '.publisher.json').read_text())
    def send(self, *rows, args=()):
        self.sheet(*rows); return self.go(*args)

    # ---- which files
    def test_the_instagram_folder_is_preferred_and_the_cover_comes_from_the_same_folder(self):
        self.pack_video(platforms=('TikTok',), data=b'tiktok bytes')
        self.pack_video(platforms=('Instagram',), data=b'instagram bytes')
        self.sheet(self.VID)
        with open(self.csv, newline='', encoding='utf-8') as f:
            (post,), _ = pp.build_posts(list(csv.DictReader(f)), self.out)
        self.assertEqual(post.video.name, 'ISQ-V01_Instagram.mp4'); self.assertEqual(post.cover.name, 'ISQ-V01_Instagram_cover.png')
        self.assertEqual(post.images, []); self.assertNotIn('mediaAssetId', post.body)

    def test_without_an_instagram_mp4_the_first_platform_folder_that_has_one_is_used(self):
        self.pack('ideaSquared', 'Instagram', 'ISQ-V01', png=False)               # a folder with no mp4
        self.pack_video(platforms=('TikTok',))
        self.sheet(self.VID)
        with open(self.csv, newline='', encoding='utf-8') as f:
            (post,), _ = pp.build_posts(list(csv.DictReader(f)), self.out)
        self.assertEqual(post.video.name, 'ISQ-V01_TikTok.mp4')

    def test_a_video_without_a_cover_has_none_and_says_so(self):
        self.pack_video(cover=False); self.sheet(self.VID)
        with open(self.csv, newline='', encoding='utf-8') as f:
            (post,), _ = pp.build_posts(list(csv.DictReader(f)), self.out)
        self.assertIsNone(post.cover); self.assertTrue(any('no cover' in n for n in post.notes))

    def test_package_py_copies_one_video_to_every_platform_so_the_files_are_identical(self):
        import package
        src = inspect_source(package.package_asset)
        self.assertIn("shutil.copyfile(src / 'video.mp4', dest / f'{stem}.mp4')", src)

    # ---- happy path
    def test_a_video_is_uploaded_in_parts_and_the_post_is_sent_with_the_video_and_cover_ids(self):
        self.pack_video()
        code, text = self.send(self.VID)
        self.assertEqual(code, 0, text)
        order = [(r['method'], r['path'].split('?')[0]) for r in self.app.requests]
        base = '/api/v1/import'
        self.assertEqual(order, [('GET', base + '/whoami'), ('POST', base + '/media'), ('POST', base + '/media/video/start'),
                                 ('PUT', base + '/media/video/up-1/parts/1'), ('PUT', base + '/media/video/up-1/parts/2'),
                                 ('PUT', base + '/media/video/up-1/parts/3'), ('POST', base + '/media/video/up-1/complete'),
                                 ('PUT', base + '/posts/ISQ-V01')])
        cover = self.app.of('POST', '/api/v1/import/media?')[0]
        self.assertEqual(cover['headers']['x-filename'], 'ISQ-V01_Instagram_cover.png'); self.assertEqual(cover['path'], base + '/media?brand=ideaSquared')
        start = self.app.uploads['up-1']['start']
        self.assertEqual(start, {'filename': 'ISQ-V01_Instagram.mp4', 'fileSize': 2500, 'mimeType': 'video/mp4',
                                 'sha256': hashlib.sha256(self.data).hexdigest(), 'coverMediaAssetId': 'media-' + hashlib.sha256(cover['body']).hexdigest()[:8]})
        self.assertEqual([len(r['body']) for r in self.part_puts()], [1000, 1000, 500])
        for r in self.part_puts():
            self.assertEqual(r['headers']['content-type'], 'application/octet-stream'); self.assertEqual(r['headers']['content-length'], str(len(r['body'])))
            self.assertNotIn('transfer-encoding', r['headers']); self.assertEqual(r['headers']['authorization'], f'Bearer {KEY}')
        self.assertEqual(self.app.uploads['up-1']['whole'], self.data)
        put = self.puts()['ISQ-V01']
        self.assertEqual(put['videoAssetId'], 'video-' + hashlib.sha256(self.data).hexdigest()[:8])
        self.assertEqual(put['coverMediaAssetId'], start['coverMediaAssetId']); self.assertEqual(put['format'], 'video')
        for name in ('mediaAssetId', 'mediaAssetIds'): self.assertNotIn(name, put)
        self.assertIn('1 created', text); self.assertIn('video sent (2 KB)', text); self.assertIn('cover image sent', text)
        self.assertIn('1 video sent (2 KB)', text); self.assertIn('1 image sent', text)

    def test_the_part_size_is_the_one_the_app_answers(self):
        self.app.part_size = 1200; self.pack_video()
        code, text = self.send(self.VID); self.assertEqual(code, 0, text)
        self.assertEqual([len(r['body']) for r in self.part_puts()], [1200, 1200, 100])

    def test_progress_is_plain_and_does_not_flood_a_big_file(self):
        self.app.part_size = 10; self.data = bytes(range(250)) * 2; self.pack_video()          # 50 parts
        code, text = self.send(self.VID); self.assertEqual(code, 0, text)
        lines = [l for l in text.splitlines() if 'sending part' in l]
        self.assertEqual(len(self.part_puts()), 50); self.assertIn('ISQ-V01  sending part 1 of 50', lines[0]); self.assertIn('part 50 of 50', lines[-1])
        self.assertLessEqual(len(lines), 12)

    def test_no_mp4_sends_no_file_and_says_so(self):
        self.pack('ideaSquared', 'Instagram', 'ISQ-V01', png=False)
        code, text = self.send(self.VID); self.assertEqual(code, 0, text)
        put = self.puts()['ISQ-V01']
        for name in ('videoAssetId', 'coverMediaAssetId', 'mediaAssetId', 'mediaAssetIds'): self.assertNotIn(name, put)
        self.assertEqual(self.app.of('POST'), []); self.assertIn('no packaged video', text); self.assertNotIn('video sent', text)

    def test_a_video_without_a_cover_sends_a_null_cover_and_no_image_upload(self):
        self.pack_video(cover=False)
        code, text = self.send(self.VID); self.assertEqual(code, 0, text)
        self.assertEqual(self.app.of('POST', '/api/v1/import/media?'), [])
        put = self.puts()['ISQ-V01']; self.assertIn('coverMediaAssetId', put); self.assertIsNone(put['coverMediaAssetId'])
        self.assertNotIn('coverMediaAssetId', self.app.uploads['up-1']['start'])

    def test_other_formats_are_unchanged(self):
        self.pack_video(); self.pack_all()
        self.sheet(CARD, CAROUSEL, TEXT); code, text = self.go()
        self.assertEqual(code, 0, text); self.assertEqual(self.part_puts(), [])
        for name, put in self.puts().items(): self.assertNotIn('videoAssetId', put)

    # ---- reused
    def test_identical_bytes_are_reused_and_no_part_is_sent(self):
        self.pack_video(); self.send(self.VID)
        (self.out / '.publisher.json').unlink(); sent = len(self.part_puts())
        code, text = self.go()
        self.assertEqual(code, 0, text); self.assertEqual(len(self.part_puts()), sent)
        self.assertEqual(len(self.app.of('POST', '/api/v1/import/media/video/start')), 2)
        self.assertEqual(self.puts()['ISQ-V01']['videoAssetId'], 'video-' + hashlib.sha256(self.data).hexdigest()[:8])
        self.assertIn('already had these exact bytes, nothing was uploaded', text); self.assertIn('already in the app, not uploaded', text)
        self.assertEqual(self.state().get('uploads'), {})

    # ---- resume
    def test_an_interrupted_upload_is_remembered_and_only_the_missing_parts_are_sent_next_time(self):
        self.pack_video()
        self.app.force('PUT', self.PART + 'up-1/parts/2', 0, drop=True, times=99)
        code, text = self.send(self.VID)
        self.assertEqual(code, 1, text); self.assertIn('lost contact', text); self.assertIn('1 not sent', text)
        rec, = self.state()['uploads'].values()
        self.assertEqual(rec['uploadId'], 'up-1'); self.assertNotIn(KEY, (self.out / '.publisher.json').read_text())
        self.assertEqual(self.state()['posts'], {})
        self.app.forced.clear(); before = len(self.app.requests)
        code, text = self.go()
        self.assertEqual(code, 0, text)
        later = self.app.requests[before:]
        self.assertEqual([(r['method'], r['path'].split('/')[-1]) for r in later if '/media/video/' in r['path']],
                         [('GET', 'up-1'), ('PUT', '2'), ('PUT', '3'), ('POST', 'complete')])
        self.assertEqual(len(self.app.of('POST', '/api/v1/import/media/video/start')), 1)       # no second upload
        self.assertEqual(self.app.uploads['up-1']['whole'], self.data)
        self.assertIn('1 of 3 parts are already in the app, sending the other 2', text)
        self.assertIn('carried on from an earlier upload (1 of 3 parts were already there)', text)
        self.assertEqual(self.state()['uploads'], {}); self.assertIn('ISQ-V01', self.state()['posts'])

    def test_a_part_the_app_holds_with_the_wrong_size_is_sent_again(self):
        self.pack_video()
        self.app.force('PUT', self.PART + 'up-1/parts/2', 0, drop=True, times=99); self.send(self.VID)
        self.app.uploads['up-1']['parts'][1] = b'short'; self.app.forced.clear()
        code, text = self.go(); self.assertEqual(code, 0, text)
        self.assertEqual(self.app.uploads['up-1']['whole'], self.data)

    def test_when_the_app_forgot_the_upload_it_starts_again(self):
        self.pack_video()
        self.app.force('PUT', self.PART + 'up-1/parts/2', 0, drop=True, times=99); self.send(self.VID)
        self.app.forced.clear(); self.app.uploads.clear()                          # aborted after 24 hours
        code, text = self.go()
        self.assertEqual(code, 0, text); self.assertIn('no longer has the earlier upload', text)
        self.assertEqual(len(self.app.of('POST', '/api/v1/import/media/video/start')), 2)
        self.assertEqual(self.app.uploads['up-1']['whole'], self.data); self.assertEqual(self.state()['uploads'], {})

    def test_when_a_part_says_the_upload_is_unknown_it_starts_again_once(self):
        self.pack_video()
        self.app.force('PUT', self.PART + 'up-1/parts/2', 404, error(404, 'not_found', 'No such upload.'))
        code, text = self.send(self.VID)
        self.assertEqual(code, 0, text); self.assertIn('does not know this upload any more', text)
        self.assertEqual(self.app.uploads['up-2']['whole'], self.data)

    def test_an_app_that_keeps_forgetting_refuses_the_post_instead_of_looping(self):
        self.pack_video(); self.app.force('PUT', self.PART, 404, error(404, 'not_found', 'No such upload.'), times=99)
        code, text = self.send(self.VID)
        self.assertEqual(code, 1); self.assertIn('ISQ-V01  refused', text); self.assertIn('ISQ-V01_Instagram.mp4: No such upload.', text)
        self.assertEqual(len(self.app.of('POST', '/api/v1/import/media/video/start')), 3)

    def test_a_409_on_complete_looks_at_the_status_again_and_carries_on(self):
        self.pack_video(); self.app.force('POST', self.PART + 'up-1/complete', 409, error(409, 'conflict', 'Parts missing: [2].'))
        code, text = self.send(self.VID); self.assertEqual(code, 0, text)
        self.assertEqual(len(self.app.of('GET', self.PART)), 1)

    def test_a_status_that_says_completed_uses_that_video(self):
        self.pack_video(); sha = hashlib.sha256(self.data).hexdigest()
        self.app.force('PUT', self.PART + 'up-1/parts/3', 0, drop=True, times=99); self.send(self.VID)
        self.app.uploads['up-1'].update(state='completed', asset='video-done'); self.app.forced.clear()
        code, text = self.go(); self.assertEqual(code, 0, text)
        self.assertEqual(self.puts()['ISQ-V01']['videoAssetId'], 'video-done')

    # ---- retries
    def test_a_part_that_gets_a_5xx_is_retried_with_backoff_then_goes_through(self):
        self.pack_video()
        self.app.force('PUT', self.PART + 'up-1/parts/2', 503, error(503, 'unavailable', 'The video store did not answer.'), times=2)
        code, text = self.send(self.VID)
        self.assertEqual(code, 0, text); self.assertEqual(self.sleeps, [2, 4])
        self.assertEqual([r['path'][-1] for r in self.part_puts()], ['1', '2', '2', '2', '3'])
        self.assertEqual(self.app.uploads['up-1']['whole'], self.data)

    def test_a_part_that_loses_the_connection_is_retried_then_goes_through(self):
        self.pack_video(); self.app.force('PUT', self.PART + 'up-1/parts/1', 0, drop=True, times=1)
        code, text = self.send(self.VID); self.assertEqual(code, 0, text); self.assertEqual(self.sleeps, [2])

    def test_a_part_that_keeps_failing_with_5xx_errors_that_post_only_and_keeps_the_upload_id(self):
        self.pack_video(); self.pack_all()
        self.app.force('PUT', self.PART + 'up-1/parts/2', 503, error(503, 'unavailable', 'The video store did not answer.'), times=99)
        code, text = self.send(self.VID, CARD)
        self.assertEqual(code, 1); self.assertIn('ISQ-V01  errored', text); self.assertIn('ISQ-S01  created', text)
        self.assertEqual(len(self.app.of('PUT', self.PART + 'up-1/parts/2')), 3)
        self.assertEqual(list(self.state()['uploads'].values())[0]['uploadId'], 'up-1')

    # ---- errors
    def refused(self, method, prefix, status, code_name, message):
        self.pack_video(); self.pack_all()
        self.app.force(method, prefix, status, error(status, code_name, message))
        code, text = self.send(self.VID, CARD)
        self.assertEqual(code, 1, text); self.assertIn('ISQ-V01  refused', text); self.assertIn(f'ISQ-V01_Instagram.mp4: {message} (HTTP {status})', text)
        self.assertIn('ISQ-S01  created', text); self.assertNotIn('ISQ-V01', self.state()['posts']); self.assertIn('1 refused', text)
        self.assertNotIn('ISQ-V01', self.puts()); self.assertNotIn('not sent', text)
        return text

    def test_413_at_start_refuses_that_post_with_the_apis_message_and_file_name(self):
        self.refused('POST', self.PART + 'start', 413, 'payload_too_large', 'The video is over 500 MiB.')

    def test_422_at_start_refuses_that_post(self):
        self.refused('POST', self.PART + 'start', 422, 'validation_failed', 'The cover is not an image in the workspace.')

    def test_415_when_completing_refuses_that_post_and_forgets_the_upload(self):
        self.refused('POST', self.PART + 'up-1/complete', 415, 'unsupported_media', 'That file is not an MP4 or MOV video.')
        self.assertEqual(self.state()['uploads'], {})

    def test_422_when_completing_refuses_that_post_and_forgets_the_upload(self):
        self.refused('POST', self.PART + 'up-1/complete', 422, 'validation_failed', 'The SHA-256 does not match.')
        self.assertEqual(self.state()['uploads'], {})

    def test_a_400_for_a_part_cancels_the_upload_and_refuses(self):
        self.refused('PUT', self.PART + 'up-1/parts/1', 400, 'validation_failed', 'That part has the wrong length.')
        self.assertEqual(self.app.uploads, {}); self.assertEqual(self.state()['uploads'], {})

    def test_409_at_start_because_of_too_many_unfinished_uploads_refuses_that_post(self):
        self.refused('POST', self.PART + 'start', 409, 'conflict', 'There are already 10 unfinished uploads in this workspace.')

    def test_a_bad_key_while_sending_stops_the_run(self):
        self.pack_video(); self.pack_all()
        self.app.force('POST', self.PART + 'start', 401, error(401, 'unauthenticated', 'A valid import key is needed.'))
        code, text = self.send(self.VID, CARD)
        self.assertEqual(code, 1); self.assertIn('key was refused (401)', text); self.assertIn('2 not sent', text); self.assertEqual(self.puts(), {})

    def test_429_that_keeps_coming_on_a_part_stops_the_run_and_keeps_the_upload_id(self):
        self.pack_video(); self.pack_all()
        self.app.force('PUT', self.PART + 'up-1/parts/1', 429, error(429, 'too_many_attempts', 'Slow down.'), {'Retry-After': '1'}, times=99)
        code, text = self.send(self.VID, CARD)
        self.assertEqual(code, 1); self.assertIn('Stopped', text); self.assertEqual(self.sleeps, [1, 1]); self.assertIn('2 not sent', text)
        self.assertIn('up-1', json.dumps(self.state()['uploads']))

    def test_a_refused_cover_refuses_the_post_and_names_the_cover(self):
        self.pack_video(); self.app.force('POST', '/api/v1/import/media?', 415, error(415, 'unsupported_media', 'Interlaced PNGs are not supported.'))
        code, text = self.send(self.VID)
        self.assertEqual(code, 1); self.assertIn('ISQ-V01_Instagram_cover.png: Interlaced PNGs are not supported.', text)
        self.assertEqual(self.app.of('POST', self.PART), [])                        # the video was not started

    def test_a_video_over_the_limit_or_empty_is_refused_before_anything_is_sent(self):
        self.pack_video()
        with mock.patch.object(pp, 'MAX_VIDEO', 2000):
            code, text = self.send(self.VID)
        self.assertEqual(code, 1); self.assertIn('ISQ-V01_Instagram.mp4 is 2 KB, over the app\'s limit of 500 MiB', text)
        self.assertEqual(self.app.of('POST'), [])
        self.pack_video(data=b''); code, text = self.go()
        self.assertIn('ISQ-V01_Instagram.mp4 is empty', text); self.assertEqual(self.app.of('POST'), [])

    def test_an_upload_description_that_does_not_fit_the_file_is_refused(self):
        self.pack_video()
        self.app.force('POST', self.PART + 'start', 201, {'uploadId': 'u', 'state': 'uploading', 'partSize': 1000, 'totalParts': 9, 'parts': []})
        code, text = self.send(self.VID)
        self.assertEqual(code, 1); self.assertIn('does not fit the file', text); self.assertEqual(self.part_puts(), [])

    def test_the_key_is_hidden_even_if_a_video_error_echoes_it(self):
        self.pack_video(); self.app.force('POST', self.PART + 'start', 422, error(422, 'validation_failed', f'bad {KEY}'))
        code, text = self.send(self.VID); self.assertEqual(code, 1); self.assertIn('[key]', text)

    # ---- warnings
    def test_warnings_for_the_video_are_printed_with_the_post(self):
        self.app.video_warnings = ['The index is at the end of the file. Instagram needs it at the start: export with fast start.']
        self.app.fast_start = False; self.pack_video()
        code, text = self.send(self.VID); self.assertEqual(code, 0, text)
        self.assertIn('video warning: The index is at the end of the file.', text)

    def test_a_missing_fast_start_is_explained_even_without_a_warning_text(self):
        self.app.fast_start = False; self.pack_video()
        code, text = self.send(self.VID); self.assertIn('video warning: the video is not exported with fast start', text)

    def test_warnings_on_a_reused_answer_are_printed_too(self):
        self.pack_video(); self.send(self.VID); (self.out / '.publisher.json').unlink()
        self.app.video_warnings = ['Longer than 90 seconds.']
        code, text = self.go(); self.assertIn('video warning: Longer than 90 seconds.', text)

    def test_the_apis_per_variant_warnings_still_print(self):
        self.pack_video(); orig = self.app.answer
        def answer(method, path, headers, body):
            got = orig(method, path, headers, body)
            if method == 'PUT' and '/posts/' in path:
                got[2]['variants'][0]['warnings'] = ['Instagram reels need 23 to 60 frames per second.']
            return got
        self.app.answer = answer
        code, text = self.send(self.VID); self.assertIn('instagram: warning, Instagram reels need 23 to 60 frames per second.', text)

    # ---- the state file
    def test_an_unchanged_video_is_neither_uploaded_nor_sent_again(self):
        self.pack_video(); self.send(self.VID); before = len(self.app.requests)
        code, text = self.go()
        self.assertEqual(code, 0); self.assertIn('1 unchanged', text); self.assertEqual(len(self.app.requests) - before, 1)      # whoami only
        self.assertEqual(len(self.app.of('PUT', '/api/v1/import/posts/')), 1)

    def test_a_re_rendered_video_sends_the_post_again(self):
        self.pack_video(); self.send(self.VID)
        self.data = self.data[:-1] + b'!'; self.pack_video()
        code, text = self.go()
        self.assertEqual(code, 0, text); self.assertIn('1 updated', text)
        self.assertEqual(len(self.app.of('POST', self.PART + 'start')), 2); self.assertEqual(self.app.uploads['up-2']['whole'], self.data)
        self.assertEqual(len(self.app.of('PUT', '/api/v1/import/posts/')), 2)

    def test_a_new_cover_sends_the_post_again_without_uploading_the_video_again(self):
        self.pack_video(); self.send(self.VID); parts = len(self.part_puts())
        for platform in ('Instagram', 'TikTok'):
            Image.new('RGB', (8, 8), (250, 1, 1)).save(self.out / 'posts/ideaSquared' / platform / 'ISQ-V01' / f'ISQ-V01_{platform}_cover.png')
        code, text = self.go()
        self.assertEqual(code, 0, text); self.assertIn('1 updated', text); self.assertEqual(len(self.part_puts()), parts)
        first, second = [json.loads(r['body']) for r in self.app.of('PUT', '/api/v1/import/posts/')]
        self.assertNotEqual(first['coverMediaAssetId'], second['coverMediaAssetId']); self.assertEqual(first['videoAssetId'], second['videoAssetId'])

    def test_a_video_row_sent_before_videos_had_files_is_sent_once_more(self):
        self.pack('ideaSquared', 'Instagram', 'ISQ-V01', png=False); self.send(self.VID)       # no mp4: sent as before
        old = self.state()['posts']['ISQ-V01']['hash']
        self.sheet(self.VID)
        with open(self.csv, newline='', encoding='utf-8') as f:
            (post,), _ = pp.build_posts(list(csv.DictReader(f)), self.out)
        self.assertEqual(old, hashlib.sha256(json.dumps({'body': post.body, 'image': None}, sort_keys=True, ensure_ascii=False).encode()).hexdigest())
        self.pack_video()
        code, text = self.go(); self.assertEqual(code, 0, text); self.assertIn('1 updated', text)
        self.assertIn('videoAssetId', self.puts()['ISQ-V01'])
        code, text = self.go(); self.assertIn('1 unchanged', text)

    def test_a_video_row_with_no_mp4_still_hashes_as_it_did_so_it_is_not_sent_again(self):
        self.pack('ideaSquared', 'Instagram', 'ISQ-V01', png=False); self.send(self.VID)
        code, text = self.go(); self.assertIn('1 unchanged', text)

    def test_the_state_file_never_holds_the_key_or_the_video(self):
        self.pack_video(); self.send(self.VID)
        raw = (self.out / '.publisher.json').read_text()
        self.assertNotIn(KEY, raw); self.assertNotIn('Watch this', raw)

    def test_force_sends_the_post_again_but_still_does_not_upload_the_same_bytes_twice(self):
        self.pack_video(); self.send(self.VID); parts = len(self.part_puts())
        code, text = self.go('--force'); self.assertEqual(code, 0, text)
        self.assertEqual(len(self.part_puts()), parts); self.assertEqual(len(self.app.of('PUT', '/api/v1/import/posts/')), 2)

    # ---- the file is streamed
    def test_the_video_is_never_read_whole(self):
        self.pack_video(); reads, opened = [], []
        real = pp.open_binary
        class Spy:
            def __init__(self, f): self.f = f
            def read(self, n=-1): data = self.f.read(n); reads.append((n, len(data))); return data
            def seek(self, *a): return self.f.seek(*a)
            def close(self): self.f.close()
            def __enter__(self): return self
            def __exit__(self, *a): self.f.close()
        def spy(path):
            opened.append(Path(path).name); return Spy(real(path))
        real_read_bytes = Path.read_bytes
        def no_mp4(self_):
            assert self_.suffix != '.mp4', 'the video was read with read_bytes'
            return real_read_bytes(self_)
        with mock.patch.object(pp, 'CHUNK', 300), mock.patch.object(pp, 'open_binary', spy), mock.patch.object(Path, 'read_bytes', no_mp4):
            code, text = self.send(self.VID)
        self.assertEqual(code, 0, text)
        sizes = [got for _, got in reads]
        self.assertTrue(sizes and max(sizes) <= 300 < 1000 < len(self.data), (max(sizes), len(self.data)))
        self.assertTrue(all(n != -1 for n, _ in reads)); self.assertEqual(set(opened), {'ISQ-V01_Instagram.mp4'})
        self.assertEqual(self.app.uploads['up-1']['whole'], self.data)
        self.assertGreaterEqual(opened.count('ISQ-V01_Instagram.mp4'), 1 + 3)          # one pass to hash, one open for each part

    def test_the_hash_is_the_files_sha256_in_a_streaming_pass(self):
        f = self.dir / 'x.mp4'; f.write_bytes(self.data)
        with mock.patch.object(pp, 'CHUNK', 64):
            self.assertEqual(pp.hash_file(f), (hashlib.sha256(self.data).hexdigest(), 2500))
        part = pp.FilePart(f, 1000, 1000)
        with mock.patch.object(pp, 'CHUNK', 64):
            got = b''.join(iter(lambda: part.read(8192), b''))
        part.close(); self.assertEqual(got, self.data[1000:2000])

    # ---- dry run
    def test_dry_run_shows_the_video_its_size_and_the_cover_and_calls_nothing(self):
        self.pack_video(); self.sheet(self.VID)
        code, text = self.go('--dry-run')
        self.assertEqual(code, 0, text); self.assertEqual(self.app.requests, [])
        self.assertIn('video: ', text); self.assertIn('ISQ-V01_Instagram.mp4', text); self.assertIn('(2 KB)', text)
        self.assertIn('cover: ', text); self.assertIn('ISQ-V01_Instagram_cover.png', text); self.assertNotIn('TikTok.mp4', text)

    def test_dry_run_without_a_video_file_says_none(self):
        self.pack('ideaSquared', 'Instagram', 'ISQ-V01', png=False); self.sheet(self.VID)
        code, text = self.go('--dry-run'); self.assertIn('video: none', text); self.assertIn('no packaged video', text)

    def test_dry_run_marks_an_unchanged_video_and_a_remembered_upload(self):
        self.pack_video(); self.send(self.VID)
        code, text = self.go('--dry-run'); self.assertIn('unchanged since the last send', text)
        self.data = b'new bytes' * 200; self.pack_video()
        code, text = self.go('--dry-run'); self.assertNotIn('unchanged since', text)

    def test_dry_run_mentions_an_interrupted_upload(self):
        self.pack_video()
        self.app.force('PUT', self.PART + 'up-1/parts/2', 0, drop=True, times=99); self.send(self.VID)
        code, text = self.go('--dry-run'); self.assertIn('interrupted upload of this video is remembered', text)


def inspect_source(fn):
    import inspect
    return inspect.getsource(fn)


class Wiring(unittest.TestCase):
    def test_week_adds_the_step_only_when_asked(self):
        names = lambda **kw: [n for n, _, _ in week.steps(Path('p.csv'), Path('out'), **kw)]
        self.assertNotIn('Sending to social-publisher', names())
        self.assertIn('Sending to social-publisher', names(publish=True))
        step = next(s for s in week.steps(Path('p.csv'), Path('out'), publish=True) if s[0].startswith('Sending'))
        self.assertFalse(step[1]); self.assertTrue((week.HERE / step[2][0]).is_file())     # an extra: a failure does not stop the run

    def test_week_needs_both_settings(self):
        self.assertTrue(week.publisher_configured({'PUBLISHER_URL': 'https://x', 'PUBLISHER_IMPORT_KEY': 'k'}))
        for env in ({}, {'PUBLISHER_URL': 'https://x'}, {'PUBLISHER_IMPORT_KEY': 'k'}, {'PUBLISHER_URL': ' ', 'PUBLISHER_IMPORT_KEY': 'k'}):
            self.assertFalse(week.publisher_configured(env))

    def test_a_failed_send_does_not_stop_the_other_steps(self):
        todo = week.steps(Path('p.csv'), Path('out'), motion=True, publish=True)
        seen = []
        def run(cmd):
            seen.append(Path(cmd[1]).name)
            return type('R', (), {'returncode': int(Path(cmd[1]).name == 'publisher_push.py')})()
        self.assertEqual(week.run_all(todo, run), (None, ['Sending to social-publisher']))
        self.assertIn('motion.py', seen)


if __name__ == '__main__':
    unittest.main()
