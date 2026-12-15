#!/usr/bin/env python3
"""Send the packaged posts to social-publisher, where the owner approves them one by one.

    python publisher_push.py posts.csv --out out [--only ISQ-C01,CG-X03] [--brand ideaSquared]
                                                          [--only-status Draft]
    python publisher_push.py posts.csv --out out --check       # what the app can see, and what in the sheet has no match
    python publisher_push.py posts.csv --out out --dry-run     # what would be sent, nothing is sent
    python publisher_push.py posts.csv --out out --history-only   # only record what the owner already scheduled or posted by hand

Run it after package.py. It reads the sheet CSV and out/posts/, and for each row that was packaged it makes one post with
one variant per platform folder (the caption is the same text package.py wrote, from captions.caption_for). Cards send their
image; text posts send the product shot named in "Check before posting"; carousels send every slide image, in slide order
(up to 10, the app's limit); videos send the packaged .mp4 (in parts, streamed from disk, resumable) and its _cover.png.

The sheet's "Post - LinkedIn", "Post - X", "Post - Facebook_Instagram" and "Post - TikTok" tabs say which posts the owner already
scheduled or posted himself on the platform (STEP 3 says "Yes"). Those platforms are sent as `handledOutside`, so the app records
them and never posts them again. A row whose platforms are all handled that way needs no rendered files and uploads nothing.

Settings come from the environment:

  PUBLISHER_URL         the app's address, for example https://social.ideasquared.co.uk
  PUBLISHER_IMPORT_KEY  an import key from the app (System > Import keys). Never printed, never written to a file.
                        It needs the "full" scope to send handledOutside.
  --post-tabs DIR       a CSV export of each Post tab and of the Engine tab (or SHEET_ID and GOOGLE_CREDENTIALS, as for automate.py).
                        A real send refuses without them unless --no-history is given.

Planned dates are the days the sheet shows (the Engine tab's "Post date", else the Post tabs' "Schedule for"), sent as plannedDate,
so the app works out the times from its posting times with nothing set up. Rows whose brand the app does not have are left out,
with one line per brand.

Sending the same content again changes nothing: the app's PUT is an upsert, and out/.publisher.json remembers what was sent so
an unchanged post is not sent at all (use --force to send it anyway). Nothing is published from here: every post waits for
approval in the app. Exit code: 0 if nothing was refused or failed, 1 if something was, 2 for missing settings or files.
"""
import argparse, csv, datetime, hashlib, http.client, io, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request
import zoneinfo
from dataclasses import dataclass, field
from pathlib import Path

import gallery
from captions import PLATFORMS, caption_for, captions_in
from package import SAFE_ID, kind_of, platforms_for

API = '/api/v1/import'
STATE_NAME = '.publisher.json'
MAX_IMAGE = 8 * 1024 * 1024         # the app's limit for an upload
MAX_SLIDES = 10                     # the app's limit for images in one post
MAX_VIDEO = 524_288_000             # the app's limit for a video file (500 MiB)
CHUNK = 1024 * 1024                 # the most that is ever read from a video in one go (hashing and sending)
VIDEO_MIME = {'.mp4': 'video/mp4', '.mov': 'video/quicktime'}
RETRY_CAP = 60                      # the longest Retry-After (seconds) worth waiting for
TIMEOUT = 60
TRIES = 3                           # for a network error or a 5xx: first try plus two retries
OUTCOMES = ('created', 'updated', 'unchanged', 'reopened_for_approval')
WORDS = {'created': 'created', 'updated': 'updated', 'unchanged': 'unchanged', 'reopened_for_approval': 'reopened for approval',
         'refused': 'refused', 'errored': 'errored', 'skipped': 'skipped', 'not sent': 'not sent'}
SHOT_RE = re.compile(r'Post with the image\s+(\S+)', re.I)


# ---------------------------------------------------------------- talking to the app
class Unreachable(Exception):
    """The app could not be reached after the allowed tries."""


class RateLimited(Exception):
    def __init__(self, wait):
        super().__init__(f'the app asked to wait {wait} seconds (429)')
        self.wait = wait


class ApiError(Exception):
    def __init__(self, status, code, message, fields=()):
        super().__init__(message)
        self.status, self.code, self.message, self.fields = status, code, message, list(fields)


