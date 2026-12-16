"""Tests for pull.py: drafts from the app to rows, the existing steps, the post pushed back, and every answer the app can give.
No network: a fake app (the drafts contract: claim, extend, result, plus the import posts API) runs on 127.0.0.1 and the real
urllib code talks to it. Rendering needs Chrome, so the tests swap the render step for a stand-in that writes correctly sized
images; the other steps (claims check, image check, PDFs and alt text, packaging, publisher_push) are the real ones, run in
this process. One extra test does a real render when Chrome is installed."""
import contextlib, csv, io, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
import music, pull
import publisher_push as pp
from checks import claims_check, visual_check
import package, postprocess

KEY = 'sp_import_SECRETSECRETSECRETSECRETSECRETSECRETSECRET'
TOKEN = 'claim-token-one'
WHO = {'organisation': {'name': 'Example'}, 'workspaces': [
    {'id': 'w1', 'name': 'Studio', 'timezone': 'Europe/London', 'scheduleSettingsSaved': True, 'brands': [
        {'id': 'b1', 'name': 'ideaSquared', 'accounts': [
            {'platform': 'instagram', 'platformLabel': 'Instagram', 'name': 'isq', 'displayName': '@isq'},
            {'platform': 'linkedin', 'platformLabel': 'LinkedIn', 'name': 'ISQ Page', 'displayName': 'ISQ Page'}]}]}]}


def card(key='ISQ-D01', **kw):
    d = {'key': key, 'brand': 'ideaSquared', 'title': 'Plan the week', 'format': 'card', 'platform': 'instagram',
         'alsoPostTo': ['linkedin'], 'campaign': None, 'pillar': 'Habits',
         'content': 'Plan the week before it plans you.\n\nCaption: A short note on planning.\n#planning #habits',
         'checkNotes': 'Nothing to check.', 'link': 'https://example.com/plan', 'plannedWeek': 3, 'plannedWeekday': 2,
         'plannedDate': None, 'music': None, 'sources': [], 'revision': 1, 'claimToken': TOKEN,
         'leaseExpiresAt': '2030-01-01T00:30:00Z'}
    d.update(kw)
    return d


SOUND = 'https://www.tiktok.com/music/original-sound-123'


def trend_video(key='ISQ-T01', **kw):
    fields = dict(title='Only one drink', format='video', platform='Instagram', alsoPostTo=[], plannedWeek=None, plannedWeekday=None,
                  content='Hook: Only staying for one drink.\nBeats:\n- The gate\n- 2am in the barn\n\nCaption: Only one. #farmlife',
                  kind='trend', trendSound=SOUND, trendUseBy='2027-01-31')
    fields.update(kw)
    return card(key, **fields)


def carousel(key='ISQ-D02', **kw):
    return card(key, title='Three habits', format='carousel', platform='Instagram', alsoPostTo=['LinkedIn'], claimToken='claim-token-two',
                content='Sub: Small habits\nSlides:\n1. First: Write it down.\n2. Second: Keep it short.\n3. Third: Review on Friday.\n'
                        'End: Try one this week.\n\nCaption: Three small habits.\n#habits', **kw)


