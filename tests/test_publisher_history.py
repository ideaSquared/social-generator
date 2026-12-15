"""Tests for what the owner already scheduled or posted by hand (the "Post - ..." tabs): reading the tabs, the UK time, and what
publisher_push.py sends as handledOutside. No network: the same fake app as test_publisher_push.py, and tab fixtures in a folder."""
import csv, datetime, io, json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import publisher_push as pp
from test_publisher_push import Base, CARD, CAROUSEL_IG, VIDEO, TEXT, KEY

TAB_HEAD = ['Post code', 'Schedule for (UK time)', 'Status', 'Brand, and accounts to tick', 'Post name',
            'STEP 1 · Open Meta Business Suite', 'STEP 2 · Copy this text into the caption box', 'Text length',
            'STEP 3 · Schedule it for the date and time in column B. Then type Yes here', 'Row']


def tab_row(code, when, done, n=2):
    return [code, when, 'Scheduled', 'ideaSquared', 'A post', '', 'caption', 'OK', done, str(n)]


def utc(*args):
    return datetime.datetime(*args, tzinfo=datetime.timezone.utc)


class UkTime(unittest.TestCase):
    def test_a_winter_date_is_the_same_time_in_utc(self):
        self.assertEqual(pp.parse_uk_time('Mon 30 Nov 2026, 12:00'), utc(2026, 11, 30, 12, 0))

    def test_a_summer_date_is_an_hour_earlier_in_utc(self):
        self.assertEqual(pp.parse_uk_time('Mon 1 Jun 2026, 12:00'), utc(2026, 6, 1, 11, 0))

    def test_the_change_of_clocks_is_followed_exactly(self):
        self.assertEqual(pp.parse_uk_time('Sat 28 Mar 2026, 12:00'), utc(2026, 3, 28, 12, 0))      # GMT the day before
        self.assertEqual(pp.parse_uk_time('Sun 29 Mar 2026, 12:00'), utc(2026, 3, 29, 11, 0))      # BST from 01:00 UTC
        self.assertEqual(pp.parse_uk_time('Sat 24 Oct 2026, 12:00'), utc(2026, 10, 24, 11, 0))     # BST the day before
        self.assertEqual(pp.parse_uk_time('Sun 25 Oct 2026, 12:00'), utc(2026, 10, 25, 12, 0))     # GMT again

    def test_a_time_that_does_not_exist_is_refused_and_one_that_happens_twice_is_the_first(self):
        with self.assertRaisesRegex(ValueError, 'does not exist in UK time'):
            pp.parse_uk_time('Sun 29 Mar 2026, 01:30')
        self.assertEqual(pp.parse_uk_time('Sun 25 Oct 2026, 01:30'), utc(2026, 10, 25, 0, 30))

    def test_the_weekday_is_optional_but_must_be_right_when_given(self):
        self.assertEqual(pp.parse_uk_time('30 Nov 2026, 12:00'), utc(2026, 11, 30, 12, 0))
        with self.assertRaisesRegex(ValueError, 'is a Monday, not a Tue'):
            pp.parse_uk_time('Tue 30 Nov 2026, 12:00')

    def test_anything_else_is_refused_with_the_text(self):
        for bad in ('', 'tomorrow', '2026-11-30 12:00', 'Mon 31 Nov 2026, 12:00', 'Mon 30 Foo 2026, 12:00', 'Mon 30 Nov 2026, 25:00'):
            with self.assertRaises(ValueError, msg=bad):
                pp.parse_uk_time(bad)