class Unauthorized(ApiError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None                              # never follow a redirect: the key must only go where it was pointed


def urllib_transport(method, url, headers, body, timeout):
    """-> (status, {lower-case header: value}, bytes). Raises OSError-family errors as Unreachable's cause."""
    host = urllib.parse.urlsplit(url).hostname or ''
    handlers = [_NoRedirect()] + ([urllib.request.ProxyHandler({})] if host in ('localhost', '127.0.0.1', '::1') else [])
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.build_opener(*handlers).open(req, timeout=timeout) as r:   # noqa: S310 - the owner's own setting
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        raise Unreachable(type(e).__name__) from None   # only the type: the text of a URL error can hold the address


def retry_after(headers):
    try:
        return max(1, int(float(headers.get('retry-after', ''))))
    except ValueError:
        return 30


class Client:
    def __init__(self, base, key, transport=urllib_transport, sleep=time.sleep):
        self.base, self.key, self.transport, self.sleep = base.rstrip('/'), key, transport, sleep

    def _call(self, method, path, body=None, content_type=None, extra=None):
        """One idempotent call, with bounded retries. -> parsed JSON. Raises ApiError, Unauthorized, RateLimited, Unreachable."""
        headers = {'Authorization': f'Bearer {self.key}', 'Accept': 'application/json', 'User-Agent': 'social-generator'}
        if content_type:
            headers['Content-Type'] = content_type
        headers.update(extra or {})
        tries = waits = 0
        while True:
            payload = body() if callable(body) else body        # a callable makes a fresh stream for every try
            try:
                status, rh, raw = self.transport(method, self.base + API + path, headers, payload, TIMEOUT)
            except Unreachable:
                tries += 1
                if tries >= TRIES:
                    raise
                self.sleep(2 ** tries); continue
            finally:
                if callable(body) and hasattr(payload, 'close'):
                    payload.close()
            if status == 429:
                wait = retry_after(rh)
                if wait > RETRY_CAP or waits >= 2:
                    raise RateLimited(wait)
                waits += 1; self.sleep(wait); continue
            if status >= 500 and tries + 1 < TRIES:
                tries += 1; self.sleep(2 ** tries); continue
            try:
                data = json.loads(raw.decode('utf-8')) if raw else {}
            except ValueError:
                data = None
            if 200 <= status < 300:
                if not isinstance(data, dict):
                    raise ApiError(status, 'bad_response', 'the app answered with something that is not JSON')
                return data
            err = data.get('error') if isinstance(data, dict) and isinstance(data.get('error'), dict) else {}
            message = err.get('message') or f'HTTP {status}'
            if 300 <= status < 400:
                message = f'the app redirected to another address (HTTP {status}); check PUBLISHER_URL'
            cls = Unauthorized if status == 401 else ApiError
            raise cls(status, err.get('code') or 'error', message, err.get('fields') or [])

    def whoami(self):
        return self._call('GET', '/whoami')

    def upload(self, brand, filename, data):
        mime = 'image/jpeg' if filename.lower().endswith(('.jpg', '.jpeg')) else 'image/png'
        extra = {'X-Filename': filename} if filename.isascii() else None
        return self._call('POST', '/media?brand=' + urllib.parse.quote(brand, safe=''), data, mime, extra)

    def video_start(self, brand, meta):
        return self._call('POST', '/media/video/start?brand=' + urllib.parse.quote(brand, safe=''),
                          json.dumps(meta, ensure_ascii=False).encode('utf-8'), 'application/json')

    def video_status(self, upload_id):
        return self._call('GET', '/media/video/' + urllib.parse.quote(upload_id, safe=''))

    def video_part(self, upload_id, n, path, offset, length):
        """One part, streamed from the file: the body is a fresh FilePart for every try, with Content-Length set."""
        return self._call('PUT', f'/media/video/{urllib.parse.quote(upload_id, safe="")}/parts/{n}',
                          lambda: FilePart(path, offset, length), 'application/octet-stream', {'Content-Length': str(length)})

    def video_complete(self, upload_id):
        return self._call('POST', f'/media/video/{urllib.parse.quote(upload_id, safe="")}/complete')

    def video_cancel(self, upload_id):
        return self._call('DELETE', '/media/video/' + urllib.parse.quote(upload_id, safe=''))

    def put_post(self, key, body):
        return self._call('PUT', '/posts/' + urllib.parse.quote(key, safe=''), json.dumps(body, ensure_ascii=False).encode('utf-8'),
                          'application/json')

    def get_post(self, key):
        return self._call('GET', '/posts/' + urllib.parse.quote(key, safe=''))

    def delete_post(self, key):
        return self._call('DELETE', '/posts/' + urllib.parse.quote(key, safe=''))


# ---------------------------------------------------------------- video files, never read whole
def open_binary(path):
    return open(path, 'rb')


def hash_file(path):
    """-> (sha256 hex, size in bytes), reading CHUNK bytes at a time."""
    h, size = hashlib.sha256(), 0
    with open_binary(path) as f:
        while block := f.read(CHUNK):
            h.update(block); size += len(block)
    return h.hexdigest(), size


class FilePart:
    """The bytes offset .. offset+length of a file, as a stream. A read returns at most CHUNK bytes, so the part is never held in memory."""
    def __init__(self, path, offset, length):
        self.f, self.left = open_binary(path), length
        self.f.seek(offset)

    def read(self, n=-1):
        n = self.left if n is None or n < 0 else min(n, self.left)
        data = self.f.read(min(n, CHUNK)) if n else b''
        self.left -= len(data)
        return data

    def close(self):
        self.f.close()


def human(n):
    return f'{n} bytes' if n < 1024 else f'{n / 1024:.0f} KB' if n < 1024 ** 2 else f'{n / 1024 ** 2:.1f} MB'


def part_size_of(n, size, part, total):
    return part if n < total else size - part * (total - 1)


def send_video(client, brand, path, sha, size, cover_id, uploads, save, progress):
    """Upload one video as the import API describes (section 12) and -> the answer that carries mediaAssetId, plus
    'uploaded' (parts sent now), 'resumed' (parts the app already held) and 'reused'.

    uploads is the state file's {brand|sha256: {uploadId, ...}}: the upload id is written down the moment start answers, so a run
    that stops half way carries on with GET /media/video/<id> and sends only the missing parts. If the app no longer knows the
    upload (404) it starts again; a 409 makes it look at the status again."""
    ukey = f'{brand}|{sha}'

    def forget(cancel=None):
        rec = uploads.pop(ukey, None)
        if rec:
            save()
            if cancel:
                try:
                    client.video_cancel(rec['uploadId'])      # tidy up; the app drops it after 24 hours anyway
                except (ApiError, Unreachable):
                    pass

    for attempt in range(3):
        info = None
        if ukey in uploads:
            try:
                info = client.video_status(uploads[ukey]['uploadId'])
            except ApiError as e:
                if e.status != 404 or isinstance(e, Unauthorized):
                    raise
                progress('the app no longer has the earlier upload of this file, starting it again')
                forget()
        if info is None:
            meta = {'filename': path.name, 'fileSize': size, 'mimeType': VIDEO_MIME.get(path.suffix.lower(), 'video/mp4'), 'sha256': sha}
            if cover_id:
                meta['coverMediaAssetId'] = cover_id
            info = client.video_start(brand, meta)
            if info.get('reused') and info.get('mediaAssetId'):
                return dict(info, uploaded=0, resumed=0, reused=True)
            if not info.get('uploadId'):
                raise ApiError(0, 'bad_response', 'the app did not give an upload id for the video')
            uploads[ukey] = {'uploadId': info['uploadId'], 'file': path.name, 'size': size, 'totalParts': info.get('totalParts'),
                             'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds')}
            save()
        elif attempt == 0:
            progress('carrying on with the earlier upload of this file')
        if info.get('state') == 'completed' and info.get('mediaAssetId'):
            forget()
            return dict(info, uploaded=0, resumed=0, reused=True)
        uid, part, total = info.get('uploadId') or uploads[ukey]['uploadId'], info.get('partSize'), info.get('totalParts')
        if not (isinstance(part, int) and isinstance(total, int) and part > 0 and total == math.ceil(size / part)):
            forget(cancel=True)
            raise ApiError(0, 'bad_response', 'the app described the upload in a way that does not fit the file (part size or number of parts)')
        have = {x.get('partNumber'): x.get('size') for x in info.get('parts') or [] if isinstance(x, dict)}
        todo = [n for n in range(1, total + 1) if have.get(n) != part_size_of(n, size, part, total)]
        if len(todo) < total:
            progress(f'{total - len(todo)} of {total} parts are already in the app, sending the other {len(todo)}')
        step = max(1, math.ceil(len(todo) / 10))               # about ten progress lines for any file
        try:
            for i, n in enumerate(todo):
                if i % step == 0 or i == len(todo) - 1:
                    progress(f'sending part {n} of {total}')
                client.video_part(uid, n, path, (n - 1) * part, part_size_of(n, size, part, total))
            done = client.video_complete(uid)
        except ApiError as e:
            if isinstance(e, Unauthorized):
                raise
            if e.status == 404 and attempt < 2:
                progress('the app does not know this upload any more, starting it again')
                forget(); continue
            if e.status == 409 and attempt < 2:
                progress('the app asked for the upload to be checked again')
                continue
            if e.status in (400, 413, 415, 422):
                forget(cancel=e.status != 415 and e.status != 422)    # for 415 and 422 the app has already deleted the file
            raise
        forget()
        return dict(done, uploaded=len(todo), resumed=total - len(todo), reused=bool(done.get('reused')))
    raise ApiError(409, 'conflict', 'the app would not finish the upload')


# ---------------------------------------------------------------- what the owner already did by hand
# The tabs the owner works from by hand, and the platforms each one covers. "Post - Facebook_Instagram" is for both accounts.
POST_TABS = {'Post - LinkedIn': ('LinkedIn',), 'Post - X': ('X',), 'Post - Facebook_Instagram': ('Facebook', 'Instagram'),
             'Post - TikTok': ('TikTok',)}
# Columns are found by the start of their header (row 1), never by position.
TAB_COLUMNS = (('code', 'Post code'), ('when', 'Schedule for'), ('done', 'STEP 3'))
LONDON = zoneinfo.ZoneInfo('Europe/London')
MONTHS = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
FULL_DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
UK_TIME = re.compile(r'^(?:([A-Za-z]{3,9})\.?,?\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4}),?\s+(\d{1,2}):(\d{2})$')


class TabProblem(Exception):
    """A Post tab or one of its columns is missing: said in plain words, and nothing is sent."""


class TabMissing(Exception):
    """What a tab reader raises for a tab the sheet does not have."""


@dataclass
class Handled:
    at: datetime.datetime      # when it was or will be posted, UTC
    text: str                  # as typed in the tab: "Mon 30 Nov 2026, 12:00" (UK time)
    tab: str
    row: int                   # the row in the tab (row 1 is the header)


@dataclass
class History:
    by_code: dict = field(default_factory=dict)   # post code (lower case) -> {platform: Handled}
    problems: dict = field(default_factory=dict)  # post code (lower case) -> [what is wrong], so that post is not sent at all
    rows: int = 0                                  # rows that say Yes


def parse_uk_time(text):
    """'Mon 30 Nov 2026, 12:00', typed as UK time -> that instant in UTC. Raises ValueError with the reason.

    The clocks decide the offset: 12:00 on 30 Nov 2026 is 12:00 UTC (GMT), 12:00 on 1 Jun 2026 is 11:00 UTC (BST). A time that
    does not exist (01:30 when the clocks go forward) is refused. One that happens twice (01:30 when they go back) is the first."""
    m = UK_TIME.match((text or '').strip())
    if not m:
        raise ValueError(f'{(text or "").strip()!r} is not a date and time like "Mon 30 Nov 2026, 12:00"')
    weekday, day, month, year, hour, minute = m.groups()
    mo = MONTHS.get(month[:3].lower())
    if not mo:
        raise ValueError(f'{month!r} is not a month')
    try:
        naive = datetime.datetime(int(year), mo, int(day), int(hour), int(minute))
    except ValueError:
        raise ValueError(f'{text.strip()!r} is not a real date and time') from None
    if weekday and weekday[:3].lower() != WEEKDAYS[naive.weekday()]:
        raise ValueError(f'{text.strip()!r}: {naive.day} {month} {year} is a {FULL_DAYS[naive.weekday()]}, not a {weekday}')
    local = naive.replace(tzinfo=LONDON)
    utc = local.astimezone(datetime.timezone.utc)
    if utc.astimezone(LONDON).replace(tzinfo=None) != naive:
        raise ValueError(f'{text.strip()!r} does not exist in UK time (the clocks go forward at 01:00)')
    return utc