class FakeApp:
    """The app's side of the drafts contract and of the import posts API, kept honest enough to catch a wrong request."""
    def __init__(self, drafts=()):
        self.queue = list(drafts)            # drafts waiting to be claimed
        self.requests, self.posts, self.results, self.extends, self.claims, self.listed = [], {}, [], [], [], 0
        self.stale_keys, self.stale_results, self.refuse_posts, self.claim_error = set(), set(), {}, None
        self.keys_honoured, self.videos = False, []
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), self._handler())
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown(); self.server.server_close()

    def _handler(self):
        app = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, status, body, headers=None):
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(raw)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers(); self.wfile.write(raw)

            def fail(self, status, code, message):
                self.send(status, {'error': {'code': code, 'message': message}})

            def handle_any(self, method):
                n = int(self.headers.get('Content-Length') or 0)
                raw = self.rfile.read(n) if n else b''
                parts = urlsplit(self.path)
                path, query = parts.path, parse_qs(parts.query)
                app.requests.append((method, path, self.headers.get('Authorization')))
                if self.headers.get('Authorization') != f'Bearer {KEY}':
                    return self.fail(401, 'unauthorized', 'bad key')
                body = json.loads(raw) if raw and 'json' in (self.headers.get('Content-Type') or '') else None
                base = '/api/v1/import'
                if path == base + '/whoami':
                    return self.send(200, WHO)
                if path == base + '/media' and method == 'POST':
                    return self.send(201, {'mediaAssetId': f'm{len(raw)}-{len(app.requests)}'})
                if path == base + '/media/video/start' and method == 'POST':
                    app.videos.append(dict(body, bytes=0))
                    total = max(1, -(-body['fileSize'] // (8 * 1024 * 1024)))
                    return self.send(201, {'uploadId': f'u{len(app.videos)}', 'partSize': 8 * 1024 * 1024, 'totalParts': total,
                                           'parts': [], 'state': 'uploading'})
                if path.startswith(base + '/media/video/u') and '/parts/' in path and method == 'PUT':
                    app.videos[-1]['bytes'] += len(raw)
                    return self.send(200, {'partNumber': int(path.rsplit('/', 1)[1]), 'size': len(raw)})
                if path.startswith(base + '/media/video/u') and path.endswith('/complete') and method == 'POST':
                    return self.send(200, {'mediaAssetId': f'v{len(app.videos)}', 'fastStart': True, 'warnings': []})
                if path.startswith(base + '/posts/') and method == 'PUT':
                    key = path.rsplit('/', 1)[1]
                    if key in app.refuse_posts:
                        status, code, message = app.refuse_posts[key]
                        return self.fail(status, code, message)
                    outcome = 'updated' if key in app.posts else 'created'
                    app.posts[key] = body
                    return self.send(200 if outcome == 'updated' else 201, {'outcome': outcome, 'webPath': f'/posts/{key}', 'variants': []})
                if path == base + '/drafts' and method == 'GET':
                    app.listed += 1
                    return self.send(200, {'drafts': [dict(d, claimToken=None) for d in app.queue if query.get('state') == ['queued']]})
                if path == base + '/drafts/claim' and method == 'POST':
                    app.claims.append(body)
                    if app.claim_error:
                        return self.fail(*app.claim_error)
                    # Like the app: only drafts for this kind of builder (buildOn, default 'any'). It ignores `keys`, so the
                    # tests can see what a builder does with drafts it did not ask for; keys_honoured turns that on.
                    want = body.get('buildOn', 'any')
                    keys = {k.lower() for k in body['keys']} if body.get('keys') and app.keys_honoured else None
                    fits = [d for d in app.queue if d.get('buildOn', 'any') == want and (keys is None or d['key'].lower() in keys)]
                    take = fits[:body.get('limit', 10)]
                    app.queue = [d for d in app.queue if all(d is not t for t in take)]
                    return self.send(200, {'drafts': take})
                m = path.split('/')
                if len(m) == 7 and m[-3] == 'drafts' and m[-1] in ('extend', 'result') and method == 'POST':
                    key = m[-2]
                    if m[-1] == 'extend':
                        app.extends.append((key, body))
                        if key in app.stale_keys:
                            return self.fail(409, 'stale_claim', 'This draft is no longer claimed by you.')
                        return self.send(200, {'leaseExpiresAt': '2030-01-01T01:00:00Z'})
                    app.results.append((key, body))
                    if key in app.stale_keys or key in app.stale_results:
                        return self.fail(409, 'stale_claim', 'The draft changed.')
                    if body.get('outcome') == 'built' and key not in app.posts:
                        return self.fail(422, 'post_missing', 'No post has been made for this draft.')
                    return self.send(200, {'key': key, 'state': body.get('outcome')})
                self.fail(404, 'not_found', path)

            def do_GET(self): self.handle_any('GET')
            def do_POST(self): self.handle_any('POST')
            def do_PUT(self): self.handle_any('PUT')

        return H


def fake_render(args):
    """Stands in for render.py: the same manifest and file layout, with plain dark images of the right size."""
    sheet, out, key = Path(args[0]), Path(args[2]), args[4]
    with open(sheet, newline='', encoding='utf-8') as f:
        row = next(csv.DictReader(f))
    fmt = row['Format']
    if fmt == 'Text post':
        (out / 'manifest.json').write_text('[]', encoding='utf-8'); return 0, '0 assets, 0 frames, 0 videos\n'
    folder = f'{row["Brand"]}/{key}_x'
    d = out / folder
    d.mkdir(parents=True)
    card_ = fmt.endswith('card')
    frames = 1 if card_ else 5
    for k in range(1, frames + 1):
        Image.new('RGB', (1080, 1350), (10, 20, 30)).save(d / ('card.png' if card_ else 'slide_%02d.png' % k))
    entry = dict(asset=key, brand=row['Brand'], title=row['Title'], folder=folder, frames=frames, video=False,
                 text=['x'] * frames, footnote='')
    if card_:
        entry['card'] = True
    (out / 'manifest.json').write_text(json.dumps([entry]), encoding='utf-8')
    return 0, f'1 assets, {frames} frames, 0 videos -> {out}\n'


MODULES = {'checks/claims_check.py': claims_check, 'checks/visual_check.py': visual_check, 'package.py': package, 'postprocess.py': postprocess}


class Steps:
    """The runner the tests give pull.py: the real steps in this process, render swapped for fake_render. Records every call."""
    def __init__(self, render=fake_render):
        self.render, self.calls = render, []

    def __call__(self, script, args):
        self.calls.append(script)
        if script == 'render.py':
            return self.render(args)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = MODULES[script].main([str(a) for a in args])
        return code or 0, out.getvalue() + err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name) / 'out-drafts'
        self.app = FakeApp(); self.addCleanup(self.app.close)
        self.steps = Steps()
        self.sleeps = []

    def go(self, *args, drafts=None, env=True, key=KEY, runner=None):
        if drafts is not None:
            self.app.queue = list(drafts)
        env = {'PUBLISHER_URL': self.app.url, 'PUBLISHER_IMPORT_KEY': key} if env is True else (env or {})
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            code = pull.main(['--out', str(self.work), *args], env=env, sleep=self.sleeps.append, runner=runner or self.steps)
        text = o.getvalue() + e.getvalue()
        self.assertNotIn(key, text)
        return code, text

    def posted(self):
        return [r for r in self.app.requests if r[0] == 'PUT']


class Mapping(unittest.TestCase):
    def test_a_card_draft_becomes_a_sheet_row_with_the_sheets_words(self):
        row, notes = pull.draft_row(card(campaign='Spring launch', sources=[{'claim': 'Plans help', 'source': 'Our own notes, 2026'}]))
        self.assertEqual(row['Week / day'], 'Week 3 · Tue')
        self.assertEqual((row['Brand'], row['Campaign'], row['Platform'], row['Also post to']), ('ideaSquared', 'Spring launch', 'Instagram', 'LinkedIn'))
        self.assertEqual((row['Format'], row['Asset ID'], row['Pillar'], row['Title']), ('Text card', 'ISQ-D01', 'Habits', 'Plan the week'))
        self.assertEqual(row['Check before posting'], 'Nothing to check.\n\nSources:\n- Plans help -> Our own notes, 2026')
        self.assertEqual((row['Link'], row['Scheduled for']), ('https://example.com/plan', ''))
        self.assertEqual(notes, [])
        self.assertEqual(set(row), set(pull.HEADER))

    def test_formats_map_to_the_sheets_format_words(self):
        word = lambda **kw: pull.format_word(card(**kw))
        self.assertEqual(word(format='text'), 'Text post')
        self.assertEqual(word(format='carousel'), 'Graphic / carousel')
        self.assertEqual(word(format='video'), 'Text-on-screen video')
        self.assertEqual(word(content='Stat: 3\nLabel: habits\n\nCaption: x'), 'Stat card')
        self.assertEqual(word(content='Quote: Keep going\nBy: Someone\n\nCaption: x'), 'Quote card')
        self.assertEqual(word(content='Caption: only a caption'), 'Text card')

    def test_a_planned_date_goes_in_scheduled_for_and_week_day_stays_empty(self):
        row, _ = pull.draft_row(card(plannedWeek=None, plannedWeekday=None, plannedDate='2026-12-24'))
        self.assertEqual((row['Week / day'], row['Scheduled for']), ('', '2026-12-24'))

    def test_sources_alone_make_the_check_cell_and_no_sources_leave_the_notes_as_they_are(self):
        self.assertEqual(pull.check_cell(card(checkNotes='', sources=[{'claim': 'A', 'source': 'B'}, {'claim': 'C', 'source': 'D'}])),
                         'Sources:\n- A -> B\n- C -> D')
        self.assertEqual(pull.check_cell(card(checkNotes=None, sources=None)), '')

    def test_brand_and_campaign_may_be_objects_with_a_name(self):
        row, _ = pull.draft_row(card(brand={'id': 'b1', 'name': 'ideaSquared'}, campaign={'name': 'Spring'}))
        self.assertEqual((row['Brand'], row['Campaign']), ('ideaSquared', 'Spring'))

    def test_the_same_key_always_gets_the_same_music_slot_and_other_keys_can_differ(self):
        slot = lambda key, **kw: pull.music_for(card(key, **kw), key)[1]
        self.assertEqual(slot('ISQ-V01'), slot('ISQ-V01'))
        self.assertEqual(slot('ISQ-V01'), slot('isq-v01'))
        self.assertEqual(len({slot(f'ISQ-V{n:02d}') for n in range(20)}), 20)

    def test_music_can_be_switched_off_or_name_a_track_and_an_unknown_name_falls_back_with_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ('a-calm.mp3', 'b-bright.mp3', 'c-slow.mp3'):
                (Path(d) / 'ideaSquared').mkdir(exist_ok=True); (Path(d) / 'ideaSquared' / name).write_bytes(b'x')
            self.assertEqual(pull.music_for(card(music='No'), 'ISQ-V01', d), ('No', '', None))
            self.assertEqual(pull.music_for(card(music='b-bright'), 'ISQ-V01', d), ('b-bright', '1', None))
            self.assertEqual(pull.music_for(card(music='C-SLOW.MP3'), 'ISQ-V01', d), ('C-SLOW.MP3', '2', None))
            cell, slot, note = pull.music_for(card(music='missing'), 'ISQ-V01', d)
            self.assertEqual((cell, slot.isdigit()), ('', True))
            self.assertIn('not one of the tracks', note)

    def test_music_can_name_another_folder_of_tracks(self):
        with tempfile.TemporaryDirectory() as d:
            for pool, name in (('ideaSquared', 'a-calm.mp3'), ('Muck In', 'x-farm.mp3'), ('Muck In', 'y-barn.mp3')):
                (Path(d) / pool).mkdir(exist_ok=True); (Path(d) / pool / name).write_bytes(b'x')
            cell, slot, note = pull.music_for(card(music='Muck In'), 'ISQ-V01', d)
            self.assertEqual((cell, slot.isdigit(), note), ('Muck In', True, None))
            self.assertEqual(pull.music_for(card(music='Muck In/y-barn'), 'ISQ-V01', d), ('Muck In', '1', None))
            self.assertEqual(pull.music_for(card(music='ideaSquared/a-calm.mp3'), 'ISQ-V01', d), ('a-calm.mp3', '0', None))
            cell, slot, note = pull.music_for(card(music='Muck In/missing'), 'ISQ-V01', d)
            self.assertEqual(cell, 'Muck In')
            self.assertIn('not one of the tracks for Muck In', note)
            row = {'Asset ID': 'ISQ-V01', 'Brand': 'ideaSquared', 'Format': 'Text-on-screen video', 'Music': 'Muck In', 'Music slot': '1'}
            self.assertEqual(music.choose(row, music.rotation([row]), d, {})[1], 'Muck In/y-barn.mp3')

    def test_a_trend_draft_puts_its_kind_sound_and_use_by_in_the_row_and_a_standard_one_leaves_them_empty(self):
        row, notes = pull.draft_row(trend_video())
        self.assertEqual((row['Kind'], row['Trend sound'], row['Trend use by']), ('trend', SOUND, '2027-01-31'))
        self.assertEqual((row['Week / day'], row['Scheduled for']), ('', ''))
        self.assertEqual(notes, [])
        self.assertEqual(set(row), set(pull.HEADER))
        row, _ = pull.draft_row(card(kind='standard', trendSound='ignored'))
        self.assertEqual((row['Kind'], row['Trend sound'], row['Trend use by']), ('', '', ''))
        row, _ = pull.draft_row(card())                                      # an app from before trend drafts sends no kind
        self.assertEqual(row['Kind'], '')

    def test_a_trend_video_is_silent_unless_its_music_names_a_track(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ideaSquared').mkdir()
            for name in ('a-calm.mp3', 'b-bright.mp3'):
                (Path(d) / 'ideaSquared' / name).write_bytes(b'x')
            self.assertEqual(pull.music_for(trend_video(), 'ISQ-T01', d), ('off', '', None))
            self.assertEqual(pull.music_for(trend_video(music='No'), 'ISQ-T01', d), ('No', '', None))
            self.assertEqual(pull.music_for(trend_video(music='b-bright'), 'ISQ-T01', d), ('b-bright', '1', None))
            cell, slot, note = pull.music_for(trend_video(music='missing'), 'ISQ-T01', d)
            self.assertEqual((cell, slot), ('off', ''))
            self.assertIn('trend video is silent', note)
            # The same draft as a normal post gets a track from the key.
            cell, slot, _ = pull.music_for(trend_video(kind='standard'), 'ISQ-T01', d)
            self.assertEqual((cell, slot.isdigit()), ('', True))
            # And render.py's choice (music.choose) for the row: no track for the trend, one for the standard video.
            for draft, silent in ((trend_video(), True), (trend_video(kind='standard'), False)):
                row, _ = pull.draft_row(draft, d)
                track, _, _ = music.choose(row, music.rotation([row]), folder=d, cuts={})
                self.assertEqual(track is None, silent, draft.get('kind'))

    def test_the_music_slot_picks_a_fixed_track_and_leaves_the_sheets_rotation_alone(self):
        video = lambda aid, slot='', week='Week 1 · Mon': {'Asset ID': aid, 'Brand': 'ideaSquared', 'Format': 'Text-on-screen video',
                                                           'Week / day': week, 'Music slot': slot}
        sheet = [video('A'), video('B', week='Week 1 · Tue'), video('C', week='Week 1 · Wed')]
        self.assertEqual(music.rotation(sheet), {'A': 0, 'B': 1, 'C': 2})
        without_column = [{k: v for k, v in r.items() if k != 'Music slot'} for r in sheet]
        self.assertEqual(music.rotation(without_column), {'A': 0, 'B': 1, 'C': 2})
        self.assertEqual(music.rotation([video('A', '7'), video('B'), video('C', '12345')]), {'A': 7, 'B': 0, 'C': 12345})

    def test_messages_are_parsed_from_the_checks_output(self):
        claims = ('ROW 2 ISQ-D01: ERROR unevidenced-figure: percentage "47%" in: ...\n'
                  'ROW 2 ISQ-D01: WARNING long-beat: 14 words: a: b\n1 rows checked: 1 error(s), 1 warning(s)\n')
        self.assertEqual(pull.parse_claims(claims), [
            {'level': 'error', 'rule': 'unevidenced-figure', 'detail': 'percentage "47%" in: ...'},
            {'level': 'warning', 'rule': 'long-beat', 'detail': '14 words: a: b'}])
        visual = ('FAIL ISQ-D02 size: slide_01.png is 10x10, expected 1080x1350\nWARN ISQ-D02 not-in-manifest: x\n'
                  'FAIL - manifest: out/manifest.json not found\n1 assets checked: 1 failure(s), 1 warning(s)\n')
        self.assertEqual(pull.parse_visual(visual), [
            {'level': 'error', 'rule': 'size', 'detail': 'slide_01.png is 10x10, expected 1080x1350'},
            {'level': 'warning', 'rule': 'not-in-manifest', 'detail': 'x'},
            {'level': 'error', 'rule': 'manifest', 'detail': 'out/manifest.json not found'}])

    def test_messages_are_cut_to_the_apps_limits_with_errors_first_and_the_key_scrubbed(self):
        msgs = [pull.message('warning', 'w' * 300, 'd' * 5000)] * 150 + [pull.message('error', 'e', f'uses {KEY} here')]
        out = pull.finish(msgs, KEY)
        self.assertEqual(len(out), 100)
        self.assertEqual(out[0]['level'], 'error')
        self.assertNotIn(KEY, json.dumps(out))
        self.assertEqual((len(out[1]['rule']), len(out[1]['detail'])), (100, 1000))


class Building(Base):
    def test_a_card_is_built_sent_and_reported_built(self):
        code, text = self.go(drafts=[card()])
        self.assertEqual(code, 0, text)
        self.assertEqual([k for k, _ in self.app.results], ['ISQ-D01'])
        key, result = self.app.results[0]
        self.assertEqual(result, {'claimToken': TOKEN, 'revision': 1, 'outcome': 'built', 'messages': []})
        post = self.app.posts['ISQ-D01']
        self.assertEqual((post['brand'], post['format'], post['title'], post['plannedWeek'], post['plannedWeekday']),
                         ('ideaSquared', 'card', 'Plan the week', 3, 2))
        self.assertEqual([v['platform'] for v in post['variants']], ['Instagram', 'LinkedIn'])
        self.assertIn('mediaAssetId', post)
        self.assertEqual(post['checkNotes'], 'Nothing to check.')
        self.assertIn('ISQ-D01  built, sent for approval', text)
        self.assertEqual(self.app.claims, [{'limit': 10, 'builder': self.app.claims[0]['builder'], 'buildOn': 'any'}])
        self.assertTrue(self.app.claims[0]['builder'])
        self.assertEqual(self.steps.calls, ['checks/claims_check.py', 'render.py', 'checks/visual_check.py', 'postprocess.py', 'package.py'])

    def test_a_trend_draft_is_sent_as_a_trend_and_said_to_go_to_trends(self):
        draft = card('ISQ-T02', kind='trend', trendSound='Only one drink', trendUseBy='2027-01-31', plannedWeek=None, plannedWeekday=None)
        code, text = self.go(drafts=[draft])
        self.assertEqual(code, 0, text)
        post = self.app.posts['ISQ-T02']
        self.assertEqual((post['kind'], post['trendSound'], post['trendUseBy']), ('trend', 'Only one drink', '2027-01-31'))
        self.assertNotIn('plannedWeek', post); self.assertNotIn('plannedDate', post)
        self.assertIn('ISQ-T02  built, sent to Trends', text)
        self.assertEqual(self.app.results[0][1]['outcome'], 'built')

    def test_a_standard_draft_sends_no_trend_fields(self):
        self.go(drafts=[card()])
        self.assertFalse({'kind', 'trendSound', 'trendUseBy'} & set(self.app.posts['ISQ-D01']))

    def test_the_post_is_sent_before_the_result_and_the_lease_is_extended_before_rendering_and_sending(self):
        self.go(drafts=[card()])
        order = [(m, p.split('/')[-1] if '/drafts/' not in p else p.split('/')[-1]) for m, p, _ in self.app.requests]
        names = [n for _, n in order]
        self.assertLess(names.index('ISQ-D01') if 'ISQ-D01' in names else 99, names.index('result'))
        self.assertEqual([n for n in names if n == 'extend'], ['extend', 'extend'])
        self.assertEqual(self.app.extends, [('ISQ-D01', {'claimToken': TOKEN})] * 2)

    def test_a_carousel_is_built_with_every_slide_in_order_and_one_draft_does_not_need_the_other(self):
        code, text = self.go(drafts=[card(), carousel()])
        self.assertEqual(code, 0, text)
        self.assertEqual([(k, r['outcome']) for k, r in self.app.results], [('ISQ-D01', 'built'), ('ISQ-D02', 'built')])
        self.assertEqual(self.app.results[1][1]['claimToken'], 'claim-token-two')
        post = self.app.posts['ISQ-D02']
        self.assertEqual(post['format'], 'carousel')
        self.assertEqual(len(post['mediaAssetIds']), 5)       # the cover, three slides and the last slide
        self.assertEqual(len(set(post['mediaAssetIds'])), 5)
        self.assertIn('Drafts: 2 built.', text)

    def test_each_draft_gets_its_own_folder_and_the_sheet_flows_out_folder_is_never_touched(self):
        self.go(drafts=[card(), carousel()])
        self.assertEqual(sorted(p.name for p in self.work.iterdir()), ['ISQ-D01', 'ISQ-D02'])
        for key in ('ISQ-D01', 'ISQ-D02'):
            self.assertTrue((self.work / key / 'posts.csv').is_file())
            self.assertTrue((self.work / key / 'manifest.json').is_file())
            self.assertTrue((self.work / key / '.publisher.json').is_file())
        self.assertEqual(pull.WORK, 'out-drafts')       # apart from the sheet flow's out/ by default

    def test_building_again_starts_from_nothing(self):
        self.go(drafts=[card()])
        stale = self.work / 'ISQ-D01' / 'left-over.txt'
        stale.write_text('x')
        self.go(drafts=[card()])
        self.assertFalse(stale.exists())
        self.assertEqual(self.app.results[-1][1]['outcome'], 'built')
        self.assertEqual(self.app.posts['ISQ-D01']['title'], 'Plan the week')

    def test_without_clean_a_built_draft_keeps_its_folder(self):
        self.go(drafts=[card()])
        self.assertTrue((self.work / 'ISQ-D01' / 'posts.csv').is_file())

    def test_a_text_post_needs_no_render_output_and_is_sent_with_its_text(self):
        d = card('ISQ-D03', format='text', content='A short note.\n\nCaption for LinkedIn: A note for LinkedIn.', claimToken='t3')
        code, text = self.go(drafts=[d])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.results[0][1]['outcome'], 'built')
        self.assertEqual(self.app.posts['ISQ-D03']['format'], 'text')
        self.assertNotIn('mediaAssetId', self.app.posts['ISQ-D03'])

    def test_warnings_from_the_checks_are_sent_with_a_built_result(self):
        d = card(content='Plan the week before it plans you, and color it in.\n\nCaption: A note.')
        code, text = self.go(drafts=[d])
        self.assertEqual(code, 0, text)
        _, result = self.app.results[0]
        self.assertEqual(result['outcome'], 'built')
        self.assertEqual([(m['level'], m['rule']) for m in result['messages']], [('warning', 'american-spelling')])
        self.assertIn('warning american-spelling', text)


class Failing(Base):
    def test_a_failed_claims_check_reports_failed_with_the_messages_and_pushes_no_post(self):
        bad = card(content='Plan the week and save 47% of your time.\n\nCaption: Save time.', checkNotes='')
        code, text = self.go(drafts=[bad])
        self.assertEqual(code, 1)
        self.assertEqual(self.posted(), [])
        self.assertEqual(self.app.posts, {})
        key, result = self.app.results[0]
        self.assertEqual((key, result['outcome'], result['revision'], result['claimToken']), ('ISQ-D01', 'failed', 1, TOKEN))
        self.assertEqual([(m['level'], m['rule']) for m in result['messages']], [('error', 'unevidenced-figure')])
        self.assertIn('47%', result['messages'][0]['detail'])
        self.assertNotIn('render.py', self.steps.calls)
        self.assertIn('ISQ-D01  failed, not sent', text)
        self.assertIn('Drafts: 1 failed.', text)

    def test_the_same_draft_with_a_source_passes_the_claims_check(self):
        d = card(content='Plan the week and save 47% of your time.\n\nCaption: Save time.', checkNotes='',
                 sources=[{'claim': '47% of time saved', 'source': 'Our own survey, March 2026'}])
        code, text = self.go(drafts=[d])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.results[0][1]['outcome'], 'built')
        self.assertIn('Sources:\n- 47% of time saved -> Our own survey, March 2026', self.app.posts['ISQ-D01']['checkNotes'])

    def test_one_failing_draft_does_not_stop_the_next(self):
        bad = card('ISQ-D04', brand='NoSuchBrand', claimToken='t4')
        code, text = self.go(drafts=[bad, card()])
        self.assertEqual(code, 1)
        self.assertEqual([(k, r['outcome']) for k, r in self.app.results], [('ISQ-D04', 'failed'), ('ISQ-D01', 'built')])
        self.assertEqual(self.app.results[0][1]['messages'][0]['rule'], 'unknown-brand')
        self.assertEqual(list(self.app.posts), ['ISQ-D01'])
        self.assertIn('Drafts: 1 built, 1 failed.', text)

    def test_a_step_that_crashes_reports_failed_with_the_last_lines_of_its_output(self):
        def render(args):
            return 1, 'Traceback (most recent call last):\n  boom\nRuntimeError: Chrome did not start\n'
        code, text = self.go(drafts=[card()], runner=Steps(render))
        self.assertEqual(code, 1)
        result = self.app.results[0][1]
        self.assertEqual((result['outcome'], result['messages'][0]['rule']), ('failed', 'render'))
        self.assertIn('Chrome did not start', result['messages'][0]['detail'])
        self.assertEqual(self.app.posts, {})

    def test_a_render_that_skips_the_draft_is_a_failure_with_the_renders_reason(self):
        def render(args):
            (Path(args[2]) / 'manifest.json').write_text('[]'); return 0, 'skipping ISQ-D01: Text card needs Text content\n'
        code, _ = self.go(drafts=[card()], runner=Steps(render))
        self.assertEqual(code, 1)
        self.assertIn('skipping ISQ-D01', self.app.results[0][1]['messages'][0]['detail'])

    def test_an_image_check_failure_is_reported_with_its_rule_and_nothing_is_pushed(self):
        def render(args):
            code, text = fake_render(args)
            for p in Path(args[2]).rglob('card.png'):
                Image.new('RGB', (500, 500), (10, 20, 30)).save(p)
            return code, text
        code, _ = self.go(drafts=[card()], runner=Steps(render))
        self.assertEqual(code, 1)
        result = self.app.results[0][1]
        self.assertEqual(result['outcome'], 'failed')
        self.assertEqual([(m['level'], m['rule']) for m in result['messages']], [('error', 'size')])
        self.assertEqual(self.app.posts, {})

    def test_a_post_the_app_refuses_is_reported_failed_with_the_apps_words(self):
        self.app.refuse_posts['ISQ-D01'] = (422, 'unknown_brand', 'No brand called that.')
        code, text = self.go(drafts=[card()])
        self.assertEqual(code, 1)
        result = self.app.results[0][1]
        self.assertEqual((result['outcome'], result['messages'][0]['rule']), ('failed', 'publish'))
        self.assertIn('No brand called that.', result['messages'][0]['detail'])

    def test_a_locked_post_409_is_reported_failed_not_as_a_stale_claim(self):
        self.app.refuse_posts['ISQ-D01'] = (409, 'post_locked', 'The post has been published.')
        code, _ = self.go(drafts=[card()])
        self.assertEqual(code, 1)
        self.assertEqual(self.app.results[0][1]['outcome'], 'failed')
        self.assertIn('The post has been published.', self.app.results[0][1]['messages'][0]['detail'])

    def test_a_key_that_is_not_usable_as_a_folder_name_fails_without_touching_the_disk(self):
        code, _ = self.go(drafts=[card('../evil')])
        self.assertEqual(code, 1)
        result = self.app.results[0][1]
        self.assertEqual((result['outcome'], result['messages'][0]['rule']), ('failed', 'draft-key'))
        self.assertFalse((self.work.parent / 'evil').exists())
        self.assertEqual(self.steps.calls, [])