class Tabs(unittest.TestCase):
    """Reading the four tabs, from a dict of tab name -> CSV text."""
    def reader(self, **tabs):
        texts = {}
        for name, rows in tabs.items():
            buf = io.StringIO()
            csv.writer(buf).writerows(rows)
            texts[name] = buf.getvalue()

        def read(tab):
            if tab not in texts:
                raise pp.TabMissing(tab)
            return texts[tab]
        return read

    def four(self, **override):
        base = {'Post - LinkedIn': [TAB_HEAD], 'Post - X': [TAB_HEAD], 'Post - Facebook_Instagram': [TAB_HEAD], 'Post - TikTok': [TAB_HEAD]}
        base.update(override)
        return self.reader(**base)

    def test_yes_in_any_case_with_spaces_is_handled_and_nothing_else_is(self):
        history = pp.read_history(self.four(**{'Post - LinkedIn': [
            TAB_HEAD, tab_row('A-1', 'Mon 30 Nov 2026, 12:00', 'Yes'), tab_row('A-2', 'Mon 30 Nov 2026, 12:00', '  yes '),
            tab_row('A-3', 'Mon 30 Nov 2026, 12:00', 'YES'), tab_row('A-4', 'Mon 30 Nov 2026, 12:00', 'No'),
            tab_row('A-5', 'Mon 30 Nov 2026, 12:00', ''), tab_row('A-6', 'Mon 30 Nov 2026, 12:00', 'Yes please'),
            tab_row('A-7', 'Mon 30 Nov 2026, 12:00', 'Scheduled')]}))
        self.assertEqual(sorted(history.by_code), ['a-1', 'a-2', 'a-3'])
        self.assertEqual(history.rows, 3)
        self.assertEqual(history.problems, {})

    def test_the_facebook_and_instagram_tab_covers_both_accounts(self):
        history = pp.read_history(self.four(**{'Post - Facebook_Instagram': [TAB_HEAD, tab_row('A-1', 'Mon 1 Jun 2026, 12:00', 'Yes', 2)]}))
        handled = history.by_code['a-1']
        self.assertEqual(sorted(handled), ['Facebook', 'Instagram'])
        self.assertEqual(handled['Instagram'].at, utc(2026, 6, 1, 11, 0))
        self.assertEqual((handled['Instagram'].tab, handled['Instagram'].row), ('Post - Facebook_Instagram', 2))

    def test_columns_are_found_by_the_start_of_their_heading_whatever_the_order(self):
        head = ['Row', 'STEP 3 · done? type Yes', 'Brand', 'Schedule for (UK time, please)', 'Post code']
        history = pp.read_history(self.four(**{'Post - X': [head, ['2', 'yes', 'b', 'Mon 30 Nov 2026, 12:00', 'A-1']]}))
        self.assertEqual(history.by_code['a-1']['X'].at, utc(2026, 11, 30, 12, 0))

    def test_a_missing_tab_stops_everything_with_its_name(self):
        with self.assertRaises(pp.TabProblem) as e:
            pp.read_history(self.reader(**{'Post - LinkedIn': [TAB_HEAD], 'Post - X': [TAB_HEAD], 'Post - Facebook_Instagram': [TAB_HEAD]}))
        self.assertEqual(str(e.exception), 'The sheet has no tab called "Post - TikTok". Check its name (it must be exactly that).')

    def test_a_missing_column_stops_everything_with_its_name(self):
        short = [['Post code', 'Schedule for (UK time)', 'Status'], ['A-1', 'Mon 30 Nov 2026, 12:00', 'Scheduled']]
        with self.assertRaises(pp.TabProblem) as e:
            pp.read_history(self.four(**{'Post - X': short}))
        self.assertEqual(str(e.exception), 'The tab "Post - X" has no column whose heading starts "STEP 3" (looked at its first row).')

    def test_an_empty_tab_stops_everything(self):
        with self.assertRaisesRegex(pp.TabProblem, 'The tab "Post - X" is empty'):
            pp.read_history(self.four(**{'Post - X': []}))

    def test_a_yes_with_a_time_that_cannot_be_read_is_a_problem_with_its_row_and_is_not_handled(self):
        history = pp.read_history(self.four(**{'Post - TikTok': [
            TAB_HEAD, tab_row('A-1', 'sometime soon', 'Yes'), tab_row('A-2', '', 'Yes'), tab_row('A-3', 'Mon 30 Nov 2026, 12:00', 'Yes')]}))
        self.assertEqual(sorted(history.by_code), ['a-3'])
        self.assertEqual(history.problems['a-1'], ['"Post - TikTok" row 2 says Yes, but \'sometime soon\' is not a date and time like '
                                                    '"Mon 30 Nov 2026, 12:00", so the post was not sent'])
        self.assertIn('row 3 says Yes, but "Schedule for" is empty', history.problems['a-2'][0])

    def test_a_no_with_a_bad_time_is_ignored(self):
        history = pp.read_history(self.four(**{'Post - X': [TAB_HEAD, tab_row('A-1', 'garbage', 'No')]}))
        self.assertEqual((history.by_code, history.problems), ({}, {}))

    def test_two_yes_rows_for_one_code_must_agree(self):
        history = pp.read_history(self.four(**{'Post - X': [
            TAB_HEAD, tab_row('A-1', 'Mon 30 Nov 2026, 12:00', 'Yes'), tab_row('A-1', 'Mon 30 Nov 2026, 12:00', 'Yes'),
            tab_row('A-2', 'Mon 30 Nov 2026, 12:00', 'Yes'), tab_row('A-2', 'Tue 1 Dec 2026, 12:00', 'Yes')]}))
        self.assertIn('a-1', history.by_code)
        self.assertIn('two rows with different times', history.problems['a-2'][0])