def tab_rows(tab, text):
    """[(row number, {'code', 'when', 'done'})] for a tab's CSV text. Raises TabProblem for a tab with no rows or a missing column."""
    table = list(csv.reader(io.StringIO((text or '').lstrip('\ufeff'))))
    if not table or not any(c.strip() for c in table[0]):
        raise TabProblem(f'The tab "{tab}" is empty: its first row should be the headings.')
    at = {}
    for name, prefix in TAB_COLUMNS:
        hit = next((i for i, h in enumerate(table[0]) if h.strip().lower().startswith(prefix.lower())), None)
        if hit is None:
            raise TabProblem(f'The tab "{tab}" has no column whose heading starts "{prefix}" (looked at its first row).')
        at[name] = hit
    cell = lambda r, name: (r[at[name]] if at[name] < len(r) else '').strip()
    return [(n, {name: cell(r, name) for name in at}) for n, r in enumerate(table[1:], 2) if any(c.strip() for c in r)]


def read_history(tab_reader):
    """Reads the four Post tabs with `tab_reader(tab name) -> CSV text` and says, for each post code, which platforms the owner
    already handled ("Yes" in STEP 3, any case, spaces ignored) and when. A tab or column that is missing stops everything
    (TabProblem). A "Yes" with no readable time, or two Yes rows for one code that disagree, puts the code in `problems`, and that
    post is not sent at all, because sending it as a normal post is exactly what would make the app post it twice."""
    history = History()
    for tab, platforms in POST_TABS.items():
        try:
            text = tab_reader(tab)
        except TabMissing:
            raise TabProblem(f'The sheet has no tab called "{tab}". Check its name (it must be exactly that).') from None
        except TabProblem:
            raise
        except Exception as e:                                       # noqa: BLE001 - say which tab, not a stack trace
            raise TabProblem(f'Could not read the tab "{tab}" ({type(e).__name__}). Is it in the sheet, and shared with the service '
                             'account?') from None
        seen = {}
        for row, cells in tab_rows(tab, text):
            code = cells['code']
            if not code or cells['done'].lower() != 'yes':
                continue
            history.rows += 1
            key = code.lower()
            ref = f'"{tab}" row {row}'
            try:
                if not cells['when']:
                    raise ValueError('"Schedule for" is empty')
                at = parse_uk_time(cells['when'])
            except ValueError as e:
                history.problems.setdefault(key, []).append(f'{ref} says Yes, but {e}, so the post was not sent')
                continue
            if key in seen and seen[key] != at:
                history.problems.setdefault(key, []).append(
                    f'"{tab}" says Yes on two rows with different times ({seen[key].isoformat()} and {at.isoformat()}), '
                    'so the post was not sent')
                continue
            seen[key] = at
            for platform in platforms:
                history.by_code.setdefault(key, {})[platform] = Handled(at, cells['when'], tab, row)
    return history


def iso_utc(moment):
    return moment.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def tab_reader_for(env, tabs_dir=None, session=None):
    """A function that gives a tab's CSV text, or None when there is no way to read the tabs.
    --post-tabs DIR reads "<DIR>/<tab name>.csv" (a CSV export of each tab). Otherwise the sheet is read the way automate.py reads it,
    with SHEET_ID and GOOGLE_CREDENTIALS."""
    if tabs_dir:
        def from_files(tab):
            path = Path(tabs_dir) / f'{tab}.csv'
            if not path.is_file():
                raise TabMissing(tab)
            return path.read_text(encoding='utf-8-sig')
        return from_files
    sheet_id, creds = (env.get('SHEET_ID') or '').strip(), (env.get('GOOGLE_CREDENTIALS') or '').strip()
    if not (sheet_id and creds):
        return None
    import automate
    session = session or automate.google_session(creds, False)

    def from_sheet(tab):
        response = session.get(f'{automate.API}/{sheet_id}/values/{urllib.parse.quote(tab, safe="")}?valueRenderOption=FORMATTED_VALUE',
                               timeout=60)
        if response.status_code == 400:                              # Sheets: "Unable to parse range" is how it says no such tab
            raise TabMissing(tab)
        response.raise_for_status()
        return automate.table_to_csv(response.json().get('values', []))
    return from_sheet


# ---------------------------------------------------------------- the planned dates the sheet shows
ENGINE_TAB = 'Engine'
ENGINE_COLUMNS = (('code', 'Asset ID'), ('date', 'Post date'))
SHEETS_EPOCH = datetime.date(1899, 12, 30)     # day 0 of a Google Sheets serial date: 46356 is Mon 30 Nov 2026
ENGINE_WORDS = 'the Engine tab\'s "Post date"'
POST_TAB_WORDS = 'the Post tabs\' "Schedule for"'


@dataclass
class Dates:
    """The day the sheet shows for each post code: from the Engine tab, else from the Post tabs."""
    by_code: dict = field(default_factory=dict)   # post code (lower case) -> 'YYYY-MM-DD'
    source: dict = field(default_factory=dict)    # post code (lower case) -> ENGINE_WORDS or POST_TAB_WORDS
    notes: dict = field(default_factory=dict)     # post code (lower case) -> [what was odd], told under the post
    engine: bool = False                          # True when the Engine tab was read

    def get(self, code):
        return self.by_code.get((code or '').lower())


def sheet_day(value):
    """A day as the sheet shows it -> 'YYYY-MM-DD' or None: a Sheets serial number (46356), or a date written out
    ('Mon 30 Nov 2026, 12:00', '30/11/2026', '2026-11-30'). Only the day counts: times are worked out in the app."""
    text = (value or '').strip()
    if re.fullmatch(r'\d{5}(?:\.\d+)?', text):
        return (SHEETS_EPOCH + datetime.timedelta(days=int(float(text)))).isoformat()
    return parse_date(text)


def engine_dates(text):
    """{code (lower case): {day, ...}} from the Engine tab's CSV text. Its headings are looked for in the first ten rows
    ("Asset ID" and "Post date", by the start of the heading). Raises TabProblem when they are not there."""
    table = list(csv.reader(io.StringIO((text or '').lstrip('\ufeff'))))
    for start, head in enumerate(table[:10]):
        at = {name: next((i for i, h in enumerate(head) if h.strip().lower().startswith(prefix.lower())), None)
              for name, prefix in ENGINE_COLUMNS}
        if None not in at.values():
            break
    else:
        raise TabProblem(f'The tab "{ENGINE_TAB}" has no row with the headings "Asset ID" and "Post date".')
    found = {}
    for r in table[start + 1:]:
        cell = lambda name: (r[at[name]] if at[name] < len(r) else '').strip()
        code, day = cell('code'), sheet_day(cell('date'))
        if code and day:
            found.setdefault(code.lower(), set()).add(day)
    return found


def read_dates(tab_reader):
    """The day the sheet shows for each post. The Engine tab's "Post date" first (one per post code); a code it does not
    give a day falls back to the "Schedule for" day in the Post tabs. A tab that is missing or cannot be read is passed
    over here: the Post tabs are checked strictly by read_history. Never raises."""
    dates = Dates()
    def read(tab):
        try:
            return tab_reader(tab)
        except Exception:                                            # noqa: BLE001 - a missing tab gives no dates, nothing more
            return None
    text = read(ENGINE_TAB)
    if text is not None:
        try:
            for code, days in engine_dates(text).items():
                if len(days) == 1:
                    dates.by_code[code], dates.source[code] = next(iter(days)), ENGINE_WORDS
                else:
                    dates.notes.setdefault(code, []).append(
                        f'the {ENGINE_TAB} tab gives this post more than one day ({", ".join(sorted(days))}), so it was not used')
            dates.engine = True
        except TabProblem:
            pass
    tabs = {}
    for tab in POST_TABS:
        text = read(tab)
        if text is None:
            continue
        try:
            rows = tab_rows(tab, text)
        except TabProblem:
            continue
        for _, cells in rows:
            day = sheet_day(cells['when']) if cells['code'] else None
            if day:
                tabs.setdefault(cells['code'].lower(), set()).add(day)
    for code, days in tabs.items():
        if code in dates.by_code:
            continue
        dates.by_code[code], dates.source[code] = min(days), POST_TAB_WORDS
        if len(days) > 1:
            dates.notes.setdefault(code, []).append(f'the Post tabs give this post different days ({", ".join(sorted(days))}); '
                                                    'the earliest was sent')
    return dates


