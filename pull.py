#!/usr/bin/env python3
"""Build the drafts that are waiting in social-publisher, and send the finished posts back for approval.

    python pull.py                         # claim up to 10 waiting drafts, build them, send the posts, report each result
    python pull.py --limit 3               # claim at most 3 (the app allows 1 to 20)
    python pull.py --only ISQ-C07,CG-V02   # build just those drafts
    python pull.py --dry-run               # list the waiting drafts; claim nothing, build nothing
    python pull.py --clean                 # delete each built draft's folder once the app has it, and folders over 24 hours old

The owner (or the drafting task) writes drafts in the app. This script asks the app for drafts that are waiting (a "claim": the
app lends them to this computer for 30 minutes), turns each into one row in the same shape as the sheet, and runs the build steps
on that row alone: claims check, render, image check, PDFs and alt text, packaging. If the checks pass, the post is sent
with publisher_push's own code (it lands in "Needs approval", exactly like a post from the sheet) and the draft is reported as
built. If a check fails or the render breaks, nothing is sent and the draft is reported as failed, with the reasons, so the owner
sees them on the Drafts screen. One draft failing never stops the others. See docs/publisher.md.

Settings come from the environment:

  PUBLISHER_URL         the app's address, for example https://social.ideasquared.co.uk
  PUBLISHER_IMPORT_KEY  an import key whose scope is "build" or "full". Never printed, never written to a file.

Everything is made under out-drafts/ (--out to change it), one folder per draft, so a run here never touches the out/ folder that
the sheet flow uses. The app, not a local file, remembers what is built. Nothing is published from here.

Music for a video: the draft's own "music" if it names one of the brand's tracks (or says no), otherwise a track chosen from the
draft key, so building the same draft again gives the same track. The sheet's rotation is not used (see music.rotation).

Trend drafts (the draft's "kind" is "trend"): the post goes to the app's Trends page, not to approval, and someone adds the
platform's trending sound in the TikTok or Instagram app. So the video is silent unless the draft's music names one of the brand's
tracks, and the post is sent with kind, trendSound and trendUseBy from the draft (publisher_push reads them from the row).

With --clean, a draft's folder (out-drafts/<key>/) is deleted as soon as the app has taken its post and the built result
(also when the app then calls the claim stale: the post was already uploaded). A failed draft's folder is kept, to look at.
At the start of a run, --clean also deletes any draft folder that has not changed for 24 hours. Only folders directly inside
the work folder are ever deleted. Without --clean nothing is deleted, except a draft's own folder when it is built again.

Drafts that need game footage (the draft's "buildOn" is "local") are never claimed here: the claim asks for buildOn "any".
trend_build.py builds those on the owner's PC.

Exit code: 0 if every claimed draft was built (or was edited in the app meanwhile, which is not a fault) or there was nothing to
build, 1 if a draft failed or the app could not be reached or refused something, 2 for missing settings or bad options.
"""
import argparse, csv, hashlib, json, os, re, shutil, socket, subprocess, sys, time, urllib.parse
from pathlib import Path

import gallery
import music
import publisher_push as pp
from captions import PLATFORMS
from package import SAFE_ID

HERE = Path(__file__).resolve().parent
WORK = 'out-drafts'
DEFAULT_LIMIT = 10
MAX_LIMIT = 20                      # the app's limit for one claim
MAX_MESSAGES = 100                  # the app keeps at most this many messages per draft
MAX_DETAIL = 1000
MAX_RULE = 100
HEADER = ['Week / day', 'Brand', 'Campaign', 'Platform', 'Also post to', 'Format', 'Asset ID', 'Pillar', 'Title', 'Content',
          'Check before posting', 'Link', 'Scheduled for', 'Music', 'Music slot', 'Kind', 'Trend sound', 'Trend use by']
FORMATS = {'text': 'Text post', 'carousel': 'Graphic / carousel', 'video': 'Text-on-screen video'}
CLAIMS_RE = re.compile(r'^ROW \d+ .*?: (ERROR|WARNING) ([\w.-]+): (.*)$')
VISUAL_RE = re.compile(r'^(FAIL|WARN) (?:- |\S+ )([\w.-]+): (.*)$')
WARNING_LINE = re.compile(r'^(note: |warning: |video warning: |[A-Za-z]+: (?:warning, |skipped, ))')


