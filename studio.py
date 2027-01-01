#!/usr/bin/env python3
"""The whole pipeline on one page: review, record, upload, uploaded, and what is rendering.

    python studio.py             (or double-click Studio.cmd)

Opens http://127.0.0.1:8420, which only this computer can reach. Your choices in Review are saved as review.json beside the
video. A folder in out/1-review is moved only by "File away", once it is uploaded everywhere. See docs/studio.md.
"""
import argparse, datetime, glob, http.client, json, mimetypes, os, re, socket, subprocess, sys, textwrap, threading, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import filing
import uploads

ROOT = Path(__file__).resolve().parent
QUEUE = Path(os.environ.get('RENDER_QUEUE') or 'G:/ideasquared/tools/render-queue/render.py')
LOCAL_AI = Path(os.environ.get('LOCAL_AI') or 'G:/ideasquared/tools/local-ai')
AI_PORT = 8430
PORT = 8420
GONE_AFTER = 150          # seconds: a browser may let a hidden tab call only once a minute
REVIEW, VOICE, CHOICE, DEVLOGS = '1-review', '4-voiceover-needed', 'review.json', 'devlogs'
HEADING = re.compile(r'(?m)^=== (.+?) ===[ \t]*$')
PLATFORM = {'TIKTOK': 'TikTok', 'YOUTUBE SHORTS': 'YouTube Shorts', 'META REELS, INSTAGRAM AND FACEBOOK': 'Instagram and Facebook'}
CHUNK = 1 << 20
LOCK = threading.Lock()


class Refused(Exception):
    """Something the user can put right. The message is shown on the page."""


def read_post(f):
    """(check first, [{name, fields}]) from a post.txt with headings such as `=== TIKTOK: CAPTION ===`."""
    parts = HEADING.split(f.read_text(encoding='utf-8-sig')) if f.is_file() else ['']
    check, groups = '', {}
    for heading, words in zip(parts[1::2], parts[2::2]):
        where, _, what = heading.rpartition(': ')
        if where:
            groups.setdefault(PLATFORM.get(where, where.capitalize()), []).append({'label': what.capitalize(), 'text': words.strip()})
        else:
            check = words.strip()
    return check, [{'name': name, 'fields': fields} for name, fields in groups.items()]