# ---------------------------------------------------------------- the sheet to posts
@dataclass
class Post:
    key: str
    brand: str
    title: str
    kind: str
    body: dict                                   # the PUT body, without mediaAssetId or mediaAssetIds
    platforms: list
    images: list = field(default_factory=list)   # files to upload, in the order the app shows them (first is the cover)
    notes: list = field(default_factory=list)    # things to tell the owner of the script, not sent
    video: object = None                         # the packaged .mp4 for a video row, or None
    cover: object = None                         # its packaged _cover.png, or None
    handled: dict = field(default_factory=dict)  # {platform: Handled} for the platforms sent as handledOutside
    slot_from: str = ''                          # where the planned slot came from, in words, for --dry-run

    @property
    def image(self):
        return self.images[0] if self.images else None

    @property
    def app_platforms(self):
        return [p for p in self.platforms if p not in self.handled]

    @property
    def share(self):
        """'all' when the app posts none of it, 'some' when it posts part, 'none' when nothing is handled outside."""
        return 'none' if not self.handled else 'all' if not self.app_platforms else 'some'


def parse_date(value):
    """A date typed in "Scheduled for": 2026-12-24, 24/12/2026, 24 Dec 2026 or Dec 24, 2026 -> 'YYYY-MM-DD' or None."""
    text = (value or '').strip()
    months = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
    for pattern, order in ((r'(\d{4})-(\d{1,2})-(\d{1,2})', 'ymd'), (r'(\d{1,2})/(\d{1,2})/(\d{4})', 'dmy'),
                           (r'(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})', 'dMy'),
                           (r'([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})', 'Mdy')):
        m = re.search(pattern, text)
        if not m:
            continue
        a, b, c = m.groups()
        try:
            if order == 'ymd': y, mo, d = a, b, c
            elif order == 'dmy': d, mo, y = a, b, c
            elif order == 'dMy': d, mo, y = a, months[b[:3].lower()], c
            else: mo, d, y = months[a[:3].lower()], b, c
            return datetime.date(int(y), int(mo), int(d)).isoformat()
        except (KeyError, ValueError):
            continue
    return None


def slot_for(row, day=None, day_from=''):
    """-> ({slot fields for the body}, note or None). The day the sheet shows (`day`, from read_dates) as plannedDate, so the
    app needs no week 1; else week and day from "Week / day", else the date in "Scheduled for"."""
    if day:
        return {'plannedDate': day}, None
    week_day = (row.get('Week / day') or '').strip()
    week, day = gallery.parse_week_day(week_day)
    if week and day < 7:
        return {'plannedWeek': week, 'plannedWeekday': day + 1}, None
    if week:
        return {}, f'"{week_day}" has no weekday, so no planned slot was sent'
    scheduled = (row.get('Scheduled for') or '').strip()
    if scheduled:
        date = parse_date(scheduled)
        if date:
            return {'plannedDate': date}, None
        return {}, f'"Scheduled for" {scheduled!r} is not a date I can read (use 2026-12-24), so no planned slot was sent'
    return {}, 'no Week / day or Scheduled for, so no planned slot was sent'


def shot_for(check_notes, out_dir):
    """The product shot named by "Post with the image <file>" -> (path or None, note or None)."""
    m = SHOT_RE.search(check_notes or '')
    if not m:
        return None, None
    name = m.group(1).rstrip(',;:)"\'')
    if name.endswith('.'):
        name = name[:-1]
    path = Path(out_dir) / 'product-shots' / name
    if Path(name).name != name or Path(name).suffix.lower() not in ('.png', '.jpg', '.jpeg'):
        return None, f'the image {name!r} is not a plain .png or .jpg file name, sent without it'
    if not path.is_file():
        return None, f'the image {name} is not in {path.parent}, sent without it (run product_shots.py)'
    return path, None


def card_image(out_dir, brand, aid, platforms):
    """The packaged card image: the Instagram folder's if there is one, else the first platform's."""
    ordered = sorted(platforms, key=lambda p: p != 'Instagram')
    for platform in ordered:
        path = Path(out_dir) / 'posts' / brand / platform / aid / f'{aid}_{platform}.png'
        if path.is_file():
            return path
    return None


def slide_images(out_dir, brand, aid, platforms):
    """-> ([slide files in slide order], folder platform or None). package.py writes <AssetID>_<Platform>_01.png, _02.png, ...
    into each platform folder (LinkedIn gets one PDF instead). Use the Instagram folder's numbered PNGs if there are any, else
    the first other platform folder that has some. Sorted by the number, not by the text (so _2 comes before _10)."""
    for platform in sorted((p for p in platforms if p != 'LinkedIn'), key=lambda p: p != 'Instagram'):
        folder = Path(out_dir) / 'posts' / brand / platform / aid
        pattern = re.compile(re.escape(f'{aid}_{platform}_') + r'(\d+)\.png$')
        found = []
        if folder.is_dir():
            found = [(int(m.group(1)), f.name, f) for f in folder.iterdir() if f.is_file() and (m := pattern.match(f.name))]
        if found:
            return [f for _, _, f in sorted(found)], platform
    return [], None


def video_files(out_dir, brand, aid, platforms):
    """-> (mp4, cover or None, platform folder) or (None, None, None). package.py copies the same video.mp4 into every platform
    folder (<AssetID>_<Platform>.mp4, and <AssetID>_<Platform>_cover.png when there is a cover), so the files are byte for byte the
    same. The Instagram folder's is used if it has an mp4, else the first platform folder that has one; the cover comes from the
    same folder."""
    for platform in sorted(platforms, key=lambda p: p != 'Instagram'):
        folder = Path(out_dir) / 'posts' / brand / platform / aid
        mp4 = folder / f'{aid}_{platform}.mp4'
        if mp4.is_file():
            cover = folder / f'{aid}_{platform}_cover.png'
            return mp4, (cover if cover.is_file() else None), platform
    return None, None, None


def slot_source(row, slot, day_from):
    """Where the slot came from, in words: 'the Engine tab's "Post date"', '"Week / day" (no date in the sheet)', ..."""
    if 'plannedDate' in slot and day_from:
        return day_from
    if 'plannedWeek' in slot:
        return '"Week / day" (no date from the sheet\'s tabs)'
    return '"Scheduled for"' if slot else ''