class FakeSession:
    """Stands in for the Google session automate.py makes: answers the Sheets API values call, as Google does."""
    def __init__(self, tabs):
        self.tabs, self.urls = tabs, []

    def get(self, url, timeout=None):
        import urllib.parse
        self.urls.append(url)
        tab = urllib.parse.unquote(url.split('/values/')[1].split('?')[0])
        if tab not in self.tabs:
            return type('R', (), {'status_code': 400, 'raise_for_status': lambda self: None, 'json': lambda self: {}})()
        return type('R', (), {'status_code': 200, 'raise_for_status': lambda self: None,
                              'json': lambda self, v=self.tabs[tab]: {'values': v}})()


class SheetReader(unittest.TestCase):
    def test_the_tabs_are_read_through_the_same_sheets_call_as_automate_py(self):
        rows = [TAB_HEAD, tab_row('A-1', 'Mon 30 Nov 2026, 12:00', 'Yes')[:-1]]       # the API drops trailing blanks: a ragged row
        session = FakeSession({name: rows for name in pp.POST_TABS})
        read = pp.tab_reader_for({'SHEET_ID': 'abc', 'GOOGLE_CREDENTIALS': 'key.json'}, session=session)
        history = pp.read_history(read)
        self.assertEqual(sorted(history.by_code['a-1']), ['Facebook', 'Instagram', 'LinkedIn', 'TikTok', 'X'])
        self.assertTrue(all('/spreadsheets/abc/values/Post%20-%20' in u for u in session.urls))

    def test_a_tab_google_does_not_know_is_a_missing_tab(self):
        session = FakeSession({'Post - LinkedIn': [TAB_HEAD]})
        read = pp.tab_reader_for({'SHEET_ID': 'abc', 'GOOGLE_CREDENTIALS': 'key.json'}, session=session)
        with self.assertRaisesRegex(pp.TabProblem, 'The sheet has no tab called "Post - X"'):
            pp.read_history(read)

    def test_without_settings_or_a_folder_there_is_no_reader(self):
        self.assertIsNone(pp.tab_reader_for({}))
        self.assertIsNone(pp.tab_reader_for({'SHEET_CSV_URL': 'https://example.test/x.csv'}))


