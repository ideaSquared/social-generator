"""Tests for migrate_sheet.py against an in-process fake of the app's campaign and external-post import endpoints.
No network and no real sheet content: every row here is invented."""
import contextlib, csv, io, json, os, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import migrate_sheet as ms

KEY = 'sp_import_SECRETSECRETSECRETSECRETSECRETSECRETSECRET'
BASE = '/api/v1/import'
WHO = {'organisation': {'name': 'Example'}, 'workspaces': [
    {'id': 'w1', 'name': 'Studio', 'timezone': 'Europe/London', 'scheduleSettingsSaved': True, 'brands': [
        {'id': 'b1', 'name': 'Alpha', 'accounts': []}, {'id': 'b2', 'name': 'Beta', 'accounts': []}]}]}
CAMPAIGN_HEAD = ['Campaign', 'Brand', 'Stage', 'Type', 'Status', 'Goal', "Who it's for", 'Main call to action', 'What to watch',
                 'Posts', 'Posted', 'First week']
POST_HEAD = ['Week / day', 'Brand', 'Campaign', 'Platform', 'Also post to', 'Format', 'Asset ID', 'Pillar', 'Title', 'Content',
             'Check before posting', 'Link', 'Scheduled for', 'Status']


def campaign(name='Spring push', brand='Alpha', stage='Awareness', type_='Always-on', status='In the plan', goal='Be seen'):
    return [name, brand, stage, type_, status, goal, 'Everyone', 'Visit us', 'Replies', '4', '2', '1']


def post(aid, status='Scheduled', brand='Alpha', platform='LinkedIn', also='Instagram', fmt='Text post', camp='Spring push',
         when='24/12/2026 09:00', week=''):
    return [week, brand, camp, platform, also, fmt, aid, 'Tips', f'Title {aid}', 'Words', '', '', when, status]