def build_posts(rows, out_dir, only=None, brand_filter=None, only_status=None, history=None, history_only=False, dates=None):
    """-> ([Post], [(key, reason)]) for the rows that were packaged. Skipped rows are returned, not hidden.

    `history` (read_history) says which platforms the owner already handled. A row whose platforms are all handled needs no rendered
    files and sends none. With `history_only`, only rows that have a handled platform are built, and none sends files."""
    posts, skipped, seen = [], [], set()
    for row in rows:
        fmt, aid = (row.get('Format') or '').strip(), (row.get('Asset ID') or '').strip()
        kind = kind_of(fmt)
        if not kind and not aid:
            continue                                   # an empty line in the sheet
        label = aid or f'(row titled {(row.get("Title") or "").strip()[:30]!r})'
        if only and aid not in only:
            continue
        if only_status and (row.get('Status') or '').strip().lower() not in only_status:
            continue
        brand = (row.get('Brand') or '').strip()
        if brand_filter and brand.lower() != brand_filter.lower():
            continue
        if not aid or aid.lower() == 'text only' or not SAFE_ID.match(aid) or len(aid) > 40:
            skipped.append((label, 'no usable Asset ID (letters, numbers, - and _ only, up to 40)')); continue
        if not kind:
            skipped.append((aid, f'Format {fmt!r} is not one the generator makes')); continue
        if aid.lower() in seen:
            skipped.append((aid, 'Asset ID used by more than one row, later row skipped')); continue
        seen.add(aid.lower())
        if not brand:
            skipped.append((aid, 'no Brand')); continue
        if history and aid.lower() in history.problems:
            skipped.append((aid, '; '.join(history.problems[aid.lower()]))); continue
        want = platforms_for(row)
        handled = {p: h for p, h in ((history.by_code.get(aid.lower()) if history else None) or {}).items() if p in want}
        if history_only and not handled:
            continue
        packaged = [p for p in want if (Path(out_dir) / 'posts' / brand / p / aid).is_dir()]
        # Platforms handled outside need nothing packaged. With --history-only nothing is packaged for the others either.
        found = want if history_only else [p for p in want if p in packaged or p in handled]
        if not found:
            skipped.append((aid, 'not packaged (no folder under posts/; run package.py)')); continue
        title = (row.get('Title') or '').strip() or aid
        captions = captions_in(row.get('Content') or '', kind == 'text')
        variants, notes = [], []
        if not history_only and len(found) < len(want):
            notes.extend(f'{p}: not packaged yet, so not sent' for p in want if p not in found)
        for platform in found:
            text, warned = caption_for(platform, captions)
            text = text.strip()
            notes.extend(f'{platform}: {w}' for w in warned)
            if not text:
                notes.append(f'{platform}: no caption, variant left out'); continue
            variants.append({'platform': platform, 'caption': text})
        if not variants:
            skipped.append((aid, 'no caption for any platform')); continue
        day = dates.get(aid) if dates else None
        day_from = dates.source.get(aid.lower(), '') if dates else ''
        slot, slot_note = slot_for(row, day, day_from)
        if slot_note:
            notes.append(slot_note)
        if dates:
            notes.extend(dates.notes.get(aid.lower(), []))
        sent = {v['platform'] for v in variants}
        handled = {p: h for p, h in handled.items() if p in sent}
        for p in sorted(set(want) & set(((history.by_code.get(aid.lower())) if history else None) or {}) - sent, key=want.index):
            notes.append(f'{p}: marked Yes in its Post tab, but it has no caption here, so nothing was recorded for it')
        body = {'brand': brand, 'title': title, 'format': kind, **slot, 'variants': variants}
        if handled:
            body['handledOutside'] = [{'platform': p, 'at': iso_utc(handled[p].at)} for p in PLATFORMS if p in handled]
        for name, value in (('campaign', row.get('Campaign')), ('pillar', row.get('Pillar')),
                            ('checkNotes', row.get('Check before posting'))):
            if (value or '').strip():
                body[name] = value.strip()
        link = (row.get('Link') or '').strip()
        if link:
            if link.lower().startswith('https://'):
                body['link'] = link
            else:
                notes.append(f'Link {link!r} does not start with https://, left out')
        images = []
        carries_files = not history_only and any(v['platform'] not in handled for v in variants)
        if not carries_files:
            pass                                       # nothing the app will post, or --history-only: no files, none needed
        elif kind == 'card':
            image = card_image(out_dir, brand, aid, [v['platform'] for v in variants])
            if image is None:
                skipped.append((aid, 'card image not found under posts/ (run package.py)')); continue
            images = [image]
        elif kind == 'text':
            image, shot_note = shot_for(row.get('Check before posting'), out_dir)
            if image:
                images = [image]
            if shot_note:
                notes.append(shot_note)
        elif kind == 'carousel':
            images, _ = slide_images(out_dir, brand, aid, [v['platform'] for v in variants])
            if not images:
                notes.append('no numbered slide images found under posts/ (LinkedIn has only a PDF), so no images were sent '
                             'and the app will treat the post as posted by hand (run package.py)')
            elif len(images) > MAX_SLIDES:
                notes.append(f'{len(images)} slides, but the app keeps at most {MAX_SLIDES} images in a post: sent the first '
                             f'{MAX_SLIDES}, not sent: {", ".join(i.name for i in images[MAX_SLIDES:])}')
                images = images[:MAX_SLIDES]
        video = cover = None
        if kind == 'video' and carries_files:
            video, cover, _ = video_files(out_dir, brand, aid, found)
            if not video:
                notes.append('no packaged video (.mp4) found under posts/, so no file was sent and the app will treat the post as '
                             'posted by hand (run package.py)')
            elif not cover:
                notes.append('no cover image (_cover.png) next to the video, so the app picks its own cover')
        posts.append(Post(aid, brand, title, kind, body, [v['platform'] for v in variants], images, notes, video, cover, handled,
                          slot_source(row, slot, day_from)))
    return posts, skipped


def slot_text(body, source=''):
    if 'plannedWeek' in body:
        text = f'week {body["plannedWeek"]}, {gallery.DAYS[body["plannedWeekday"] - 1]}'
    else:
        text = body.get('plannedDate') or 'none'
    return f'{text} (from {source})' if source else text


def fingerprint(post, images, video=None):
    """Hash of the body and of every image's bytes in order. No image or one image keeps the original layout, so posts sent
    before carousels had images stay as they were, except carousels, which now get slides and so change. A post with a video
    adds the video's SHA-256 (the images are then just its cover), so a video row sent earlier without a file counts as changed."""
    digests = [hashlib.sha256(b).hexdigest() for b in images]
    if video:
        data = {'body': post.body, 'video': video, 'image': digests[0] if digests else None}
    elif len(digests) <= 1:
        data = {'body': post.body, 'image': digests[0] if digests else None}
    else:
        data = {'body': post.body, 'images': digests}
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


# ---------------------------------------------------------------- the local state file
def load_state(out_dir, url):
    try:
        state = json.loads((Path(out_dir) / STATE_NAME).read_text(encoding='utf-8'))
        if state.get('url') == url and isinstance(state.get('posts'), dict):
            return state
    except (OSError, ValueError, AttributeError):
        pass
    return {'url': url, 'posts': {}}                # another address or no file: start again


def save_state(out_dir, state):
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / STATE_NAME).write_text(json.dumps(state, indent=1), encoding='utf-8')


# ---------------------------------------------------------------- what the app can see
def norm(name):
    return re.sub(r'[\W_]+', '', (name or '').lower())


def match_brand(name, who):
    """-> [(workspace, brand)] the app would match: brand names first, then workspaces with exactly one brand."""
    pairs = [(w, b) for w in who.get('workspaces', []) for b in w.get('brands', [])]
    hits = [(w, b) for w, b in pairs if norm(b.get('name')) == norm(name)]
    if not hits:
        hits = [(w, w['brands'][0]) for w in who.get('workspaces', []) if len(w.get('brands', [])) == 1 and norm(w.get('name')) == norm(name)]
    return hits


def accounts_on(brand, platform):
    want = platform.lower()
    return [a for a in brand.get('accounts', []) if (a.get('platform') or '').lower() in (want, 'twitter' if want == 'x' else want)]


def sheet_usage(posts):
    """{brand: {platform, ...}} from posts or rows."""
    use = {}
    for p in posts:
        use.setdefault(p.brand, set()).update(p.platforms)
    return use


def problems_in(use, who):
    """Plain sentences for every sheet brand or platform the app cannot place."""
    out = []
    for brand, platforms in sorted(use.items()):
        hits = match_brand(brand, who)
        if not hits:
            continue                                     # skipped, not a problem: see unknown_brands
        if len(hits) > 1:
            out.append(f'brand {brand!r}: matches {len(hits)} brands in the app ({", ".join(b["name"] for _, b in hits)}); rename one')
        else:
            for platform in PLATFORMS:
                if platform not in platforms:
                    continue
                accounts = accounts_on(hits[0][1], platform)
                if not accounts:
                    out.append(f'brand {brand!r}: no {platform} account in the app (the {platform} variants will be skipped)')
                elif len(accounts) > 1:
                    names = ', '.join(a['name'] for a in accounts)
                    out.append(f'brand {brand!r}: {len(accounts)} {platform} accounts ({names}); the app will not guess, '
                               'so these posts will be refused until the brand has one')
    return out