class Sending(Base):
    """Rows from test_publisher_push.py (ISQ-S01 card: LinkedIn + Instagram; ISQ-C01 carousel: LinkedIn, Instagram, Facebook;
    CG-V01 video: TikTok + Instagram; ADS-T01 text: Facebook) and tab fixtures in a folder."""
    def setUp(self):
        super().setUp()
        self.tabs = self.dir / 'tabs'
        self.tabs.mkdir()
        self.write_tabs()

    def write_tabs(self, **rows):
        names = {'LinkedIn': 'Post - LinkedIn', 'X': 'Post - X', 'FacebookInstagram': 'Post - Facebook_Instagram', 'TikTok': 'Post - TikTok'}
        for short, tab in names.items():
            with open(self.tabs / f'{tab}.csv', 'w', newline='', encoding='utf-8') as f:
                csv.writer(f).writerows([TAB_HEAD, *rows.get(short, [])])

    def run_main(self, *args, **kw):
        return self.go('--post-tabs', str(self.tabs), *args, **kw)

    def sent(self):
        return {r['path'].rsplit('/', 1)[1]: json.loads(r['body']) for r in self.app.of('PUT', '/api/v1/import/posts/')}

    def uploads(self):
        return [r for r in self.app.requests if r['method'] == 'POST' and r['path'].startswith('/api/v1/import/media')]

    # ---- what is sent
    def test_a_row_whose_platforms_are_all_handled_needs_no_files_and_uploads_none(self):
        self.sheet(CARD, CAROUSEL_IG)                                     # nothing is packaged: no pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')],
                        FacebookInstagram=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'yes')])
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        body = self.sent()['ISQ-S01']
        self.assertEqual(body['handledOutside'], [{'platform': 'Instagram', 'at': '2026-11-30T12:00:00Z'},
                                                  {'platform': 'LinkedIn', 'at': '2026-11-30T12:00:00Z'}])
        self.assertEqual([v['platform'] for v in body['variants']], ['LinkedIn', 'Instagram'])
        self.assertNotIn('mediaAssetId', body)
        self.assertEqual(self.uploads(), [])
        self.assertIn('1 post: 1 fully handled outside, 0 partly, 0 for the app', out)
        self.assertNotIn('ISQ-C01', self.sent())                            # not packaged, nothing handled: skipped as before
        self.assertIn('ISQ-C01  skipped: not packaged', out)

    def test_the_times_follow_the_clocks(self):
        self.sheet(CARD)
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 1 Jun 2026, 12:00', 'Yes')],
                        FacebookInstagram=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        self.run_main()
        self.assertEqual(self.sent()['ISQ-S01']['handledOutside'], [{'platform': 'Instagram', 'at': '2026-11-30T12:00:00Z'},
                                                                    {'platform': 'LinkedIn', 'at': '2026-06-01T11:00:00Z'}])

    def test_a_code_with_yes_on_one_platform_only_sends_that_one_and_the_rest_as_usual(self):
        self.sheet(CARD)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        body = self.sent()['ISQ-S01']
        self.assertEqual(body['handledOutside'], [{'platform': 'LinkedIn', 'at': '2026-11-30T12:00:00Z'}])
        self.assertEqual([v['platform'] for v in body['variants']], ['LinkedIn', 'Instagram'])
        self.assertIn('mediaAssetId', body)                                  # the app still posts Instagram, so its image goes
        self.assertEqual(len(self.uploads()), 1)
        self.assertIn('1 post: 0 fully handled outside, 1 partly, 0 for the app', out)

    def test_a_row_with_no_yes_is_sent_exactly_as_before(self):
        self.sheet(CARD)
        self.pack_all()
        self.run_main()
        self.assertNotIn('handledOutside', self.sent()['ISQ-S01'])

    def test_a_yes_for_a_platform_the_post_does_not_have_is_ignored_for_that_platform(self):
        self.sheet(CARD)                                                     # LinkedIn + Instagram, no Facebook
        self.write_tabs(FacebookInstagram=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        self.pack_all()
        self.run_main()
        self.assertEqual(self.sent()['ISQ-S01']['handledOutside'], [{'platform': 'Instagram', 'at': '2026-11-30T12:00:00Z'}])

    def test_a_row_in_a_post_tab_that_is_not_in_social_posts_is_reported_and_sends_nothing(self):
        self.sheet(CARD)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-X99', 'Mon 30 Nov 2026, 12:00', 'Yes', 7)])
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertIn('warning: isq-x99 says Yes in "Post - LinkedIn" (row 2) but there is no post with that code in the Social posts tab',
                      out)
        self.assertEqual(list(self.sent()), ['ISQ-S01'])

    def test_a_yes_with_an_unreadable_time_stops_that_post_from_being_sent_at_all(self):
        self.sheet(CARD, TEXT)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'next Tuesday', 'Yes', 5)])
        code, out = self.run_main()
        self.assertEqual(list(self.sent()), ['ADS-T01'])                     # the other post still goes
        self.assertIn("ISQ-S01  skipped: \"Post - LinkedIn\" row 2 says Yes, but 'next Tuesday' is not a date and time", out)

    def test_a_missing_tab_sends_nothing_and_says_which(self):
        self.sheet(CARD)
        self.pack_all()
        (self.tabs / 'Post - TikTok.csv').unlink()
        code, out = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn('The sheet has no tab called "Post - TikTok". Check its name (it must be exactly that). Nothing was sent.', out)
        self.assertEqual(self.app.of('PUT'), [])
        self.assertEqual(self.app.of('GET', '/api/v1/import/whoami'), [])

    def test_check_does_not_read_the_tabs(self):
        self.sheet(CARD)
        (self.tabs / 'Post - TikTok.csv').unlink()
        code, out = self.run_main('--check')
        self.assertEqual(code, 0, out)
        self.assertNotIn('Post - TikTok', out)

    def test_without_a_way_to_read_the_tabs_a_real_send_refuses_and_sends_nothing(self):
        self.sheet(CARD)
        self.pack_all()
        code, out = self.go(no_history=False)
        self.assertEqual(code, 2, out)
        self.assertIn('error: the Post tabs could not be read (set SHEET_ID and GOOGLE_CREDENTIALS, or pass --post-tabs DIR). '
                      'Without them, posts you already scheduled or posted by hand would be sent as ordinary posts, and the app '
                      'could post them again. Nothing was sent. To send without them on purpose, add --no-history.', out)
        self.assertEqual(self.app.requests, [])                              # not even whoami
        # A dry run still shows what would go, and says a real run will refuse.
        code, out = self.go('--dry-run', no_history=False)
        self.assertEqual(code, 0, out)
        self.assertIn('warning: the Post tabs were not read', out)
        self.assertIn('A real run will refuse to send without them', out)
        self.assertEqual(self.app.requests, [])
        # --check needs no tabs.
        code, out = self.go('--check', no_history=False)
        self.assertNotIn('Post tabs', out)
        # --no-history sends on purpose, as before, with no warning.
        code, out = self.go('--no-history', no_history=False)
        self.assertEqual(code, 0, out)
        self.assertNotIn('Post tabs', out)
        self.assertNotIn('handledOutside', self.sent()['ISQ-S01'])

    # ---- history only
    def test_history_only_sends_just_the_rows_with_a_yes_and_no_files(self):
        self.sheet(CARD, CAROUSEL_IG, VIDEO)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')],
                        TikTok=[tab_row('CG-V01', 'Mon 30 Nov 2026, 12:00', 'Yes')],
                        FacebookInstagram=[tab_row('CG-V01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        code, out = self.run_main('--history-only')
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(self.sent()), ['CG-V01', 'ISQ-S01'])        # ISQ-C01 has no Yes
        self.assertEqual(self.uploads(), [])
        self.assertEqual([r['path'] for r in self.app.requests if 'video' in r['path']], [])
        self.assertIn('2 posts: 1 fully handled outside, 1 partly, 0 for the app', out)

    def test_history_only_needs_a_way_to_read_the_tabs(self):
        self.sheet(CARD)
        code, out = self.go('--history-only', no_history=False)
        self.assertEqual(code, 2)
        self.assertIn('--history-only needs the Post tabs', out)

    def test_a_full_run_after_history_only_sends_the_files_once(self):
        self.sheet(CARD)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        self.run_main('--history-only')
        self.assertNotIn('mediaAssetId', self.sent()['ISQ-S01'])
        code, out = self.run_main()
        self.assertIn('ISQ-S01  updated', out)
        self.assertIn('mediaAssetId', self.sent()['ISQ-S01'])
        self.assertEqual(len(self.uploads()), 1)

    # ---- dry run
    def test_dry_run_says_per_post_what_is_handled_and_what_the_app_posts_with_totals(self):
        self.sheet(CARD, CAROUSEL_IG, TEXT)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 1 Jun 2026, 12:00', 'Yes')],
                        FacebookInstagram=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes'),
                                           tab_row('ISQ-C01', 'Mon 30 Nov 2026, 12:00', 'Yes')],
                        X=[])
        code, out = self.run_main('--dry-run', env={})
        self.assertEqual(code, 0, out)
        self.assertEqual(self.app.requests, [])
        self.assertIn('3 posts: 1 fully handled outside, 1 partly, 1 for the app', out)
        self.assertIn('ISQ-S01  brand=ideaSquared', out)
        self.assertIn('    handled outside the app: LinkedIn Mon 1 Jun 2026, 12:00 UK (2026-06-01T11:00:00Z); '
                      'Instagram Mon 30 Nov 2026, 12:00 UK (2026-11-30T12:00:00Z)', out)
        self.assertIn('    the app will post: nothing', out)
        self.assertIn('    no files sent', out)
        self.assertIn('    handled outside the app: Facebook Mon 30 Nov 2026, 12:00 UK (2026-11-30T12:00:00Z); '
                      'Instagram Mon 30 Nov 2026, 12:00 UK (2026-11-30T12:00:00Z)', out)
        self.assertIn('    the app will post: LinkedIn', out)
        self.assertIn('    handled outside the app: nothing', out)

    # ---- the state file and the fingerprint
    def test_the_same_yes_sent_again_is_unchanged_and_not_sent(self):
        self.sheet(CARD)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        self.run_main()
        puts = len(self.app.of('PUT', '/api/v1/import/posts/'))
        code, out = self.run_main()
        self.assertIn('ISQ-S01  unchanged', out)
        self.assertEqual(len(self.app.of('PUT', '/api/v1/import/posts/')), puts)

    def test_adding_a_yes_or_changing_its_time_sends_the_post_again(self):
        self.sheet(CARD)
        self.pack_all()
        self.run_main()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        self.assertIn('ISQ-S01  updated', self.run_main()[1])
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Tue 1 Dec 2026, 12:00', 'Yes')])
        self.assertIn('ISQ-S01  updated', self.run_main()[1])
        self.assertEqual(self.sent()['ISQ-S01']['handledOutside'], [{'platform': 'LinkedIn', 'at': '2026-12-01T12:00:00Z'}])

    def test_removing_a_yes_sends_the_post_again_and_says_the_app_keeps_it_handled(self):
        self.sheet(CARD)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        self.run_main()
        self.write_tabs()
        code, out = self.run_main()
        self.assertIn('ISQ-S01  updated', out)
        self.assertIn('LinkedIn no longer say Yes in the sheet. The app keeps them as handled outside and will not post them', out)
        self.assertNotIn('handledOutside', self.sent()['ISQ-S01'])
        state = json.loads((self.out / '.publisher.json').read_text())
        self.assertNotIn('handled', state['posts']['ISQ-S01'])

    def test_the_state_file_remembers_which_platforms_were_handled(self):
        self.sheet(CARD)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Mon 30 Nov 2026, 12:00', 'Yes')])
        self.run_main()
        state = json.loads((self.out / '.publisher.json').read_text())
        self.assertEqual(state['posts']['ISQ-S01']['handled'], ['LinkedIn'])