class FakeApp:
    def __init__(self):
        self.requests, self.campaigns, self.externals, self.posts, self.context_codes = [], {}, {}, {}, {}
        self.week1, self.refuse, self.forget = None, set(), set()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), self._handler())
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def close(self):
        self.server.shutdown(); self.server.server_close()

    def writes(self):
        return [r for r in self.requests if r[0] != 'GET']

    def context(self):
        brands = []
        for b in ('Alpha', 'Beta'):
            codes = [k for (br, k) in self.externals if br == b] + list(self.context_codes.get(b, []))
            brands.append({'id': b, 'name': b, 'ventureId': 'v1', 'venture': 'Studio', 'accounts': [], 'pillars': [], 'recent': [],
                           'campaignSuggestions': [], 'codes': codes,
                           'campaigns': [c for (br, _), c in self.campaigns.items() if br == b]})
        return {'ventures': [{'id': 'v1', 'name': 'Studio', 'timezone': 'Europe/London', 'scheduleWeek1Start': self.week1}], 'brands': brands}

    def _handler(self):
        app = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, status, body):
                raw = json.dumps(body).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)

            def fail(self, status, code, message):
                self.send(status, {'error': {'code': code, 'message': message}})

            def handle_any(self, method):
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                parts = urlsplit(self.path)
                path, query = parts.path, parse_qs(parts.query)
                app.requests.append((method, path, body))
                if self.headers.get('Authorization') != f'Bearer {KEY}':
                    return self.fail(401, 'unauthorized', 'bad key')
                if method == 'GET' and path == BASE + '/whoami':
                    return self.send(200, WHO)
                if method == 'GET' and path == BASE + '/context':
                    return self.send(200, app.context())
                if method == 'PUT' and path == BASE + '/campaigns':
                    k = (body['brand'], body['name'].lower())
                    old = app.campaigns.get(k)
                    new = dict(old or {'name': body['name'], 'stage': None, 'type': '', 'goal': '', 'audience': '', 'callToAction': '',
                                       'watchFor': ''}, **{f: v for f, v in body.items() if f != 'brand'})
                    outcome = 'created' if old is None else 'unchanged' if new == old else 'updated'
                    app.campaigns[k] = new
                    return self.send(201 if outcome == 'created' else 200, {'outcome': outcome, 'id': 'c1', 'name': body['name'], 'webPath': '/c/1'})
                if path.startswith(BASE + '/external-posts'):
                    if method == 'GET':
                        brand = query.get('brand', [''])[0]
                        return self.send(200, {'externalPosts': [dict(v, key=k) for (b, k), v in app.externals.items() if b == brand]})
                    key = unquote(path.rsplit('/', 1)[1])
                    if method == 'PUT':
                        if key in app.context_codes.get(body['brand'], []):
                            return self.fail(409, 'code_taken', 'A post or draft already uses this key.')
                        if key in app.refuse:
                            return self.fail(422, 'invalid', 'The app does not accept this record.')
                        old = app.externals.get((body['brand'], key))
                        rec = {f: v for f, v in body.items() if f != 'brand'}
                        outcome = 'created' if old is None else 'unchanged' if rec == old else 'updated'
                        if key not in app.forget:
                            app.externals[(body['brand'], key)] = rec
                        return self.send(201 if outcome == 'created' else 200, {'outcome': outcome, 'key': key})
                if path.startswith(BASE + '/posts/') or path.startswith(BASE + '/drafts/'):
                    return self.send(200, {'outcome': 'created'})
                self.fail(404, 'not_found', path)

            def do_GET(self): self.handle_any('GET')
            def do_PUT(self): self.handle_any('PUT')
            def do_DELETE(self): self.handle_any('DELETE')
            def do_POST(self): self.handle_any('POST')

        return H


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.app = FakeApp(); self.addCleanup(self.app.close)

    def sheets(self, campaigns, posts):
        for name, head, rows in (('campaigns.csv', CAMPAIGN_HEAD, campaigns), ('posts.csv', POST_HEAD, posts)):
            with open(self.dir / name, 'w', newline='', encoding='utf-8') as f:
                w = csv.writer(f); w.writerow(head); w.writerows(rows)

    def go(self, *flags, env=True, key=KEY):
        argv = ['--posts', str(self.dir / 'posts.csv'), '--campaigns', str(self.dir / 'campaigns.csv'), *flags]
        env = {'PUBLISHER_URL': self.app.url, 'PUBLISHER_IMPORT_KEY': key} if env is True else env
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            code = ms.main(argv, env=env, sleep=lambda s: None)
        text = o.getvalue() + e.getvalue()
        self.assertNotIn(key, text)
        return code, text

    def standard(self):
        self.sheets([campaign('Spring push'), campaign('Autumn push', stage='Conversion')],
                    [post('AL-S01'), post('AL-S02', platform='Instagram', also='', fmt='Stat card'), post('AL-D01', status='Draft')])


class DryRun(Base):
    def test_a_dry_run_only_reads(self):
        self.standard()
        code, text = self.go()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.app.writes(), [])
        self.assertTrue(all(r[0] == 'GET' for r in self.app.requests))
        self.assertIn('DRY RUN', text)
        self.assertIn('2 to create', text)
        self.assertIn('python publisher_push.py', text)
        self.assertIn('--only-status Draft', text)

    def test_missing_settings_exit_two(self):
        self.standard()
        self.assertEqual(self.go(env={})[0], 2)