def today_in_uk():
    return datetime.datetime.now(LONDON).date().isoformat()


def wanted_rows(rows, only=None, brand=None, only_status=None):
    """The rows a run looks at: not empty, and inside --only, --brand and --only-status."""
    out = []
    for row in rows:
        b, aid = (row.get('Brand') or '').strip(), (row.get('Asset ID') or '').strip()
        if not kind_of(row.get('Format')) and not aid:
            continue
        if only and aid not in only:
            continue
        if only_status and (row.get('Status') or '').strip().lower() not in only_status:
            continue
        if brand and b.lower() != brand.lower():
            continue
        out.append(row)
    return out


def unknown_brands(rows, who):
    """{sheet brand: number of rows} for brands the app has no brand or single-brand workspace for. Those rows are left out
    (the owner sets such accounts up by hand); they are not an error."""
    counts = {}
    for row in rows:
        b = (row.get('Brand') or '').strip()
        if b and not match_brand(b, who):
            counts[b] = counts.get(b, 0) + 1
    return counts


def skipped_brand_line(brand, n, verb='Skipped'):
    return f'{verb} {n} row{"s" if n != 1 else ""} for brand {brand!r}: no brand with that name in the app.'


def handled_text(post):
    """'Facebook 2026-11-30 12:00 UK (2026-11-30T12:00:00Z); Instagram ...', or 'nothing'."""
    if not post.handled:
        return 'nothing'
    return '; '.join(f'{p} {h.text} UK ({iso_utc(h.at)})' for p, h in post.handled.items())


def history_totals(posts, history):
    """'212 posts: 148 fully handled outside, 20 partly, 44 for the app'."""
    counts = {kind: sum(1 for p in posts if p.share == kind) for kind in ('all', 'some', 'none')}
    return (f'{len(posts)} post{"s" if len(posts) != 1 else ""}: {counts["all"]} fully handled outside, {counts["some"]} partly, '
            f'{counts["none"]} for the app')


# ---------------------------------------------------------------- output
class Say:
    """print() that can never show the import key."""
    def __init__(self, secret=''):
        self.secret = secret

    def __call__(self, text=''):
        print(str(text).replace(self.secret, '[key]') if self.secret else str(text), flush=True)


def describe_error(e):
    lines = [f'{e.message} (HTTP {e.status})' if e.status else e.message]
    lines += [f'    {f.get("path") or "(post)"}: {f.get("message")}' for f in e.fields if isinstance(f, dict)]
    return lines


def dates_summary(rows, dates):
    """One line on where the planned dates come from, counted over the rows."""
    counts = {}
    for row in rows:
        aid = (row.get('Asset ID') or '').strip()
        source = (dates.source.get(aid.lower()) if dates and dates.get(aid) else None)
        if source is None:
            slot, _ = slot_for(row)
            source = slot_source(row, slot, '') or 'nowhere (no date in the sheet\'s tabs, no Week / day, no Scheduled for)'
        counts[source] = counts.get(source, 0) + 1
    order = [ENGINE_WORDS, POST_TAB_WORDS]
    parts = [f'{counts[k]} from {k}' for k in sorted(counts, key=lambda k: (order.index(k) if k in order else 9, k))]
    return f'Planned dates for {len(rows)} row{"s" if len(rows) != 1 else ""}: ' + '; '.join(parts) if parts else 'Planned dates: no rows.'


def workspace_dates_note(w, dates):
    """What the app will do with times and dates for one workspace, in words."""
    if dates and dates.by_code:
        where = f'planned dates come from the sheet ({ENGINE_WORDS}' + (f', else {POST_TAB_WORDS})' if dates.engine else ')') \
            if dates.engine else f'planned dates come from the sheet ({POST_TAB_WORDS}; no Engine tab found)'
        times = 'times from its saved posting times' if w.get('scheduleSettingsSaved') else \
            'times from the app\'s default posting times'
        return f'   ({"schedule settings saved" if w.get("scheduleSettingsSaved") else "no schedule settings saved"}: {where}; {times})'
    if w.get('scheduleSettingsSaved'):
        return ('   (schedule settings saved: no dates read from the sheet (pass --post-tabs DIR with Engine.csv), so rows with a '
                'Week / day use its week 1)')
    return ('   (no schedule settings saved: no dates read from the sheet (pass --post-tabs DIR with Engine.csv), so rows with '
            'only a Week / day would get no planned times)')


def show_check(who, use, say, skipped=None, dates=None, rows=None):
    say(f'Organisation: {who.get("organisation", {}).get("name", "?")}')
    for w in who.get('workspaces', []):
        say(f'  Workspace {w.get("name")} [{w.get("timezone", "?")}]{workspace_dates_note(w, dates)}')
        for b in w.get('brands', []):
            accounts = ', '.join(f'{a.get("platformLabel") or a.get("platform")} {a.get("displayName") or a.get("name")}'
                                 for a in b.get('accounts', [])) or 'no accounts'
            say(f'    Brand {b.get("name")}: {accounts}')
    say('Sheet brand -> app:')
    for brand, platforms in sorted(use.items()):
        hits = match_brand(brand, who)
        if len(hits) == 1:
            w, b = hits[0]
            cells = []
            for platform in PLATFORMS:
                if platform in platforms:
                    found = accounts_on(b, platform)
                    cells.append(f'{platform}: ' + (found[0].get('displayName') or found[0]['name'] if len(found) == 1
                                                    else 'NO ACCOUNT' if not found else f'{len(found)} ACCOUNTS'))
            say(f'  {brand} -> workspace {w["name"]} / brand {b["name"]} ({"; ".join(cells)})')
        else:
            say(f'  {brand} -> NO MATCH (skipped)' if not hits else f'  {brand} -> AMBIGUOUS ({len(hits)} matches)')
    if rows is not None:
        say(dates_summary(rows, dates))
    found = problems_in(use, who)
    say('Everything in the sheet has a match.' if not found else f'{len(found)} thing(s) to fix before sending:')
    for p in found:
        say(f'  - {p}')
    if skipped:
        say('Skipped (left out of every send, not an error):')
        for b, n in sorted(skipped.items()):
            say(f'  - {skipped_brand_line(b, n, "Skips")}')
    return found