# ---------------------------------------------------------------- the app's draft API
class DraftClient(pp.Client):
    """publisher_push's client (same safety: https only, no redirects, retries, 401 and 429 handling) plus the draft calls."""
    def list_queued(self):
        return self._call('GET', '/drafts?state=queued')

    def claim(self, limit, builder, keys=None, build_on='any'):
        """build_on 'any' takes only drafts any computer can build (pull.py); 'local' only drafts that need the owner's PC
        (game footage, trend_build.py). The app's default is 'any', but it is always sent, so it is plain which is asked for."""
        body = {'limit': limit, 'builder': builder, 'buildOn': build_on}
        if keys:
            body['keys'] = keys
        return self._call('POST', '/drafts/claim', json.dumps(body).encode('utf-8'), 'application/json')

    def extend(self, key, token):
        return self._call('POST', f'/drafts/{urllib.parse.quote(key, safe="")}/extend',
                          json.dumps({'claimToken': token}).encode('utf-8'), 'application/json')

    def result(self, key, body):
        return self._call('POST', f'/drafts/{urllib.parse.quote(key, safe="")}/result',
                          json.dumps(body, ensure_ascii=False).encode('utf-8'), 'application/json')


class Stale(Exception):
    """The app no longer holds this claim: the draft was edited, or the lease ran out."""


class Stop(Exception):
    """The run cannot go on (bad key, rate limit, app unreachable or failing). What was done is kept; the rest is left for next time."""


# ---------------------------------------------------------------- a draft as a row of the sheet
def name_of(value):
    """The app may give a brand or campaign as a plain name or as an object with a name."""
    if isinstance(value, dict):
        value = value.get('name')
    return str(value).strip() if value else ''


def canonical_platform(value):
    value = str(value or '').strip()
    return next((p for p in PLATFORMS if p.lower() == value.lower()), value)


def format_word(draft):
    """The sheet's Format for the draft's format. A card is a stat card or a quote card when its content says so, else a text card."""
    kind = str(draft.get('format') or '').strip().lower()
    if kind == 'card':
        content = draft.get('content') or ''
        script = content.replace('\r\n', '\n').split('\nCaption:')[0]
        if re.search(r'(?m)^\s*Quote\s*:', script):
            return 'Quote card'
        if re.search(r'(?m)^\s*Stat\s*:', script):
            return 'Stat card'
        return 'Text card'
    return FORMATS.get(kind, str(draft.get('format') or ''))


def slot_cells(draft):
    """-> (Week / day, Scheduled for). The same day names the sheet uses ('Week 3 · Tue')."""
    week, day = draft.get('plannedWeek'), draft.get('plannedWeekday')
    if isinstance(week, int) and isinstance(day, int) and 1 <= day <= 7:
        return f'Week {week} · {gallery.DAYS[day - 1]}', ''
    return '', str(draft.get('plannedDate') or '')


def check_cell(draft):
    """checkNotes, then a "Sources:" list. Its text also counts as the evidence claims_check looks for."""
    text = str(draft.get('checkNotes') or '').strip()
    lines = []
    for s in draft.get('sources') or []:
        if isinstance(s, dict) and (s.get('claim') or s.get('source')):
            lines.append(f'- {str(s.get("claim") or "").strip()} -> {str(s.get("source") or "").strip()}')
    if lines:
        text += ('\n\n' if text else '') + 'Sources:\n' + '\n'.join(lines)
    return text


def is_trend(draft):
    """True for a trend draft: its post goes to the app's Trends page and gets the platform's trending sound there."""
    return str(draft.get('kind') or '').strip().lower() == 'trend'


SILENT = 'off'                      # the Music cell that keeps a video silent (one of music.OFF)