def read_choice(f):
    try:
        return json.loads(f.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return {}


def main_video(folder):
    videos = [f for f in folder.glob('*.mp4') if f.is_file()]
    return next((f for f in videos if f.stem == f'{folder.name}-tall'), max(videos, key=lambda f: f.stat().st_mtime, default=None))


def newest(videos):
    return max((f for f in videos if f.is_file()), key=lambda f: f.stat().st_mtime, default=None)


def entries(out):
    """Every video in 1-review, with where its words, its answer and its cover are. A folder is one video, except `devlogs/`: a
    weekly devlog (muck-in-devlog/voiced) is one folder with a long video in long/ and a short per chapter in shorts/."""
    for d in sorted(x for x in (out / REVIEW).glob('*') if x.is_dir()):
        if d.name != DEVLOGS:
            yield {'id': d.name, 'folder': d, 'video': main_video(d), 'post': d / 'post.txt', 'choice': d / CHOICE, 'cover': cover(d), 'gallery': d / 'index.html', 'covered': True}
            continue
        for log in sorted(x for x in d.glob('*') if x.is_dir()):
            long, shorts = log / 'long', log / 'shorts'
            thumbs = sorted((log / 'thumbs').glob('thumb-*.png'))
            if long.is_dir():
                yield {'id': f'{DEVLOGS}/{log.name}/long', 'folder': long, 'video': main_video(long), 'post': long / 'post.txt', 'choice': long / CHOICE,
                       'cover': thumbs[0] if thumbs else None, 'covered': True}
            for post in sorted(shorts.glob('*-post.txt')):                # shorts share a folder, so each has its own files, by name
                name = post.name.removesuffix('-post.txt')
                yield {'id': f'{DEVLOGS}/{log.name}/shorts/{name}', 'folder': shorts, 'video': newest(shorts.glob(f'{glob.escape(name)}-*.mp4')), 'post': post,
                       'choice': shorts / f'{name}.{CHOICE}', 'cover': None, 'covered': False}


def stamp(entry):
    """Changes when the video (or a batch's gallery) is made again. '' when there is nothing to look at yet."""
    f = entry['video'] or entry.get('gallery')
    return f'{f.stat().st_mtime_ns}' if f and f.is_file() else ''


def cover(folder):
    found = sorted([*folder.glob('cover*.jpg'), *folder.glob('*cover*.png')])
    return found[0] if found else None


def review_items(out):
    items, making = [], []
    for entry in entries(out):
        check, groups = read_post(entry['post'])
        seen = stamp(entry)
        titles = [f['text'] for g in groups for f in g['fields'] if f['label'] == 'Title']
        title = titles[0].split('\n')[0] if titles else entry['id'].split('/')[-1]
        if not seen or groups and entry['covered'] and not entry['cover']:   # a test build with stand-in shots has a video but no cover yet
            making += [{'id': entry['id'], 'title': title, 'test': bool(seen)}] if groups else []
            continue
        choice, gallery = read_choice(entry['choice']), entry.get('gallery')
        remade = bool(choice.get('decision')) and choice.get('stamp') != seen
        up = {} if remade else choice.get('uploaded', {})    # the new video is not up anywhere, whatever was marked for the old one
        for g in groups:
            g['uploaded'] = up.get(g['name'], '')
        decision = '' if remade else choice.get('decision', '')
        stage = 'uploaded' if groups and all(g['uploaded'] for g in groups) else 'upload' if decision == 'approved' else 'review'
        items.append({'kind': 'review', 'stage': stage, 'id': entry['id'], 'title': title, 'folder': entry['folder'],
                      'video': entry['video'], 'cover': entry['cover'], 'gallery': gallery if gallery and gallery.is_file() else None, 'stamp': seen, 'check': check,
                      'groups': groups, 'decision': decision, 'note': choice.get('note', ''), 'remade': remade})
    return sorted(items, key=lambda i: -int(i['stamp'])), making


def notes(out):
    """What Claude is told when a session starts (.claude/settings.json). '' when nothing waits for Claude."""
    items = review_items(out)[0]
    lines = [f'- {i["id"]}: change asked for: {i["note"]}' for i in items if i['decision'] == 'changes']
    lines += [f'- {i["id"]}: approved, and has no post.txt, so it is ready to send to the app' for i in items if i['decision'] == 'approved' and not i['groups'] and not i['id'].startswith(f'{DEVLOGS}/')]
    return '\n'.join([f'The user left these answers in Studio, on videos in {out / REVIEW} (docs/studio.md):', *lines,
                      'Tell the user about them in your first reply and ask before starting: another session may already be on them.']) if lines else ''


def packaged_items(out):
    """The videos uploads.py sorted into 2-manual and 3-uploaded."""
    try:
        saved = json.loads((out / uploads.SENT / uploads.STATUS).read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        saved = {'posts': []}
    titles = {p['key']: p['title'] for p in saved['posts']}
    state = uploads.statuses(saved['posts'], datetime.datetime.now(datetime.timezone.utc).isoformat())
    items = []
    for stage, root in (('upload', uploads.MANUAL), ('uploaded', uploads.DONE)):
        for (aid, platform), folder in uploads.folders(out / root).items():
            words = uploads.sections(folder)
            app, when = state.get((aid, platform), ('', ''))
            by, start = uploads.dates(words.get('note', ''))
            items.append({'kind': 'packaged', 'stage': stage, 'id': folder.name, 'video_id': aid, 'platform': platform, 'brand': folder.parent.name, 'folder': folder,
                          'title': words.get('title') or titles.get(aid) or textwrap.shorten(words.get('caption', aid).split('\n')[0], 70, placeholder='...'), 'video': main_video(folder), 'cover': cover(folder),
                          'check': words.get('note', ''), 'by': by, 'from': start or ('' if by else when), 'posted': when if app == 'posted' else '',
                          'groups': [{'name': platform, 'fields': [{'label': label, 'text': words[what]} for what, label in uploads.FIELDS if words.get(what)]}]})
    return items, saved.get('asked', '')


def voice_items(out):
    return [{'kind': 'voice', 'stage': 'voice', 'id': d.name, 'title': d.name, 'folder': d, 'video': main_video(d), 'cover': cover(d),
             'groups': [{'name': 'To read', 'fields': [{'label': f.name, 'text': f.read_text(encoding='utf-8-sig')} for f in sorted(d.glob('*.txt'))]}]}
            for d in sorted((out / VOICE).glob('*')) if d.is_dir()]


def filed_items(out):
    """The videos filing.py filed. The ones the app posted are in 3-uploaded as well, by platform, so those are left out here."""
    items = []
    for f in sorted((out / filing.SENT).glob(f'*/{filing.FILED}')):
        d, (check, groups) = f.parent, read_post(f.parent / 'post.txt')
        if not groups:
            continue
        titles = [x['text'] for g in groups for x in g['fields'] if x['label'] == 'Title']
        items.append({'kind': 'filed', 'stage': 'uploaded', 'id': d.name, 'title': titles[0].split('\n')[0] if titles else d.name, 'folder': d, 'video': main_video(d), 'cover': cover(d),
                      'check': check, 'posted': filing.load(f)['live'], 'groups': groups})
    return items


def rendering():
    if not QUEUE.is_file():
        return []
    try:
        r = subprocess.run([sys.executable, str(QUEUE), 'status'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
        return r.stdout.splitlines()
    except subprocess.TimeoutExpired:
        return ['The render queue did not answer']


def state(out):
    review, making = review_items(out)
    packaged, asked = packaged_items(out)
    items = review + voice_items(out) + packaged + filed_items(out)
    for i in items:
        i['path'] = str(i['video'] or i['folder'])
        for what in ('folder', 'video', 'cover', 'gallery'):
            i[what] = i[what].relative_to(out).as_posix() if i.get(what) else ''
    return {'items': items, 'making': making, 'asked': asked, 'ai': f'http://127.0.0.1:{AI_PORT}' if (LOCAL_AI / 'server.py').is_file() else ''}


def inside(out, rel):
    """The file or folder rel names under out, or None if it is outside or not there."""
    try:
        p = (out / rel).resolve()
        return p if p.is_relative_to(out) and p.exists() else None
    except (OSError, ValueError):
        return None


def review_entry(out, name):
    """Only a video that is listed can be answered, so a name can never reach outside 1-review."""
    entry = next((e for e in entries(out) if e['id'] == name), None)
    if not entry:
        raise Refused(f'{name} is no longer in {REVIEW}')
    return entry


def save(f, choice):
    part = f.with_name(f'{f.name}.part')
    part.write_text(json.dumps(choice, ensure_ascii=False, indent=1), encoding='utf-8')
    part.replace(f)


def decide(out, ask):
    entry, decision, note = review_entry(out, ask['id']), ask['decision'], ask.get('note', '').strip()
    if decision not in ('approved', 'changes', ''):
        raise Refused('Unknown choice')
    if decision == 'changes' and not note:
        raise Refused('Say what should change first')
    if ask['stamp'] != stamp(entry):
        raise Refused('This video was made again while you were looking. Watch the new one, then choose')
    was = read_choice(entry['choice'])
    if was.get('stamp') != ask['stamp']:
        was.pop('uploaded', None)                            # marked for the video before this one
    save(entry['choice'], {**was, 'decision': decision, 'note': note, 'stamp': ask['stamp'], 'at': datetime.datetime.now().isoformat(timespec='minutes')})


def tick(out, ask):
    """One platform of a reviewed video is up, or is not after all."""
    entry = review_entry(out, ask['id'])
    if ask['platform'] not in [g['name'] for g in read_post(entry['post'])[1]]:
        raise Refused(f'{ask["id"]} has no words for {ask["platform"]}')
    choice = read_choice(entry['choice'])
    if choice.get('decision') != 'approved' or choice.get('stamp') != stamp(entry):
        raise Refused('This video was made again, or is not approved. Watch it and approve it first')
    up = {k: v for k, v in choice.get('uploaded', {}).items() if k != ask['platform']}
    save(entry['choice'], {**choice, 'uploaded': up | ({ask['platform']: datetime.date.today().isoformat()} if ask['on'] else {})})


def move(out, ask):
    """What dragging the folder between 2-manual and 3-uploaded does."""
    was, to = (uploads.MANUAL, uploads.DONE) if ask['on'] else (uploads.DONE, uploads.MANUAL)
    folder = next((d for d in uploads.folders(out / was).values() if d.name == ask['id']), None)
    if not folder:
        raise Refused(f'{ask["id"]} is no longer in {was}')
    home = out / to / folder.relative_to(out / was)
    if home.exists():
        raise Refused(f'{ask["id"]} is already in {to}')
    home.parent.mkdir(parents=True, exist_ok=True)
    try:
        folder.rename(home)
    except PermissionError:
        raise Refused('Windows would not move the folder: a file in it is open. Close it and try again')


def file_away(out, ask):
    """The last step: the video leaves 1-review for the archive."""
    item = next((i for i in review_items(out)[0] if i['id'] == ask['id']), None)
    if not item or item['stage'] != 'uploaded':
        raise Refused('Mark it as uploaded everywhere first')
    if '/' in item['id']:
        raise Refused('A weekly devlog is several videos in one folder: tell Claude when all of them are up')
    try:
        _, recording = filing.finish(item['folder'], out, ask['live'], item['video'], item['title'], ask.get('clips') is True)
    except ValueError:
        raise Refused('Choose the day it goes live')
    except (FileExistsError, filing.InUse) as err:
        raise Refused(str(err))
    except PermissionError:
        raise Refused('Windows would not move the folder: a file in it is open. Close it and try again')
    return f'Filed {item["title"]}' + (f'. Its recording is now in {recording.parent}' if recording else '')


def show(out, ask):
    p = inside(out, ask['path'])
    if not p:
        raise Refused('That file is no longer there')
    subprocess.Popen(f'explorer /select,"{p}"' if p.is_file() else f'explorer "{p}"')


def refresh(out, ask):
    r = subprocess.run([sys.executable, str(ROOT / 'uploads.py'), str(out)], cwd=out.parent, capture_output=True, text=True, errors='replace')
    if r.returncode:
        raise Refused(r.stderr.strip()[-400:] or 'uploads.py failed')
    return (r.stderr + r.stdout).strip()


def answers(port):
    try:
        socket.create_connection(('127.0.0.1', port), timeout=1).close()
        return True
    except OSError:
        return False


def local_ai(out, ask):
    """Starts the Local AI page, which has its own Python, unless it runs already. It stays on when Studio stops, as a job may be running."""
    if answers(AI_PORT):
        return
    python = LOCAL_AI / '.venv/Scripts/python.exe'
    if not python.is_file():
        raise Refused(f'Local AI is not set up in {LOCAL_AI}')
    subprocess.Popen([str(python), str(LOCAL_AI / 'server.py'), '--no-browser'], cwd=LOCAL_AI, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    for _ in range(40):
        if answers(AI_PORT):
            return
        time.sleep(0.25)
    raise Refused('Local AI did not start. Open "Local AI.cmd" in its folder to see why')


ACTIONS = {'decide': decide, 'tick': tick, 'move': move, 'file': file_away, 'show': show, 'refresh': refresh, 'ai': local_ai}


def handler(out):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def ours(self):
            """Only a page from this server may talk to it, not another website open in the same browser."""
            hosts = {f'{h}:{self.server.server_port}' for h in ('127.0.0.1', 'localhost')}
            origin = self.headers.get('Origin')
            return self.headers.get('Host') in hosts and (origin is None or origin.removeprefix('http://') in hosts)

        def answer(self, code, body, kind='application/json; charset=utf-8'):
            body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.ours():
                return self.answer(403, {'error': 'Not allowed'})
            path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            if path == '/':
                return self.answer(200, (ROOT / 'studio.html').read_bytes(), 'text/html; charset=utf-8')
            if path == '/api/here':                          # studio.html calls this for as long as it is in a browser
                self.server.seen = time.monotonic()
                return self.answer(200, {})
            if path == '/api/open':
                return self.answer(200, {'open': time.monotonic() - self.server.seen < GONE_AFTER})
            if path == '/api/state':
                return self.answer(200, state(out))
            if path == '/api/rendering':
                return self.answer(200, rendering())
            root = {'files': out, 'fonts': ROOT / 'live/fonts'}.get(path.split('/')[1])
            f = root and inside(root, path.split('/', 2)[-1])
            if not f or not f.is_file():
                return self.answer(404, {'error': 'Not found'})
            self.send_file(f)

        def send_file(self, f):
            """Opens the file only for each short read: Windows will not let a build replace a file that is held open."""
            size = f.stat().st_size
            m = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
            start, end = 0, size - 1
            if m and any(m.groups()):
                start = int(m[1]) if m[1] else max(0, size - int(m[2]))
                end = min(end, int(m[2])) if m[1] and m[2] else end
                if start > end:
                    self.send_response(416)
                    self.send_header('Content-Range', f'bytes */{size}')
                    self.send_header('Content-Length', '0')
                    return self.end_headers()
            self.send_response(206 if m else 200)
            self.send_header('Content-Type', mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(end - start + 1))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Cache-Control', 'no-cache')
            if m:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            try:
                while start <= end:
                    with open(f, 'rb') as fh:
                        fh.seek(start)
                        part = fh.read(min(CHUNK, end - start + 1))
                    if not part:
                        break
                    self.wfile.write(part)
                    start += len(part)
            except OSError:                                  # the browser stopped listening, or the video is being replaced
                pass
            self.close_connection = start <= end

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
            if not self.ours() or self.headers.get('Content-Type') != 'application/json':
                return self.answer(403, {'error': 'Not allowed'})
            action = ACTIONS.get(self.path.removeprefix('/api/'))
            if not action:
                return self.answer(404, {'error': 'Not found'})
            try:
                with LOCK:
                    said = action(out, json.loads(body))
                self.answer(200, {'said': said or ''})
            except Refused as err:
                self.answer(409, {'error': str(err)})
            except OSError as err:
                self.answer(500, {'error': f'Could not save: {err}'})
    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False          # on Windows, True would let a second copy take the same port
    seen = float('-inf')                 # when a page last called /api/here


def tab_open(port):
    """Whether a Studio page is in a browser now, as told by the server on this port. False if there is none."""
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
    try:
        c.request('GET', '/api/open')
        return json.loads(c.getresponse().read()).get('open') is True
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        c.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=ROOT / 'out', type=Path)
    ap.add_argument('--port', default=PORT, type=int)
    ap.add_argument('--no-browser', action='store_true')
    ap.add_argument('--notes', action='store_true', help='print the review answers that wait for Claude, and stop')
    ap.add_argument('--start', action='store_true', help='open Studio with no window of its own unless a tab has it, leave it running, and stop')
    a = ap.parse_args()
    url = f'http://127.0.0.1:{a.port}'
    if a.start and tab_open(a.port):
        print(f'Studio is already open in the browser at {url}. Give the user that link in your first reply.')
    elif a.start:                        # if one is running already, the new one only opens the page
        subprocess.Popen([sys.executable, __file__, '--out', a.out.resolve(), '--port', str(a.port), *(['--no-browser'] if a.no_browser else [])], cwd=ROOT,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        print(f'Studio is opening in the browser at {url}. Give the user that link in your first reply.')
    if a.notes:
        sys.stdout.reconfigure(encoding='utf-8')
        print(notes(a.out.resolve()), end='')
    if a.start or a.notes:
        return
    try:
        server = Server(('127.0.0.1', a.port), handler(a.out.resolve()))
    except OSError:
        print(f'{url} is already in use, most likely by another copy of this. Opening it.')
        return webbrowser.open(url)
    filing.clear(a.out.resolve())                            # videos filed before they were live
    print(f'Studio is at {url}. Close this window to stop it.', flush=True)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