# ---------------------------------------------------------------- the run
def run(csv_path, out_dir, url, key, only=None, brand=None, force=False, dry_run=False, check=False,
        transport=urllib_transport, sleep=time.sleep, say=None, outcomes=None, only_status=None, tab_reader=None, history_only=False):
    """Returns the exit code: 0 all good, 1 something was refused or failed.

    `outcomes`, if given, is a list that gets one (key, word, [lines]) per post as it is dealt with, where word is a key of WORDS
    ('created', 'refused', 'skipped', 'not sent', ...) and the lines are the ones printed under the post. pull.py reads it.

    `tab_reader` (tab name -> CSV text) reads the owner's Post tabs, so what he already scheduled or posted by hand is sent as
    handledOutside. `history_only` sends only that, for the rows that have any. A missing tab or column returns 2 before anything is sent."""
    say = say or Say(key or '')
    with open(csv_path, newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    if check:
        # --check is about the names in the sheet, whether or not packaging has happened yet.
        use = {}
        for row in rows:
            b, aid = (row.get('Brand') or '').strip(), (row.get('Asset ID') or '').strip()
            if b and kind_of(row.get('Format')) and aid and aid.lower() != 'text only' and (not only or aid in only) \
                    and (not brand or b.lower() == brand.lower()) \
                    and (not only_status or (row.get('Status') or '').strip().lower() in only_status):
                use.setdefault(b, set()).update(platforms_for(row))
        try:
            who = Client(url, key, transport, sleep).whoami()
        except Unauthorized:
            say('The import key was refused (401): it is wrong or revoked. Make a new one in the app under System > Import keys.')
            return 1
        except (Unreachable, RateLimited, ApiError) as e:
            say(f'Could not ask the app who this key is: {e if not isinstance(e, ApiError) else e.message}')
            return 1
        wanted = wanted_rows(rows, only, brand, only_status)
        skipped_brands = unknown_brands(wanted, who)
        dates = read_dates(tab_reader) if tab_reader is not None else None
        kept = [r for r in wanted if (r.get('Brand') or '').strip() not in skipped_brands]
        return 1 if show_check(who, use, say, skipped_brands, dates, kept) else 0

    history = None
    if history_only and tab_reader is None:
        say('--history-only needs the Post tabs: set SHEET_ID and GOOGLE_CREDENTIALS, or pass --post-tabs with a folder of CSV exports '
            '(see docs/publisher.md).')
        return 2
    if tab_reader is not None:
        try:
            history = read_history(tab_reader)
        except TabProblem as e:
            say(f'{e} Nothing was sent.')
            return 2
        in_sheet = {(r.get('Asset ID') or '').strip().lower() for r in rows}
        for code, found in sorted(history.by_code.items()):
            if code not in in_sheet and code not in history.problems:
                first = next(iter(found.values()))
                say(f'warning: {code} says Yes in "{first.tab}" (row {first.row}) but there is no post with that code in the Social posts '
                    'tab, so nothing was sent for it')
    dates = read_dates(tab_reader) if tab_reader is not None else None
    who, skipped_brands = None, {}
    if not dry_run:
        client = Client(url, key, transport, sleep)
        try:
            who = client.whoami()
        except Unauthorized:
            say('The import key was refused (401): it is wrong or revoked. Make a new one in the app under System > Import keys.')
            return 1
        except Unreachable as e:
            say(f'Could not reach {url} ({e}). Nothing was sent.')
            return 1
        except RateLimited as e:
            say(f'Stopped: {e}. Try again later.')
            return 1
        except ApiError as e:
            say('Could not check the key: ' + '; '.join(describe_error(e)))
            return 1
        # Rows for a brand the app does not have are left out, with one line per brand, and do not change the exit code.
        skipped_brands = unknown_brands(wanted_rows(rows, only, brand, only_status), who)
        rows = [r for r in rows if (r.get('Brand') or '').strip() not in skipped_brands]
    posts, skipped = build_posts(rows, out_dir, only, brand, only_status, history, history_only, dates)
    if history is not None:
        say(history_totals(posts, history))
    if dates is not None:
        say(dates_summary(wanted_rows(rows, only, brand, only_status), dates))
    if dry_run:
        state = load_state(out_dir, url)
        say(f'Dry run: {len(posts)} post(s) would be sent to {url or "(PUBLISHER_URL not set)"}. Nothing is sent.')
        for p in posts:
            sizes = ', '.join(f'{v["platform"]} {len(v["caption"])} chars' for v in p.body['variants'])
            if p.video:
                vsha, vsize = hash_file(p.video)
                data = [p.cover.read_bytes()] if p.cover else []
                same = state['posts'].get(p.key, {}).get('hash') == fingerprint(p, data, vsha)
            else:
                data = [f.read_bytes() for f in p.images if f.is_file()]
                same = len(data) == len(p.images) and state['posts'].get(p.key, {}).get('hash') == fingerprint(p, data)
            say(f'{p.key}  brand={p.brand}  campaign={p.body.get("campaign", "-")}  format={p.kind}  '
                f'slot={slot_text(p.body, p.slot_from)}')
            if p.body.get('plannedDate') and p.body['plannedDate'] < today_in_uk():
                say('    note: the planned date is in the past: the app keeps it and works out no time (the owner chooses one '
                    'when approving)')
            say(f'    platforms: {sizes}')
            if history is not None:
                say(f'    handled outside the app: {handled_text(p)}')
                say(f'    the app will post: {", ".join(p.app_platforms) or "nothing"}')
            unchanged = '   (unchanged since the last send: would not be sent again)' if same and not force else ''
            if p.share == 'all' or history_only:
                say(f'    no files sent{unchanged}')
            elif p.kind == 'video':
                if p.video:
                    say(f'    video: {p.video.as_posix()}  ({human(vsize)}){unchanged}')
                    say(f'    cover: {p.cover.as_posix() if p.cover else "none"}')
                    if f'{p.brand}|{vsha}' in state.get('uploads', {}) and not same:
                        say('    an interrupted upload of this video is remembered: it would carry on with the missing parts')
                    if vsize > MAX_VIDEO:
                        say('    note: the video is over 500 MiB, the app would refuse it')
                else:
                    say('    video: none')
            elif len(p.images) <= 1:
                say(f'    image: {p.images[0].as_posix() if p.images else "none"}{unchanged}')
            else:
                say(f'    images: {len(p.images)}, in this order{unchanged}')
                for n, f in enumerate(p.images, 1):
                    say(f'      {n}. {f.as_posix()}')
            for n in p.notes:
                say(f'    note: {n}')
        for k, reason in skipped:
            say(f'{k}  skipped: {reason}')
        return 0

    for b, n in sorted(skipped_brands.items()):
        say(skipped_brand_line(b, n))
    for p in problems_in(sheet_usage(posts), who):
        say(f'warning: {p}')

    state = load_state(out_dir, url)
    counts, refused, aborted, images_sent = {}, [], None, 0
    videos_sent = video_bytes = videos_stored = 0
    uploads = state.setdefault('uploads', {})
    save = lambda: save_state(out_dir, state)
    for index, p in enumerate(posts):
        files = p.images + ([p.cover] if p.cover else [])
        data = [f.read_bytes() for f in files]
        vsha = vsize = None
        if p.video:
            vsha, vsize = hash_file(p.video)
        digest = fingerprint(p, data, vsha)
        word, detail, vwarn = None, [], []
        too_big = [f.name for f, b in zip(files, data) if len(b) > MAX_IMAGE]
        if p.video and not vsize:
            word, detail = 'refused', [f'video {p.video.name} is empty']
        elif p.video and vsize > MAX_VIDEO:
            word, detail = 'refused', [f'video {p.video.name} is {human(vsize)}, over the app\'s limit of 500 MiB']
        elif too_big:
            word, detail = 'refused', [f'image {too_big[0]} is over 8 MB']
        elif not force and state['posts'].get(p.key, {}).get('hash') == digest:
            word, detail = 'unchanged', ['same as last time, not sent']
        else:
            try:
                body = dict(p.body)
                ids = []
                for f, b in zip(p.images, data):
                    try:
                        ids.append(client.upload(p.brand, f.name, b)['mediaAssetId'])
                    except (Unauthorized, RateLimited, Unreachable):
                        raise
                    except ApiError as e:
                        e.message = f'{f.name}: {e.message}'
                        raise
                if len(ids) == 1:
                    body['mediaAssetId'] = ids[0]              # one image stays in the single-id form, so old pushes stay unchanged
                elif ids:
                    body['mediaAssetIds'] = ids
                video = None
                if p.video:
                    cover_id = None
                    if p.cover:
                        try:
                            cover_id = client.upload(p.brand, p.cover.name, data[0])['mediaAssetId']
                        except ApiError as e:
                            if isinstance(e, Unauthorized):
                                raise
                            e.message = f'{p.cover.name}: {e.message}'
                            raise
                    try:
                        video = send_video(client, p.brand, p.video, vsha, vsize, cover_id, uploads, save,
                                           lambda text, k=p.key: say(f'{k}  {text}'))
                    except ApiError as e:
                        if isinstance(e, Unauthorized):
                            raise
                        e.message = f'{p.video.name}: {e.message}'
                        raise
                    vwarn = [str(w) for w in video.get('warnings') or []]
                    if video.get('fastStart') is False and not any('fast' in w.lower() for w in vwarn):
                        vwarn.append('the video is not exported with fast start (the index is at the end of the file), so Instagram may '
                                     'refuse it; export it again with ffmpeg -movflags +faststart')
                    body['videoAssetId'] = video['mediaAssetId']
                    body['coverMediaAssetId'] = cover_id      # null when there is no cover, so an old cover cannot come back
                    ids = [cover_id] if cover_id else []
                result = client.put_post(p.key, body)
                word = result.get('outcome') if result.get('outcome') in OUTCOMES else 'errored'
                if word == 'errored':
                    detail = [f'unexpected outcome {result.get("outcome")!r}']
                else:
                    images_sent += len(ids)
                    if video:
                        videos_sent += 1; video_bytes += vsize; videos_stored += 1 if video['reused'] and not video['uploaded'] else 0
                    before = state['posts'].get(p.key, {}).get('handled') or []
                    state['posts'][p.key] = {'hash': digest, 'outcome': word, 'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds')}
                    if p.handled:
                        state['posts'][p.key]['handled'] = sorted(p.handled)
                    dropped = [x for x in before if x not in p.handled]
                    save_state(out_dir, state)
                    detail = [result.get('message') or '']
                    if p.handled:
                        detail.append(f'handled outside the app: {handled_text(p)}')
                    if dropped:
                        detail.append(f'{", ".join(dropped)} no longer say Yes in the sheet. The app keeps them as handled outside and '
                                      'will not post them; to hand one back, use Undo on the post page in the app')
                    if video:
                        if video['reused'] and not video['uploaded']:
                            detail.append(f'video sent ({human(vsize)}): the app already had these exact bytes, nothing was uploaded')
                        else:
                            total = video['resumed'] + video['uploaded']
                            carried = f', carried on from an earlier upload ({video["resumed"]} of {total} parts were already there)' if video['resumed'] else ''
                            detail.append(f'video sent ({human(vsize)}){carried}')
                        if ids:
                            detail.append('cover image sent')
                        detail += [f'video warning: {w}' for w in vwarn]
                    elif ids:
                        detail.append(f'{len(ids)} image{"s" if len(ids) != 1 else ""} sent')
                    if result.get('webPath'):
                        detail.append(url.rstrip('/') + result['webPath'])
                    for v in result.get('variants', []):
                        if v.get('status') == 'skipped':
                            detail.append(f'{v.get("platform")}: skipped, {v.get("skipReason")}')
                        for w in v.get('warnings') or []:
                            detail.append(f'{v.get("platform")}: warning, {w}')
                    detail += [f'warning: {w}' for w in result.get('warnings') or []]
            except Unauthorized:
                aborted = 'The import key was refused (401): it is wrong or revoked. Stopped.'
            except RateLimited as e:
                aborted = f'Stopped: {e}. Run again later; what was sent is remembered.'
            except Unreachable as e:
                aborted = f'Stopped: lost contact with {url} ({e}). Run again later; what was sent is remembered.'
            except ApiError as e:
                word = 'refused' if e.status < 500 else 'errored'
                detail = describe_error(e) + [f'video warning: {w}' for w in vwarn]
                if e.status == 409:
                    detail[0] += ' (not retried; change it in the app or see docs/publisher.md)'
        if aborted:
            counts['not sent'] = len(posts) - index
            say(f'{p.key}  not sent')
            if outcomes is not None:
                outcomes.append((p.key, 'not sent', [aborted]))
            break
        counts[word] = counts.get(word, 0) + 1
        say(f'{p.key}  {WORDS[word]}  ({", ".join(p.platforms)})')
        lines = [d for d in detail if d] + [f'note: {n}' for n in p.notes]
        for line in lines:
            say(f'    {line}')
        if outcomes is not None:
            outcomes.append((p.key, word, lines))
        if word in ('refused', 'errored'):
            refused.append(p.key)
    if aborted:
        say(aborted)
    for k, reason in skipped:
        say(f'{k}  skipped: {reason}')
        if outcomes is not None:
            outcomes.append((k, 'skipped', [reason]))
    counts['skipped'] = len(skipped)
    shown = [f'{counts[w]} {WORDS[w]}' for w in ('created', 'updated', 'unchanged', 'reopened_for_approval', 'refused', 'errored',
                                                  'not sent', 'skipped') if counts.get(w)]
    if videos_sent:
        shown.append(f'{videos_sent} video{"s" if videos_sent != 1 else ""} sent ({human(video_bytes)}'
                     + (f'; {videos_stored} already in the app, not uploaded' if videos_stored else '') + ')')
    if images_sent:
        shown.append(f'{images_sent} image{"s" if images_sent != 1 else ""} sent')
    if skipped_brands:
        shown.append(f'{sum(skipped_brands.values())} rows left out for brands the app does not have')
    say(f'\nSent to {url}: ' + ', '.join(shown) if shown else '\nNothing to send.')
    return 1 if refused or aborted else 0