def music_for(draft, key, folder=None):
    """-> (Music cell, Music slot cell, note or None). See the module notes: the same key always gives the same track.

    A trend draft is silent unless its music names one of the brand's tracks: the trending sound is added in the app."""
    wanted = str(draft.get('music') or '').strip()
    if wanted.lower() in music.OFF and wanted:
        return wanted, '', None
    brand = name_of(draft.get('brand'))
    trend = is_trend(draft)
    note = None
    pool = brand
    # Another folder of tracks can be named, alone ("Muck In") or with a track ("Muck In/autumn-valley"). The Music cell then
    # carries that folder's name, which music.choose reads.
    head, _, rest = wanted.partition('/')
    if rest and head.strip().lower() == brand.lower():
        wanted = rest.strip()
    elif wanted and head.strip().lower() != brand.lower() and music.tracks_for(head.strip(), folder):
        pool, wanted = head.strip(), rest.strip()
    cell = pool if pool != brand else ''
    if wanted:
        tracks = music.tracks_for(pool, folder)
        for i, t in enumerate(tracks):
            base = t.split('/')[-1].lower()
            if wanted.lower() in (base, os.path.splitext(base)[0]):
                return cell or wanted, str(i), None
        if trend:
            return SILENT, '', (f'music {wanted!r} is not one of the tracks for {pool}, so the trend video is silent '
                                '(its sound is added in the app)')
        note = f'music {wanted!r} is not one of the tracks for {pool}, so the usual choice for this draft was used'
    if trend:
        return SILENT, '', None
    slot = int(hashlib.sha256(key.lower().encode('utf-8')).hexdigest()[:8], 16)
    return cell, str(slot), note


def draft_row(draft, folder=None):
    """-> (the row as a dict with the sheet's column names, [notes])."""
    key = str(draft.get('key') or '').strip()
    week_day, scheduled = slot_cells(draft)
    cell, slot, note = music_for(draft, key, folder)
    also = draft.get('alsoPostTo') or []
    also = [also] if isinstance(also, str) else also
    row = {'Week / day': week_day, 'Brand': name_of(draft.get('brand')), 'Campaign': name_of(draft.get('campaign')),
           'Platform': canonical_platform(draft.get('platform')),
           'Also post to': ', '.join(canonical_platform(p) for p in also if p),
           'Format': format_word(draft), 'Asset ID': key, 'Pillar': str(draft.get('pillar') or '').strip(),
           'Title': str(draft.get('title') or '').strip(), 'Content': str(draft.get('content') or ''),
           'Check before posting': check_cell(draft), 'Link': str(draft.get('link') or '').strip(),
           'Scheduled for': scheduled, 'Music': cell, 'Music slot': slot, 'Kind': '', 'Trend sound': '', 'Trend use by': ''}
    if is_trend(draft):
        row.update({'Kind': 'trend', 'Trend sound': str(draft.get('trendSound') or '').strip(),
                    'Trend use by': str(draft.get('trendUseBy') or '').strip()})
    return row, [note] if note else []


def write_sheet(path, row):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, HEADER, lineterminator='\n')
        w.writeheader()
        w.writerow(row)


# ---------------------------------------------------------------- what the checks said
def message(level, rule, detail):
    return {'level': level, 'rule': str(rule)[:MAX_RULE], 'detail': str(detail).strip()[:MAX_DETAIL]}


def tail(text, lines=6):
    """The last few lines of a step's output, for a step that failed without saying why in the usual format."""
    kept = [ln.strip() for ln in (text or '').splitlines() if ln.strip()]
    return ' | '.join(kept[-lines:]) or 'no output'


def parse_claims(text):
    out = []
    for line in (text or '').splitlines():
        m = CLAIMS_RE.match(line.strip())
        if m:
            out.append(message('error' if m.group(1) == 'ERROR' else 'warning', m.group(2), m.group(3)))
    return out


def parse_visual(text):
    out = []
    for line in (text or '').splitlines():
        m = VISUAL_RE.match(line.strip())
        if m:
            out.append(message('error' if m.group(1) == 'FAIL' else 'warning', m.group(2), m.group(3)))
    return out


def warnings_from(lines, rule):
    """Lines under a post that are notes or warnings (not the outcome or its link) -> warning messages."""
    return [message('warning', rule, re.sub(r'^(?:video )?(?:note|warning): ', '', ln.strip())) for ln in lines if WARNING_LINE.match(ln.strip())]