class Apply(Base):
    def test_apply_creates_campaigns_then_external_posts(self):
        self.standard()
        code, text = self.go('--apply')
        self.assertEqual(code, 0, text)
        order = [(m, p.replace(BASE, '')) for m, p, _ in self.app.writes()]
        self.assertEqual(order, [('PUT', '/campaigns'), ('PUT', '/campaigns'), ('PUT', '/external-posts/AL-S01'),
                                 ('PUT', '/external-posts/AL-S02')])
        body = self.app.externals[('Alpha', 'AL-S01')]
        self.assertEqual((body['format'], body['platforms'], body['plannedDate'], body['campaign']),
                         ('text', ['LinkedIn', 'Instagram'], '2026-12-24', 'Spring push'))
        self.assertEqual(self.app.campaigns[('Alpha', 'spring push')]['stage'], 'awareness')
        self.assertEqual(self.app.campaigns[('Alpha', 'spring push')]['status'], 'planned')
        self.assertIn('The counts match.', text)

    def test_scheduled_rows_never_go_to_the_posts_endpoint(self):
        self.standard()
        self.go('--apply')
        self.assertEqual([r for r in self.app.requests if '/posts' in r[1] or '/drafts' in r[1]], [])
        self.assertNotIn('AL-D01', json.dumps([r[2] for r in self.app.requests]))

    def test_any_status_other_than_draft_is_recorded_as_external(self):
        self.sheets([campaign()], [post('AL-P01', status='Posted'), post('AL-P02', status='')])
        code, text = self.go('--apply')
        self.assertIn(('Alpha', 'AL-P01'), self.app.externals)
        self.assertNotIn(('Alpha', 'AL-P02'), self.app.externals)
        self.assertIn('no Status', text)

    def test_the_second_apply_changes_nothing(self):
        self.standard()
        self.go('--apply')
        code, text = self.go('--apply')
        self.assertEqual(code, 0, text)
        self.assertIn('Campaigns: 2 unchanged', text)
        self.assertIn('External posts: 2 unchanged', text)
        self.assertNotIn('created', text.split('RESULTS')[1])

    def test_a_changed_row_is_updated(self):
        self.standard(); self.go('--apply')
        self.sheets([campaign(goal='Be seen more'), campaign('Autumn push', stage='Conversion')], [post('AL-S01', when='25/12/2026')])
        code, text = self.go('--apply')
        self.assertIn('1 to update', text)
        self.assertEqual(self.app.externals[('Alpha', 'AL-S01')]['plannedDate'], '2026-12-25')

    def test_week_and_day_use_the_week_one_start_when_the_app_knows_it(self):
        self.app.week1 = '2026-12-07'
        self.sheets([campaign()], [post('AL-W01', when='', week='Week 2 · Wed')])
        self.go('--apply')
        self.assertEqual(self.app.externals[('Alpha', 'AL-W01')]['plannedDate'], '2026-12-16')


class Skips(Base):
    def test_an_unknown_brand_is_skipped_and_listed_not_an_error(self):
        self.sheets([campaign(), campaign('Solo', brand='Personal')], [post('AL-S01'), post('PE-S01', brand='Personal')])
        code, text = self.go('--apply')
        self.assertEqual(code, 0, text)
        self.assertIn("the brand 'Personal' is not in the app", text)
        self.assertEqual(list(self.app.externals), [('Alpha', 'AL-S01')])
        self.assertEqual(len(self.app.campaigns), 1)

    def test_empty_asset_id_text_only_and_no_platform_are_listed(self):
        self.sheets([campaign()], [post(''), post('Text only'), post('AL-N01', platform='', also=''), post('AL-S01')])
        code, text = self.go('--apply')
        self.assertEqual(code, 0, text)
        self.assertIn('no Asset ID', text)
        self.assertIn('AL-N01: no platform', text)
        self.assertEqual(list(self.app.externals), [('Alpha', 'AL-S01')])

    def test_a_code_already_used_by_a_post_is_not_possible_and_not_sent(self):
        self.app.context_codes['Alpha'] = ['AL-S01']
        self.sheets([campaign()], [post('AL-S01')])
        code, text = self.go('--apply')
        self.assertIn('already has a post or draft', text)
        self.assertEqual(self.app.externals, {})