class Stale(Base):
    def test_a_stale_result_is_said_plainly_and_the_run_moves_on(self):
        self.app.stale_results.update({'ISQ-D01', 'ISQ-D02'})
        code, text = self.go(drafts=[card(), carousel()])
        self.assertEqual(code, 0, text)
        self.assertEqual(text.count('changed in the app while it was being built (stale claim)'), 2)
        self.assertIn('It will be claimed again on the next run.', text)
        self.assertIn('Drafts: 2 stale.', text)
        self.assertEqual([k for k, _ in self.app.results], ['ISQ-D01', 'ISQ-D02'])

    def test_a_draft_edited_while_building_is_noticed_before_the_post_is_sent(self):
        self.app.stale_keys.add('ISQ-D01')
        code, text = self.go(drafts=[card()])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.posted(), [])
        self.assertEqual(self.app.results, [])
        self.assertIn('ISQ-D01  changed in the app while it was being built', text)
        self.assertEqual(self.steps.calls, ['checks/claims_check.py'])

    def test_a_stale_draft_does_not_stop_the_others(self):
        self.app.stale_keys.add('ISQ-D01')
        code, _ = self.go(drafts=[card(), carousel()])
        self.assertEqual(code, 0)
        self.assertEqual(list(self.app.posts), ['ISQ-D02'])
        self.assertEqual([(k, r['outcome']) for k, r in self.app.results], [('ISQ-D02', 'built')])