ENGINE_HEAD = ['Asset ID', 'Brand', 'Week / day', 'Post date', 'Platform']


class Dates(Tabs):
    """The day the sheet shows for each post: the Engine tab's "Post date", else the Post tabs' "Schedule for"."""
    def test_a_sheets_serial_number_or_a_written_date_is_a_day(self):
        self.assertEqual(pp.sheet_day('46356'), '2026-11-30')                  # Mon 30 Nov 2026
        self.assertEqual(pp.sheet_day('46356.5'), '2026-11-30')                # a time of day in the serial is ignored
        self.assertEqual(pp.sheet_day('Mon 30 Nov 2026, 12:00'), '2026-11-30')
        self.assertEqual(pp.sheet_day('30/11/2026'), '2026-11-30')
        self.assertIsNone(pp.sheet_day(''))
        self.assertIsNone(pp.sheet_day('soon'))

    def test_the_engine_headings_may_be_below_the_first_row(self):
        text = 'Engine, hidden\n\n' + ','.join(ENGINE_HEAD) + '\nISQ-S01,ideaSquared,Week 3 · Tue,46356,LinkedIn\n'
        self.assertEqual(pp.engine_dates(text), {'isq-s01': {'2026-11-30'}})
        with self.assertRaisesRegex(pp.TabProblem, 'no row with the headings "Asset ID" and "Post date"'):
            pp.engine_dates('Asset ID,Week\nA,1\n')

    def test_the_engine_comes_first_and_the_post_tabs_fill_the_gaps(self):
        read = self.four(**{'Engine': [ENGINE_HEAD, ['A-1', 'b', 'Week 1 · Mon', '46356', 'X'],
                                       ['A-3', 'b', '', '46357', 'X'], ['A-3', 'b', '', '46358', 'LinkedIn']],
                            'Post - X': [TAB_HEAD, tab_row('A-1', 'Tue 1 Dec 2026, 12:00', ''),
                                         tab_row('A-2', 'Wed 2 Dec 2026, 09:00', ''), tab_row('A-3', 'Fri 4 Dec 2026, 09:00', '')]})
        dates = pp.read_dates(read)
        self.assertTrue(dates.engine)
        self.assertEqual(dates.get('A-1'), '2026-11-30'); self.assertEqual(dates.source['a-1'], pp.ENGINE_WORDS)
        self.assertEqual(dates.get('A-2'), '2026-12-02'); self.assertEqual(dates.source['a-2'], pp.POST_TAB_WORDS)
        self.assertEqual(dates.get('A-3'), '2026-12-04')                          # two days in the Engine: not used
        self.assertIn('more than one day (2026-12-01, 2026-12-02)', dates.notes['a-3'][0])

    def test_without_an_engine_tab_the_post_tabs_give_the_day_and_disagreeing_tabs_give_the_earliest(self):
        read = self.four(**{'Post - X': [TAB_HEAD, tab_row('A-1', 'Tue 1 Dec 2026, 12:00', '')],
                            'Post - LinkedIn': [TAB_HEAD, tab_row('A-1', 'Mon 30 Nov 2026, 18:00', '')]})
        dates = pp.read_dates(read)
        self.assertFalse(dates.engine)
        self.assertEqual(dates.get('a-1'), '2026-11-30')
        self.assertIn('different days (2026-11-30, 2026-12-01); the earliest was sent', dates.notes['a-1'][0])

    def test_missing_tabs_give_no_dates_and_raise_nothing(self):
        self.assertEqual(pp.read_dates(self.reader()).by_code, {})