class Mapping(Base):
    def test_an_unmapped_stage_is_reported_and_that_campaign_is_not_sent(self):
        self.sheets([campaign('Odd one', stage='Sideways'), campaign('Fine one')], [])
        code, text = self.go('--apply')
        self.assertEqual(code, 1)
        self.assertIn("Stage 'Sideways' is not in the mapping table", text)
        self.assertEqual([k[1] for k in self.app.campaigns], ['fine one'])

    def test_stages_the_app_does_not_have_are_left_empty_and_listed_without_error(self):
        self.sheets([campaign('Loyal', stage='Advocacy'), campaign('Keep', stage='Retention'), campaign('Up', stage='Conversion')], [])
        code, text = self.go('--apply')
        self.assertEqual(code, 0, text)
        self.assertIn('Stage not supported by the app (left empty): 2', text)
        self.assertIsNone(self.app.campaigns[('Alpha', 'loyal')]['stage'])
        self.assertEqual(self.app.campaigns[('Alpha', 'up')]['stage'], 'conversion')

    def test_the_type_word_is_sent_unchanged_up_to_sixty_characters(self):
        self.sheets([campaign('A', type_='Direct ask'), campaign('B', type_='x' * 61)], [])
        code, text = self.go('--apply')
        self.assertEqual(self.app.campaigns[('Alpha', 'a')]['type'], 'Direct ask')
        self.assertIn('Type is 61 characters', text)
        self.assertEqual(code, 1)

    def test_in_the_plan_is_planned_and_adds_nothing_to_watch_for(self):
        for word in ('In the plan', 'in the plan.', ''):
            self.app.campaigns.clear()
            self.sheets([campaign(status=word)], [])
            self.go('--apply')
            c = self.app.campaigns[('Alpha', 'spring push')]
            self.assertEqual((c['status'], c['watchFor']), ('planned', 'Replies'), word)

    def test_other_status_text_is_planned_and_kept_in_watch_for_once(self):
        self.sheets([campaign(status='Written, not scheduled. December only.')], [])
        self.go('--apply')
        c = self.app.campaigns[('Alpha', 'spring push')]
        self.assertEqual(c['status'], 'planned')
        self.assertEqual(c['watchFor'], 'Replies\nSheet status: Written, not scheduled. December only.')
        code, text = self.go('--apply')
        self.assertIn('Campaigns: 1 unchanged', text)
        self.assertEqual(self.app.campaigns[('Alpha', 'spring push')]['watchFor'].count('Sheet status:'), 1)

    def test_a_status_line_is_cut_to_the_field_limit(self):
        self.sheets([campaign(status='y' * 1500)], [])
        self.go('--apply')
        self.assertEqual(len(self.app.campaigns[('Alpha', 'spring push')]['watchFor']), 1000)

    def test_a_long_title_is_cut_with_an_ellipsis_and_listed(self):
        row = post('AL-L01'); row[8] = 'T' * 130
        self.sheets([campaign()], [row])
        code, text = self.go('--apply')
        title = self.app.externals[('Alpha', 'AL-L01')]['title']
        self.assertEqual((len(title), title[-1]), (120, '\u2026'))
        self.assertIn('AL-L01: the title is over 120 characters', text)

    def test_an_empty_platform_uses_also_post_to(self):
        self.sheets([campaign()], [post('AL-E01', platform='', also='Instagram, X')])
        self.go('--apply')
        self.assertEqual(self.app.externals[('Alpha', 'AL-E01')]['platforms'], ['Instagram', 'X'])


class CountCheck(Base):
    def test_a_failed_count_check_gives_a_non_zero_exit(self):
        self.standard()
        self.app.forget = {'AL-S02'}          # the app says "created" but does not keep it
        code, text = self.go('--apply')
        self.assertEqual(code, 1)
        self.assertIn('Scheduled rows not recorded in the app: AL-S02', text)

    def test_a_refused_item_gives_a_non_zero_exit_and_the_rest_carry_on(self):
        self.standard()
        self.app.refuse = {'AL-S01'}
        code, text = self.go('--apply')
        self.assertEqual(code, 1)
        self.assertIn('AL-S01  refused', text)
        self.assertIn(('Alpha', 'AL-S02'), self.app.externals)

    def test_final_check_requires_the_draft_rows_to_be_in_the_app(self):
        self.standard(); self.go('--apply')
        before = len(self.app.requests)
        code, text = self.go('--final-check')
        self.assertEqual(code, 1)
        self.assertIn('Draft rows not in the app yet: AL-D01', text)
        self.assertTrue(all(r[0] == 'GET' for r in self.app.requests[before:]))
        self.app.context_codes['Alpha'] = ['AL-D01']
        code, text = self.go('--final-check')
        self.assertEqual(code, 0, text)

    def test_a_bad_key_stops_with_a_plain_message(self):
        self.standard()
        code, text = self.go('--apply', key='sp_import_WRONGWRONGWRONGWRONGWRONGWRONGWRONGWRONG')
        self.assertEqual(code, 1)
        self.assertIn('401', text)


if __name__ == '__main__':
    unittest.main()