class DryRunAndNothing(Base):
    def test_nothing_to_build_says_so_and_exits_zero(self):
        code, text = self.go(drafts=[])
        self.assertEqual((code, text.strip()), (0, 'Nothing to build.'))
        self.assertEqual(self.steps.calls, [])
        self.assertFalse(self.work.exists())

    def test_dry_run_lists_the_waiting_drafts_and_claims_nothing(self):
        code, text = self.go('--dry-run', drafts=[card(), carousel(plannedWeek=None, plannedWeekday=None, plannedDate='2026-12-24')])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.claims, [])
        self.assertEqual(len(self.app.queue), 2)
        self.assertEqual(self.app.listed, 1)
        self.assertIn('Dry run: 2 draft(s) are waiting to be built', text)
        self.assertIn('Nothing was claimed.', text)
        self.assertIn('ISQ-D01  brand=ideaSquared  format=card  slot=week 3, Tue  Plan the week', text)
        self.assertIn('ISQ-D02  brand=ideaSquared  format=carousel  slot=2026-12-24', text)
        self.assertEqual(self.steps.calls, [])
        self.assertNotIn('claim', ' '.join(p for _, p, _ in self.app.requests))

    def test_drafts_that_need_game_footage_are_never_claimed_or_built_here_and_dry_run_names_them(self):
        local = trend_video('WB-T01', brand='Wellyboot Games', buildOn='local', claimToken='t-local')
        code, text = self.go(drafts=[local, card()])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.claims[0]['buildOn'], 'any')
        self.assertEqual(list(self.app.posts), ['ISQ-D01'])
        self.assertEqual([d['key'] for d in self.app.queue], ['WB-T01'])
        code, text = self.go('--dry-run')
        self.assertIn("1 draft(s) need game footage from the owner's PC, so they are built by trend_build.py, not here: WB-T01", text)
        self.assertIn('no drafts are waiting', text)

    def test_dry_run_with_nothing_waiting_and_with_only(self):
        code, text = self.go('--dry-run', drafts=[])
        self.assertEqual(code, 0); self.assertIn('no drafts are waiting', text)
        code, text = self.go('--dry-run', '--only', 'isq-d02', drafts=[card(), carousel()])
        self.assertIn('ISQ-D02', text); self.assertNotIn('ISQ-D01', text)
        self.assertEqual(self.app.claims, [])

    def test_limit_goes_to_the_app_and_is_checked(self):
        self.go('--limit', '3', drafts=[card(), carousel(), card('ISQ-D05', claimToken='t5'), card('ISQ-D06', claimToken='t6')])
        self.assertEqual(self.app.claims[0]['limit'], 3)
        self.assertEqual(len(self.app.results), 3)
        for bad in ('0', '21'):
            code, text = self.go('--limit', bad)
            self.assertEqual(code, 2); self.assertIn('--limit must be from 1 to 20', text)

    def test_only_asks_for_just_those_keys_and_builds_just_those(self):
        code, text = self.go('--only', 'ISQ-D02, nope', drafts=[carousel()])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.claims[0]['keys'], ['isq-d02', 'nope'])
        self.assertEqual(self.app.claims[0]['limit'], 2)
        self.assertEqual(list(self.app.posts), ['ISQ-D02'])

    def test_drafts_claimed_that_were_not_asked_for_are_not_built_and_are_named(self):
        code, text = self.go('--only', 'ISQ-D02,ISQ-X09', drafts=[card(), carousel()])     # an app that ignored `keys` handed out both
        self.assertEqual(code, 0, text)
        self.assertEqual(list(self.app.posts), ['ISQ-D02'])
        self.assertIn('Not built: ISQ-D01', text)

    def test_an_app_that_does_not_know_only_is_told_plainly_and_nothing_is_built(self):
        self.app.claim_error = (400, 'invalid_body', 'Unrecognised key: keys')
        code, text = self.go('--only', 'ISQ-D02', drafts=[carousel()])
        self.assertEqual(code, 1)
        self.assertIn('would not take --only', text)
        self.assertEqual(self.steps.calls, [])