class SendingDates(Base):
    """Planned dates from the sheet, sent as plannedDate so the app needs no week 1."""
    write_tabs, run_main, sent = Sending.write_tabs, Sending.run_main, Sending.sent

    def setUp(self):
        super().setUp()
        self.tabs = self.dir / 'tabs'
        self.tabs.mkdir()
        self.write_tabs()

    def engine(self, *rows):
        with open(self.tabs / 'Engine.csv', 'w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows([ENGINE_HEAD, *rows])

    def test_the_engine_date_is_sent_as_planned_date_instead_of_the_week_and_day(self):
        self.sheet(CARD, TEXT)
        self.pack_all()
        self.engine(['ISQ-S01', 'ideaSquared', 'Week 3 · Tue', '46356', 'LinkedIn'])
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        body = self.sent()['ISQ-S01']
        self.assertEqual(body['plannedDate'], '2026-11-30')
        self.assertNotIn('plannedWeek', body); self.assertNotIn('plannedWeekday', body)
        self.assertEqual(self.sent()['ADS-T01']['plannedDate'], '2026-12-24')     # no Engine row: its "Scheduled for", as before
        self.assertIn('Planned dates for 2 rows: 1 from the Engine tab\'s "Post date"; 1 from "Scheduled for"', out)

    def test_without_an_engine_row_the_post_tab_day_is_sent(self):
        self.sheet(CARD)
        self.pack_all()
        self.write_tabs(LinkedIn=[tab_row('ISQ-S01', 'Tue 1 Dec 2026, 12:00', '')])
        self.run_main()
        self.assertEqual(self.sent()['ISQ-S01']['plannedDate'], '2026-12-01')

    def test_dry_run_shows_the_date_and_where_it_came_from_and_flags_a_past_one(self):
        self.sheet(CARD, CAROUSEL_IG)
        self.pack_all()
        self.engine(['ISQ-S01', 'ideaSquared', 'Week 3 · Tue', '46356', 'LinkedIn'], ['ISQ-C01', 'ideaSquared', '', '2020-01-06', 'X'])
        code, out = self.run_main('--dry-run', env={})
        self.assertEqual(code, 0, out)
        self.assertIn('ISQ-S01  brand=ideaSquared  campaign=Spring launch  format=card  slot=2026-11-30 (from the Engine tab\'s '
                      '"Post date")', out)
        self.assertIn('slot=2020-01-06 (from the Engine tab\'s "Post date")\n    note: the planned date is in the past', out)

    def test_without_any_date_in_the_tabs_the_week_and_day_is_sent_as_before(self):
        self.sheet(CARD)
        self.pack_all()
        self.run_main()
        self.assertEqual(self.sent()['ISQ-S01']['plannedWeek'], 3)

    def test_a_post_sent_before_with_a_week_and_day_is_sent_once_more_with_its_date(self):
        self.sheet(CARD)
        self.pack_all()
        self.run_main()
        self.engine(['ISQ-S01', 'ideaSquared', 'Week 3 · Tue', '46356', 'LinkedIn'])
        self.assertIn('ISQ-S01  updated', self.run_main()[1])
        self.assertIn('ISQ-S01  unchanged', self.run_main()[1])

    def test_check_says_where_the_dates_and_times_come_from(self):
        self.sheet(CARD, TEXT)
        self.engine(['ISQ-S01', 'ideaSquared', 'Week 3 · Tue', '46356', 'LinkedIn'])
        code, out = self.run_main('--check')
        self.assertIn('Workspace Studio [Europe/London]   (schedule settings saved: planned dates come from the sheet (the Engine '
                      'tab\'s "Post date", else the Post tabs\' "Schedule for"); times from its saved posting times)', out)
        self.assertIn('Workspace Adopt [Europe/London]   (no schedule settings saved: planned dates come from the sheet (the '
                      'Engine tab\'s "Post date", else the Post tabs\' "Schedule for"); times from the app\'s default posting times)', out)
        self.assertIn('Planned dates for 2 rows: 1 from the Engine tab\'s "Post date"; 1 from "Scheduled for"', out)
        self.assertNotIn('posts get no planned times', out)

    def test_check_without_the_tabs_says_week_and_day_rows_get_no_times_where_nothing_is_saved(self):
        self.sheet(CARD)
        code, out = self.go('--check')
        self.assertIn('Workspace Adopt [Europe/London]   (no schedule settings saved: no dates read from the sheet (pass '
                      '--post-tabs DIR with Engine.csv), so rows with only a Week / day would get no planned times)', out)


if __name__ == '__main__':
    unittest.main()
