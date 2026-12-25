import http.client, json, os, sys, tempfile, threading, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio  # noqa: E402

POST = '''=== CHECK FIRST ===
Cover: cover-tall.jpg.

=== TIKTOK: CAPTION ===
He does not crow 🐓

=== YOUTUBE SHORTS: TITLE ===
Rooster. Pour homme.

=== META REELS, INSTAGRAM AND FACEBOOK: CAPTION ===
Smell: hay.
'''


class Studio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.out = Path(self.tmp.name).resolve() / 'out'
        self.rooster = self.out / '1-review/rooster'; self.rooster.mkdir(parents=True)
        (self.rooster / 'post.txt').write_text(POST, encoding='utf-8')
        self.video = self.rooster / 'rooster-tall.mp4'; self.video.write_bytes(bytes(range(256)) * 10)
        (self.rooster / 'cover-tall.jpg').write_bytes(b'jpg')
        unfinished = self.out / '1-review/lost-dog'; unfinished.mkdir()
        (unfinished / 'post.txt').write_text(POST, encoding='utf-8')
        self.manual = self.out / '2-manual/TikTok/ideaSquared/ISQ-V01_TikTok'; self.manual.mkdir(parents=True)
        (self.manual / 'ISQ-V01_TikTok.mp4').write_bytes(b'x')
        (self.manual / 'ISQ-V01_TikTok.txt').write_text('=== CAPTION ===\nHello\n', encoding='utf-8')
        (self.out.parent / 'secret.txt').write_text('secret')
        self.server = studio.Server(('127.0.0.1', 0), studio.handler(self.out))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.tmp.cleanup()

    def ask(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        c.request(method, path, None if body is None else json.dumps(body), {'Content-Type': 'application/json', **(headers or {})})
        r = c.getresponse(); data = r.read(); c.close()
        return r, data

    def item(self, id):
        return next(i for i in json.loads(self.ask('GET', '/api/state')[1])['items'] if i['id'] == id)

    def decide(self, decision, note='', stamp=None):
        return self.ask('POST', '/api/decide', {'id': 'rooster', 'decision': decision, 'note': note, 'stamp': stamp or self.item('rooster')['stamp']})[0].status

    def remake(self):
        later = self.video.stat().st_mtime + 60
        os.utime(self.video, (later, later))

    def test_a_video_with_words_is_ready_and_one_without_a_video_is_being_made(self):
        i = self.item('rooster')
        self.assertEqual((i['stage'], i['title'], i['check']), ('review', 'Rooster. Pour homme.', 'Cover: cover-tall.jpg.'))
        self.assertEqual([g['name'] for g in i['groups']], ['TikTok', 'YouTube Shorts', 'Instagram and Facebook'])
        self.assertEqual(json.loads(self.ask('GET', '/api/state')[1])['making'], [{'id': 'lost-dog', 'title': 'Rooster. Pour homme.', 'test': False}])

    def test_a_test_build_with_no_cover_is_still_being_made(self):
        (self.rooster / 'cover-tall.jpg').unlink()
        s = json.loads(self.ask('GET', '/api/state')[1])
        self.assertEqual(([(m['id'], m['test']) for m in s['making']], [i['id'] for i in s['items'] if i['stage'] == 'review']), ([('lost-dog', False), ('rooster', True)], []))

    def test_approve_then_upload_everywhere_moves_no_files(self):
        self.assertEqual(self.decide('approved'), 200)
        self.assertEqual(self.item('rooster')['stage'], 'upload')
        for platform in ('TikTok', 'YouTube Shorts', 'Instagram and Facebook'):
            self.assertEqual(self.item('rooster')['stage'], 'upload')
            self.ask('POST', '/api/tick', {'id': 'rooster', 'platform': platform, 'on': True})
        self.assertEqual(self.item('rooster')['stage'], 'uploaded')
        self.ask('POST', '/api/tick', {'id': 'rooster', 'platform': 'TikTok', 'on': False})
        self.assertEqual(self.item('rooster')['stage'], 'upload')
        self.assertTrue(self.video.is_file())

    def test_a_remade_video_comes_back_to_review_with_the_old_note(self):
        self.assertEqual(self.decide('changes'), 409)                # no note
        self.assertEqual(self.decide('changes', 'Louder'), 200)
        self.assertEqual(self.item('rooster')['decision'], 'changes')
        self.remake()
        i = self.item('rooster')
        self.assertEqual((i['decision'], i['remade'], i['note']), ('', True, 'Louder'))

    def test_a_new_session_hears_about_open_notes_only(self):
        self.assertEqual(studio.notes(self.out), '')
        self.decide('changes', 'Louder 🐓')
        self.assertIn('- rooster: change asked for: Louder 🐓', studio.notes(self.out))
        self.remake()
        self.assertEqual(studio.notes(self.out), '')
        self.decide('approved')
        self.assertEqual(studio.notes(self.out), '')                 # the user uploads this one
        self.assertEqual(studio.notes(self.out / 'missing'), '')

    def test_cannot_approve_a_video_that_was_remade_while_watching(self):
        seen = self.item('rooster')['stamp']
        self.remake()
        self.assertEqual(self.decide('approved', stamp=seen), 409)
        self.assertFalse((self.rooster / 'review.json').exists())

    def test_a_packaged_video_moves_to_uploaded_and_back(self):
        for on, stage in ((True, 'uploaded'), (False, 'upload')):
            self.assertEqual(self.ask('POST', '/api/move', {'id': 'ISQ-V01_TikTok', 'on': on})[0].status, 200)
            i = self.item('ISQ-V01_TikTok')
            self.assertEqual((i['stage'], i['brand'], i['groups'][0]['fields'][0]['text']), (stage, 'ideaSquared', 'Hello'))
        self.assertTrue(self.manual.is_dir())

    def test_a_video_can_be_played_from_any_point(self):
        for ask, code, size in ((None, 200, 2560), ('bytes=10-19', 206, 10), ('bytes=2550-', 206, 10), ('bytes=-5', 206, 5), ('bytes=9999-', 416, 0)):
            r, data = self.ask('GET', '/files/1-review/rooster/rooster-tall.mp4', headers={'Range': ask} if ask else {})
            self.assertEqual((r.status, len(data)), (code, size), ask)
        self.assertEqual(self.ask('GET', '/files/1-review/rooster/rooster-tall.mp4', headers={'Range': 'bytes=10-12'})[1], bytes([10, 11, 12]))

    def test_nothing_outside_the_folder_is_served_or_changed(self):
        for path in ('/files/../secret.txt', '/files/%2e%2e/secret.txt', '/files/..%5csecret.txt', '/files/' + str(self.out.parent / 'secret.txt').replace('\\', '/')):
            self.assertEqual(self.ask('GET', path)[0].status, 404, path)
        for name in ('..', '../2-manual', 'rooster/..', ''):
            self.assertEqual(self.ask('POST', '/api/decide', {'id': name, 'decision': 'approved', 'stamp': ''})[0].status, 409, name)

    def test_other_websites_are_refused(self):
        body = {'id': 'rooster', 'decision': 'approved', 'stamp': self.item('rooster')['stamp']}
        for headers in ({'Origin': 'https://evil.example'}, {'Host': 'evil.example'}, {'Content-Type': 'text/plain'}):
            self.assertEqual(self.ask('POST', '/api/decide', body, headers)[0].status, 403, headers)
        self.assertEqual(self.ask('GET', '/api/state', headers={'Host': 'evil.example'})[0].status, 403)
        self.assertFalse((self.rooster / 'review.json').exists())


if __name__ == '__main__':
    unittest.main()