def finish(messages, secret=''):
    """At most MAX_MESSAGES, errors first, with the key scrubbed from the text."""
    if secret:
        messages = [dict(m, detail=m['detail'].replace(secret, '[key]')) for m in messages]
    ordered = sorted(messages, key=lambda m: m['level'] != 'error')
    return ordered[:MAX_MESSAGES]


# ---------------------------------------------------------------- running the existing steps
def run_script(script, args, env=None):
    """Run one of this repository's scripts. -> (exit code, its output). The import key is not passed on."""
    env = {k: v for k, v in (os.environ if env is None else env).items() if k != 'PUBLISHER_IMPORT_KEY'}
    p = subprocess.run([sys.executable, str(HERE / script), *map(str, args)], cwd=str(HERE), env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    return p.returncode, p.stdout


class Build:
    """Everything one run needs. Tests replace `runner` (the steps) and `transport` (the network)."""
    def __init__(self, client, url, key, work, runner=run_script, transport=pp.urllib_transport, sleep=time.sleep, say=None,
                 clean=False):
        self.client, self.url, self.key, self.work = client, url, key, Path(work)
        self.runner, self.transport, self.sleep = runner, transport, sleep
        self.say = say or pp.Say(key)
        self.clean = clean


# ---------------------------------------------------------------- --clean
PRUNE_AGE = 24 * 60 * 60            # seconds: --clean deletes draft folders untouched for this long


def remove_work_folder(work, folder):
    """Delete one draft folder. -> True if deleted. Refuses (False) anything that is not a real folder directly inside the
    work folder, after resolving both paths: a symlink, the work folder itself, or a path that leads outside it."""
    work, folder = Path(work), Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        return False
    try:
        root, target = work.resolve(strict=True), folder.resolve(strict=True)
    except OSError:
        return False
    if target == root or target.parent != root:
        return False
    shutil.rmtree(target)
    return True


def newest_change(folder):
    """The latest modification time of the folder or anything in it (links are not followed)."""
    newest = folder.lstat().st_mtime
    for dirpath, dirnames, filenames in os.walk(folder):
        for name in dirnames + filenames:
            try:
                newest = max(newest, os.lstat(os.path.join(dirpath, name)).st_mtime)
            except OSError:
                pass
    return newest


def prune_old(work, now=None, age=PRUNE_AGE):
    """Delete the draft folders in the work folder that have not changed for `age` seconds. -> [names deleted]."""
    work = Path(work)
    if not work.is_dir():
        return []
    now = time.time() if now is None else now
    gone = []
    for entry in sorted(work.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        if now - newest_change(entry) >= age and remove_work_folder(work, entry):
            gone.append(entry.name)
    return gone


def extend_lease(b, key, token):
    """Ask for 30 more minutes. A 409 means the draft is no longer ours: stop work on it. Anything else is not worth stopping for."""
    try:
        b.client.extend(key, token)
    except pp.Unauthorized:
        raise Stop('The import key was refused (401): it is wrong or revoked. Stopped.')
    except pp.RateLimited as e:
        raise Stop(f'Stopped: {e}. Run again later.')
    except pp.Unreachable as e:
        raise Stop(f'Stopped: lost contact with {b.url} ({e}). Run again later.')
    except pp.ApiError as e:
        if e.status == 409:
            raise Stale()
        if e.status == 403:
            raise Stop(f'Stopped: the app says this key may not do that ({e.message}). It needs a key with the "build" scope.')
        b.say(f'    note: could not extend the lease ({e.message}); carrying on')


def build_draft(b, draft):
    """Run the steps for one claimed draft. -> (built?, [messages]). Raises Stale or Stop."""
    key, token = draft['key'], draft['claimToken']
    if not (SAFE_ID.match(key) and len(key) <= 40):
        return False, [message('error', 'draft-key', f'the key {key!r} is not usable (letters, numbers, - and _ only, up to 40)')]
    folder = b.work / key
    if folder.exists():
        shutil.rmtree(folder)                 # always built whole, so nothing from an earlier attempt can leak in
    folder.mkdir(parents=True)
    sheet = folder / 'posts.csv'
    row, notes = draft_row(draft)
    write_sheet(sheet, row)
    messages = [message('warning', 'music', n) for n in notes]
    is_text = row['Format'] == 'Text post'

    def step(script, *args):
        return b.runner(script, args)

    code, text = step('checks/claims_check.py', sheet)
    found = parse_claims(text)
    messages += found
    if code:
        if not any(m['level'] == 'error' for m in found):
            messages.append(message('error', 'claims_check', tail(text)))
        return False, messages

    extend_lease(b, key, token)               # rendering, above all video, can take a while
    code, text = step('render.py', sheet, '--out', folder, '--only', key)
    if code:
        return False, messages + [message('error', 'render', tail(text))]
    messages += [message('warning', 'render', ln.strip()[len('warning: '):]) for ln in text.splitlines()
                 if ln.strip().startswith('warning: ')]                 # e.g. a stock picture that could not be found
    manifest_path = folder / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.is_file() else []
    if not is_text and not any(m.get('asset') == key for m in manifest):
        skipped = [ln for ln in text.splitlines() if ln.startswith('skipping ')]
        return False, messages + [message('error', 'render', skipped[0] if skipped else 'nothing was rendered: ' + tail(text))]
    if not manifest_path.is_file():
        manifest_path.write_text('[]', encoding='utf-8')       # a text post renders nothing; the image check still wants the file

    code, text = step('checks/visual_check.py', folder)
    found = parse_visual(text)
    messages += found
    if code:
        if not any(m['level'] == 'error' for m in found):
            messages.append(message('error', 'visual_check', tail(text)))
        return False, messages

    for rule, script, args in (('postprocess', 'postprocess.py', ('all', folder, '--only', key)),
                               ('package', 'package.py', (folder, '--csv', sheet, '--only', key))):
        code, text = step(script, *args)
        if code:
            return False, messages + [message('error', rule, tail(text))]
        if rule == 'package':
            messages += [message('warning', 'package', ln[len('warning: '):]) for ln in text.splitlines() if ln.startswith('warning: ')]

    extend_lease(b, key, token)               # also proves the draft was not edited while it was building
    return send_post(b, key, sheet, folder, messages)


def send_post(b, key, sheet, folder, messages):
    """Send the packaged post in `folder` with publisher_push's own code. -> (built?, messages). Raises Stop.
    trend_build.py sends its game trend videos with this too."""
    outs = []

    def indented(text=''):
        for ln in str(text).splitlines() or ['']:
            b.say(f'    {ln}')

    pp.run(sheet, folder, b.url, b.key, {key}, True, b.transport, b.sleep, indented, outs)
    mine = [o for o in outs if o[0].lower() == key.lower()]
    if not mine or mine[0][1] in ('not sent', 'errored'):
        why = ' '.join(mine[0][2]) if mine else 'the app could not be asked who this key is'
        raise Stop(f'Stopped: {key} could not be sent to the app ({why}). The draft is left for the next run.')
    _, word, lines = mine[0]
    if word in pp.OUTCOMES:
        return True, messages + warnings_from(lines, 'publish')
    reason = [ln for ln in lines if not WARNING_LINE.match(ln)] or [f'the post was {word}']
    return False, messages + [message('error', 'publish', '; '.join(reason))]


def report(b, draft, built, messages):
    """Tell the app how it went. -> 'built', 'failed' or 'stale'. Raises Stop."""
    key = draft['key']
    body = {'claimToken': draft['claimToken'], 'revision': draft['revision'], 'outcome': 'built' if built else 'failed',
            'messages': finish(messages, b.key)}
    try:
        b.client.result(key, body)
    except pp.ApiError as e:
        if isinstance(e, pp.Unauthorized):
            raise Stop('The import key was refused (401): it is wrong or revoked. Stopped.')
        if e.status == 409:
            return 'stale'
        b.say(f'{key}  the app would not take the result: {e.message} (HTTP {e.status})')
        return 'problem'
    except pp.RateLimited as e:
        raise Stop(f'Stopped: {e}. Run again later.')
    except pp.Unreachable as e:
        raise Stop(f'Stopped: lost contact with {b.url} ({e}). Run again later; the draft will be claimed again.')
    return 'built' if built else 'failed'


STALE_TEXT = ('{key}  changed in the app while it was being built (stale claim), so nothing was recorded for it. '
              'It will be claimed again on the next run.')


def handle(b, draft):
    """Build one draft and report it. -> 'built', 'failed', 'stale' or 'problem'. Raises Stop."""
    key = draft['key']
    b.say(f'{key}  building ({draft.get("format")}, {name_of(draft.get("brand"))})')
    try:
        built, messages = build_draft(b, draft)
    except Stale:
        b.say(STALE_TEXT.format(key=key))
        return 'stale'
    except OSError as e:
        built, messages = False, [message('error', 'files', f'{type(e).__name__} while building: {e.filename or ""}')]
    outcome = report(b, draft, built, messages)
    # The app has the post (a stale answer after a built report means the post was sent all the same): nothing here is needed.
    if b.clean and built and outcome in ('built', 'stale') and SAFE_ID.match(key):
        remove_work_folder(b.work, b.work / key)
    errors = [m for m in messages if m['level'] == 'error']
    warns = [m for m in messages if m['level'] == 'warning']
    if outcome == 'stale':
        b.say(STALE_TEXT.format(key=key) + (' (The post was already sent; the next build will replace it.)' if built else ''))
    elif outcome == 'built':
        where = 'sent to Trends, to post by hand with its sound' if is_trend(draft) else 'sent for approval'
        b.say(f'{key}  built, {where}' + (f' ({len(warns)} warning(s))' if warns else ''))
    elif outcome == 'failed':
        b.say(f'{key}  failed, not sent ({len(errors)} problem(s)); the app has the reasons')
    for m in errors + warns:
        b.say(f'    {m["level"]} {m["rule"]}: {m["detail"]}')
    return outcome


# ---------------------------------------------------------------- the run
def slot_text(d):
    if d.get('plannedWeek') and d.get('plannedWeekday'):
        return f'week {d["plannedWeek"]}, {gallery.DAYS[(d["plannedWeekday"] - 1) % 7]}'
    return str(d.get('plannedDate') or 'none')


def needs_local(draft):
    """True for a draft that only the owner's PC can build (its buildOn is 'local': it needs game footage)."""
    return str(draft.get('buildOn') or 'any').strip().lower() == 'local'


def wanted_key(only, key):
    return not only or str(key).lower() in only


def run(url, key, work=WORK, limit=DEFAULT_LIMIT, only=None, dry_run=False, transport=pp.urllib_transport, sleep=time.sleep,
        say=None, runner=run_script, builder=None, clean=False):
    """Returns the exit code: 0 all good or nothing to build, 1 a draft failed or the app refused something."""
    say = say or pp.Say(key)
    only = {k.lower() for k in only} if only else None
    client = DraftClient(url, key, transport, sleep)
    b = Build(client, url, key, work, runner, transport, sleep, say, clean)
    if clean and not dry_run:
        pruned = prune_old(work)
        if pruned:
            say(f'--clean: deleted {len(pruned)} draft folder(s) older than 24 hours: {", ".join(pruned)}')
    try:
        if dry_run:
            waiting = client.list_queued().get('drafts')
            if not isinstance(waiting, list):
                say('The app did not answer with a list of drafts. Is it the right version of the app?')
                return 1
            waiting = [d for d in waiting if isinstance(d, dict) and wanted_key(only, d.get('key'))]
            local = [d for d in waiting if needs_local(d)]
            waiting = [d for d in waiting if not needs_local(d)]
            if local:
                say(f'{len(local)} draft(s) need game footage from the owner\'s PC, so they are built by trend_build.py, '
                    f'not here: {", ".join(str(d.get("key")) for d in local)}')
            if not waiting:
                say('Dry run: no drafts are waiting to be built. Nothing was claimed.')
                return 0
            say(f'Dry run: {len(waiting)} draft(s) are waiting to be built at {url}. Nothing was claimed.')
            for d in waiting:
                say(f'{d.get("key")}  brand={name_of(d.get("brand")) or "-"}  format={d.get("format") or "-"}  '
                    f'slot={slot_text(d)}  {str(d.get("title") or "")[:60]}')
            say(f'A real run builds up to {limit} of these, oldest first. A draft whose 30 minute claim ran out is not listed here.')
            return 0
        if only:
            limit = min(limit, len(only))
        try:
            claimed = client.claim(limit, builder or socket.gethostname()[:100], sorted(only) if only else None, 'any').get('drafts')
        except pp.ApiError as e:
            if only and e.status in (400, 422) and not isinstance(e, pp.Unauthorized):
                say(f'The app would not take --only ({e.message}). Run without it, or update the app. Nothing was claimed.')
                return 1
            raise
        if not isinstance(claimed, list):
            say('The app did not answer with a list of drafts. Is it the right version of the app?')
            return 1
    except pp.Unauthorized:
        say('The import key was refused (401): it is wrong or revoked. Make a new one in the app under System > Import keys.')
        return 1
    except pp.Unreachable as e:
        say(f'Could not reach {url} ({e}). Nothing was claimed.')
        return 1
    except pp.RateLimited as e:
        say(f'Stopped: {e}. Try again later.')
        return 1
    except pp.ApiError as e:
        say(('The app would not allow this: ' if e.status == 403 else 'The app said no: ') + '; '.join(pp.describe_error(e)))
        if e.status == 403:
            say('The import key needs the "build" scope (or "full"). Make one in the app under System > Import keys.')
        return 1

    if not claimed:
        say('Nothing to build.')
        return 0
    counts = {'built': 0, 'failed': 0, 'stale': 0, 'problem': 0}
    unbuilt = []
    stopped = None
    work_dir = Path(work)
    work_dir.mkdir(parents=True, exist_ok=True)
    say(f'Claimed {len(claimed)} draft(s) to build.')
    for i, draft in enumerate(claimed):
        if not (isinstance(draft, dict) and draft.get('key') and draft.get('claimToken') and isinstance(draft.get('revision'), int)):
            say('A claimed draft came without a key, claim token or revision, so it was left alone.')
            counts['problem'] += 1
            continue
        if not wanted_key(only, draft['key']):
            unbuilt.append(draft['key'])
            continue
        try:
            counts[handle(b, draft)] += 1
        except Stop as e:
            stopped = str(e)
            unbuilt += [d.get('key') for d in claimed[i:] if isinstance(d, dict) and d.get('key')]
            break
    if stopped:
        say(stopped)
    if unbuilt:
        say(f'Not built: {", ".join(map(str, unbuilt))}. They stay claimed by this run until the 30 minute lease ends, then are offered again.')
    shown = [f'{counts[w]} {w}' for w in ('built', 'failed', 'stale', 'problem') if counts[w]]
    say('\nDrafts: ' + (', '.join(shown) if shown else 'none built') + '.')
    if counts['built']:
        say(f'The posts are waiting for approval in the app: {url}')
    return 1 if counts['failed'] or counts['problem'] or stopped else 0


def main(argv=None, env=None, transport=pp.urllib_transport, sleep=time.sleep, runner=run_script):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--limit', type=int, default=DEFAULT_LIMIT, help=f'claim at most this many drafts, 1 to {MAX_LIMIT} (default {DEFAULT_LIMIT})')
    ap.add_argument('--only', default='', help='comma-separated draft keys: build just these')
    ap.add_argument('--dry-run', action='store_true', help='list the drafts that are waiting; claim and build nothing')
    ap.add_argument('--clean', action='store_true',
                    help='delete a built draft\'s folder once the app has it, and draft folders older than 24 hours; failed ones are kept')
    ap.add_argument('--out', default=WORK, help=f'work folder, one subfolder per draft (default: {WORK})')
    a = ap.parse_args(argv)
    if not 1 <= a.limit <= MAX_LIMIT:
        print(f'error: --limit must be from 1 to {MAX_LIMIT}', file=sys.stderr); return 2
    only = [s.strip() for s in a.only.split(',') if s.strip()] or None
    url, key = (env.get('PUBLISHER_URL') or '').strip(), (env.get('PUBLISHER_IMPORT_KEY') or '').strip()
    problem = pp.settings_problem(url, key)
    if problem:
        print(f'error: {problem}', file=sys.stderr); return 2
    try:
        return run(url.rstrip('/'), key, a.out, a.limit, only, a.dry_run, transport, sleep, pp.Say(key), runner, clean=a.clean)
    except OSError as e:
        print(f'error: {type(e).__name__} while reading or writing files: {e.filename or ""}', file=sys.stderr); return 1


if __name__ == '__main__':
    sys.exit(main())