class Talking(Base):
    def test_missing_or_unsafe_settings_exit_2_and_say_which(self):
        for env, expect in (({}, 'set PUBLISHER_URL and PUBLISHER_IMPORT_KEY'),
                            ({'PUBLISHER_URL': 'http://example.com', 'PUBLISHER_IMPORT_KEY': KEY}, 'must start with https://'),
                            ({'PUBLISHER_URL': 'https://example.com/path', 'PUBLISHER_IMPORT_KEY': KEY}, 'just the address')):
            code, text = self.go(env=env)
            self.assertEqual(code, 2); self.assertIn(expect, text)

    def test_a_refused_key_stops_with_one_plain_line_and_exit_1(self):
        code, text = self.go(key='sp_import_WRONGWRONGWRONGWRONGWRONGWRONGWRONG', env={'PUBLISHER_URL': self.app.url,
                                                                                         'PUBLISHER_IMPORT_KEY': 'sp_import_WRONGWRONGWRONGWRONGWRONGWRONGWRONG'})
        self.assertEqual(code, 1)
        self.assertIn('The import key was refused (401)', text)

    def test_a_key_without_the_build_scope_is_told_what_to_do(self):
        self.app.claim_error = (403, 'key_scope', 'This key cannot claim drafts.')
        code, text = self.go(drafts=[card()])
        self.assertEqual(code, 1)
        self.assertIn('This key cannot claim drafts.', text)
        self.assertIn('"build" scope', text)

    def test_an_app_that_cannot_be_reached_exits_1_without_building(self):
        self.app.close()
        code, text = self.go(drafts=[card()])
        self.assertEqual(code, 1)
        self.assertIn('Could not reach', text)
        self.assertEqual(self.steps.calls, [])

    def test_a_429_that_will_not_clear_stops_the_run_and_leaves_the_rest(self):
        original = pp.urllib_transport

        def transport(method, url, headers, body, timeout):
            if method == 'POST' and url.endswith('/result'):
                return 429, {'retry-after': '500'}, b'{}'
            return original(method, url, headers, body, timeout)
        o = io.StringIO()
        self.app.queue = [card(), carousel()]
        with contextlib.redirect_stdout(o):
            code = pull.run(self.app.url, KEY, self.work, 10, None, False, transport, self.sleeps.append, runner=self.steps)
        text = o.getvalue()
        self.assertEqual(code, 1)
        self.assertIn('Stopped:', text)
        self.assertIn('Not built: ISQ-D01, ISQ-D02', text)
        self.assertNotIn(KEY, text)

    def test_requests_carry_the_key_only_as_the_bearer_header(self):
        self.go(drafts=[card()])
        self.assertTrue(all(auth == f'Bearer {KEY}' for _, _, auth in self.app.requests))
        self.assertTrue(all(KEY not in path for _, path, _ in self.app.requests))

    def test_the_import_key_is_not_handed_to_the_steps(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen['env'] = kw.get('env')
            return subprocess.CompletedProcess(cmd, 0, stdout='ok\n')
        with mock.patch.object(subprocess, 'run', fake_run), mock.patch.dict(os.environ, {'PUBLISHER_IMPORT_KEY': KEY, 'OTHER': 'kept'}):
            code, out = pull.run_script('render.py', ['x'])
        self.assertEqual((code, out), (0, 'ok\n'))
        self.assertNotIn('PUBLISHER_IMPORT_KEY', seen['env'])
        self.assertEqual(seen['env'].get('OTHER'), 'kept')


@unittest.skipUnless(shutil.which('google-chrome') or shutil.which('chromium') or shutil.which('chromium-browser') or os.environ.get('CHROME'),
                     'Chrome is not installed')
class RealRender(Base):
    def test_a_card_goes_through_the_real_render_and_every_real_step(self):
        code, text = self.go(drafts=[card()], runner=pull.run_script)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.results[0][1]['outcome'], 'built')
        self.assertIn('mediaAssetId', self.app.posts['ISQ-D01'])
        self.assertTrue(list((self.work / 'ISQ-D01').rglob('card.png')))