def settings_problem(url, key):
    """The plain-English problem with PUBLISHER_URL / PUBLISHER_IMPORT_KEY, or None when both are usable."""
    missing = [n for n, v in (('PUBLISHER_URL', url), ('PUBLISHER_IMPORT_KEY', key)) if not v]
    if missing:
        return f'set {" and ".join(missing)} (see docs/publisher.md)'
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != 'https' and not (parts.scheme == 'http' and parts.hostname in ('localhost', '127.0.0.1', '::1')):
        return 'PUBLISHER_URL must start with https:// (the key is sent with every request)'
    if not parts.hostname or parts.path.strip('/') or parts.query:
        return 'PUBLISHER_URL should be just the address, for example https://social.ideasquared.co.uk'
    return None


def main(argv=None, env=None, transport=urllib_transport, sleep=time.sleep):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('csv', help='sheet CSV export of the Social posts tab')
    ap.add_argument('--out', default='out', help='output folder that holds posts/ (default: out)')
    ap.add_argument('--only', default='', help='comma-separated Asset IDs')
    ap.add_argument('--only-status', default='', help='comma-separated values of the Status column (any case), for example Draft')
    ap.add_argument('--brand', default='', help='only this brand')
    ap.add_argument('--check', action='store_true', help='ask the app what it can see and flag sheet names it cannot match')
    ap.add_argument('--dry-run', action='store_true', help='show what would be sent; call nothing')
    ap.add_argument('--force', action='store_true', help='send every post again, even if it is unchanged since last time')
    ap.add_argument('--history-only', action='store_true',
                    help='send only what the owner already handled by hand (the Post tabs), for rows that have any Yes; no files')
    ap.add_argument('--post-tabs', default='', metavar='DIR',
                    help='read the Post tabs from CSV exports named "<tab name>.csv" in this folder, not from the sheet')
    ap.add_argument('--no-history', action='store_true', help='do not read the Post tabs (the app may post what is already scheduled)')
    a = ap.parse_args(argv)
    only = {s.strip() for s in a.only.split(',') if s.strip()} or None
    only_status = {s.strip().lower() for s in a.only_status.split(',') if s.strip()} or None
    if not Path(a.csv).is_file():
        print(f'error: {a.csv} not found', file=sys.stderr); return 2
    url, key = (env.get('PUBLISHER_URL') or '').strip(), (env.get('PUBLISHER_IMPORT_KEY') or '').strip()
    if not a.dry_run:
        problem = settings_problem(url, key)
        if problem:
            print(f'error: {problem}', file=sys.stderr); return 2
    reader = None
    if a.check and a.post_tabs:
        reader = tab_reader_for(env, a.post_tabs)                   # only for where the dates come from; nothing is required
    if not a.check and not a.no_history:
        try:
            reader = tab_reader_for(env, a.post_tabs or None)
        except Exception as e:                                    # noqa: BLE001 - a bad key file, a missing package
            print(f'error: could not set up reading the Post tabs ({type(e).__name__}: {e})', file=sys.stderr); return 2
        if reader is None and not a.history_only:
            if not a.dry_run:
                print('error: the Post tabs could not be read (set SHEET_ID and GOOGLE_CREDENTIALS, or pass --post-tabs DIR). '
                      'Without them, posts you already scheduled or posted by hand would be sent as ordinary posts, and the app '
                      'could post them again. Nothing was sent. To send without them on purpose, add --no-history.', file=sys.stderr)
                return 2
            print('warning: the Post tabs were not read (set SHEET_ID and GOOGLE_CREDENTIALS, or pass --post-tabs DIR), so this dry '
                  'run shows posts you already scheduled or posted by hand as ordinary posts, and no dates from the sheet. A real '
                  'run will refuse to send without them (or add --no-history to send without them on purpose). '
                  'See docs/publisher.md.', file=sys.stderr)
    try:
        return run(a.csv, a.out, url.rstrip('/'), key, only, a.brand or None, a.force, a.dry_run, a.check, transport, sleep, Say(key), None,
                   only_status, reader, a.history_only)
    except OSError as e:
        print(f'error: {type(e).__name__} while reading files: {e.filename or ""}', file=sys.stderr); return 1


if __name__ == '__main__':
    sys.exit(main())