if __name__ == '__main__':
    unittest.main()


class Clean(Base):
    BAD = dict(content='Plan the week and save 47% of your time.\n\nCaption: Save time.', checkNotes='')

    def test_a_built_draft_folder_is_deleted_once_the_app_has_it(self):
        code, text = self.go('--clean', drafts=[card()])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.results[0][1]['outcome'], 'built')
        self.assertFalse((self.work / 'ISQ-D01').exists())
        self.assertTrue(self.work.is_dir())

    def test_a_built_draft_whose_result_comes_back_stale_is_deleted_too_as_its_post_was_sent(self):
        self.app.stale_results.add('ISQ-D01')
        self.go('--clean', drafts=[card()])
        self.assertIn('ISQ-D01', self.app.posts)
        self.assertFalse((self.work / 'ISQ-D01').exists())

    def test_a_failed_draft_keeps_its_folder(self):
        code, _ = self.go('--clean', drafts=[card('ISQ-D05', **self.BAD), card()])
        self.assertEqual(code, 1)
        self.assertTrue((self.work / 'ISQ-D05' / 'posts.csv').is_file())
        self.assertFalse((self.work / 'ISQ-D01').exists())

    def test_a_draft_stale_before_sending_keeps_its_folder(self):
        self.app.stale_keys.add('ISQ-D01')
        self.go('--clean', drafts=[card()])
        self.assertEqual(self.app.posts, {})
        self.assertTrue((self.work / 'ISQ-D01').is_dir())

    def test_an_old_failed_folder_is_pruned_at_the_start_and_a_recent_one_is_kept(self):
        self.go(drafts=[card('ISQ-D05', **self.BAD), card('ISQ-D06', **self.BAD)])
        old, recent = self.work / 'ISQ-D05', self.work / 'ISQ-D06'
        long_ago = time.time() - pull.PRUNE_AGE - 60
        for p in [old, *old.rglob('*')]:
            os.utime(p, (long_ago, long_ago))
        loose = self.work / 'notes.txt'
        loose.write_text('kept')
        os.utime(loose, (long_ago, long_ago))
        code, text = self.go('--clean', drafts=[])
        self.assertEqual(code, 0, text)
        self.assertFalse(old.exists())
        self.assertTrue(recent.is_dir())
        self.assertTrue(loose.is_file())                          # only draft folders are pruned
        self.assertIn('deleted 1 draft folder(s) older than 24 hours: ISQ-D05', text)

    def test_without_clean_and_with_dry_run_nothing_is_pruned(self):
        self.go(drafts=[card('ISQ-D05', **self.BAD)])
        old = self.work / 'ISQ-D05'
        long_ago = time.time() - pull.PRUNE_AGE - 60
        for p in [old, *old.rglob('*')]:
            os.utime(p, (long_ago, long_ago))
        self.go(drafts=[])
        self.go('--clean', '--dry-run', drafts=[])
        self.assertTrue(old.is_dir())

    def test_nothing_outside_the_work_folder_is_ever_deleted(self):
        self.work.mkdir(parents=True)
        outside = Path(self.tmp.name) / 'outside'
        (outside / 'keep').mkdir(parents=True)
        (outside / 'keep' / 'file.txt').write_text('x')
        self.assertFalse(pull.remove_work_folder(self.work, outside / 'keep'))
        self.assertFalse(pull.remove_work_folder(self.work, self.work / '..' / 'outside' / 'keep'))
        self.assertFalse(pull.remove_work_folder(self.work, self.work))
        self.assertFalse(pull.remove_work_folder(self.work, self.work / 'missing'))
        nested = self.work / 'ISQ-D01' / 'inner'
        nested.mkdir(parents=True)
        self.assertFalse(pull.remove_work_folder(self.work, nested))      # only folders directly inside it
        link = self.work / 'ISQ-LINK'
        try:
            link.symlink_to(outside / 'keep', target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest('symlinks are not allowed here')
        self.assertFalse(pull.remove_work_folder(self.work, link))
        long_ago = time.time() - pull.PRUNE_AGE - 60
        for p in (outside / 'keep', outside / 'keep' / 'file.txt'):
            os.utime(p, (long_ago, long_ago))
        if os.utime in os.supports_follow_symlinks:      # Windows cannot date a link itself; the rest still holds there
            os.utime(link, (long_ago, long_ago), follow_symlinks=False)
        self.assertEqual(pull.prune_old(self.work, now=time.time() + 2 * pull.PRUNE_AGE), ['ISQ-D01'])
        self.assertTrue((outside / 'keep' / 'file.txt').is_file())
        self.assertTrue(link.is_symlink())

