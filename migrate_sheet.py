#!/usr/bin/env python3
"""Move the retired Google Sheet into social-publisher, once.

    python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv              # dry run: only reads from the app
    python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv --apply      # writes
    python migrate_sheet.py --posts posts.csv --campaigns campaigns.csv --final-check  # read-only, every Draft row must be in the app

What it does:
  1. Each row of the Campaigns tab becomes a campaign in the app (PUT /import/campaigns).
  2. Each row of the Social posts tab whose Status is NOT Draft (normally Scheduled: it was scheduled by hand on the platform)
     is recorded as an external post (PUT /import/external-posts/<Asset ID>). The app never publishes these, so nothing is
     posted twice. They are never sent to /import/posts.
  3. Rows whose Status is Draft are NOT sent here. They need their rendered files, so the script prints the exact
     publisher_push.py command that sends only them.
  4. A count check compares the sheet with the app and lists every difference.

Settings come from the environment, as for publisher_push.py: PUBLISHER_URL and PUBLISHER_IMPORT_KEY (a Full key). The key is never
printed. The default is a dry run: it makes GET requests only. Running with --apply twice changes nothing the second time.
Exit code: 0 if nothing was refused, nothing could not be mapped and the counts match; 1 otherwise; 2 for missing settings or files.
"""
import argparse, csv, datetime, json, os, sys, time, urllib.parse
from pathlib import Path

import gallery
import publisher_push as pp
from package import SAFE_ID, kind_of, platforms_for

# ---------------------------------------------------------------- the word mapping (the ONE place to change it)
# The sheet's words (lower case, left) -> the app's values (right). A sheet word that is not listed here is reported as a
# problem and its campaign is not sent, so nothing is guessed. An empty cell is fine: the field is left out.
STAGE_WORDS = {            # the app's stages are awareness, consideration, conversion (or none)
    'awareness': 'awareness', 'consideration': 'consideration', 'conversion': 'conversion',
}
STAGES_NOT_IN_APP = ('advocacy', 'retention')   # no stage is sent for these; the campaign is listed in the plan, it is not an error
TYPE_MAX = 60              # the sheet's Type word is sent unchanged (trimmed): the app takes any text up to this long
# Status: the sheet's Status cell is free text. "In the plan" (any case, optional full stop) and an empty cell both mean planned.
# Any other text also means planned, and the sentence is kept by adding a line "Sheet status: <text>" to What to watch.
STATUS_PLAIN = ('in the plan',)
STATUS_SENT = 'planned'    # the only status ever sent: the migration sends no dates
TITLE_MAX = 120            # the app's longest external post title; a longer title is cut with an ellipsis and listed
# sheet column -> (campaign field, longest the app accepts)
TEXT_FIELDS = {'Goal': ('goal', 1000), "Who it's for": ('audience', 1000), 'Main call to action': ('callToAction', 500),
               'What to watch': ('watchFor', 1000)}
CAMPAIGN_NAME_MAX = 100
NOTE = 'Scheduled by hand before the move to the app. The app does not publish it.'
CAMPAIGN_COMPARE = ('stage', 'type', 'status', 'goal', 'audience', 'callToAction', 'watchFor')
EXTERNAL_COMPARE = ('title', 'format', 'campaign', 'pillar', 'plannedDate')


# ---------------------------------------------------------------- the app
class MigrationClient(pp.Client):
    """publisher_push's client (same key handling, retries, 429 and redirect rules) plus the three calls this script needs."""
    def context(self):
        return self._call('GET', '/context')

    def put_campaign(self, body):
        return self._call('PUT', '/campaigns', json.dumps(body, ensure_ascii=False).encode('utf-8'), 'application/json')

    def put_external(self, key, body):
        return self._call('PUT', '/external-posts/' + urllib.parse.quote(key, safe=''),
                          json.dumps(body, ensure_ascii=False).encode('utf-8'), 'application/json')

    def external_posts(self, brand):
        data = self._call('GET', '/external-posts?brand=' + urllib.parse.quote(brand, safe=''))
        for name in ('externalPosts', 'items', 'posts', 'data'):
            if isinstance(data.get(name), list):
                return [x for x in data[name] if isinstance(x, dict)]
        raise pp.ApiError(200, 'bad_response', 'the app listed its external posts in a form this script does not know')


class Stop(Exception):
    """The run cannot go on (key refused, wrong scope, app unreachable, rate limit)."""


def guard(call, *args):
    """Run an app call; anything that means 'stop everything' becomes Stop. ApiError for one item passes through."""
    try:
        return call(*args)
    except pp.Unauthorized:
        raise Stop('The import key was refused (401): it is wrong or revoked. Make a new one in the app under System > Import keys.')
    except pp.RateLimited as e:
        raise Stop(f'Stopped: {e}. Run it again later; it is safe to repeat.')
    except pp.Unreachable as e:
        raise Stop(f'Could not reach the app ({e}). Run it again later; it is safe to repeat.')
    except pp.ApiError as e:
        if e.status == 403:
            raise Stop(f'The app refused this key (403: {e.message}). This script needs a key with the Full scope.')
        raise


# ---------------------------------------------------------------- reading the sheet
def read_csv(path):
    with open(path, newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def cell(row, name):
    return (row.get(name) or '').strip()


def app_brands(who):
    return [b for w in who.get('workspaces', []) for b in w.get('brands', [])]


def brand_in_app(name, who):
    """-> (app brand name or None, reason or None)."""
    hits = pp.match_brand(name, who)
    if len(hits) == 1:
        return hits[0][1]['name'], None
    if not hits:
        return None, f'the brand {name!r} is not in the app'
    return None, f'the brand {name!r} matches {len(hits)} brands in the app'


def plan_campaigns(rows, who, context):
    """-> list of dicts: brand, name, body, action (create|update|unchanged|skip), reason, problem (bool)."""
    existing = {}
    for b in context.get('brands', []):
        existing[pp.norm(b.get('name'))] = {(c.get('name') or '').strip().lower(): c for c in b.get('campaigns', [])}
    plan, seen = [], set()
    for row in rows:
        name, brand_cell = cell(row, 'Campaign'), cell(row, 'Brand')
        if not name and not brand_cell:
            continue
        item = {'brand': brand_cell, 'name': name or '(no name)', 'no_stage': None, 'body': None, 'action': 'skip', 'reason': '', 'problem': False}
        plan.append(item)
        if not name:
            item['reason'] = 'no campaign name'; continue
        if len(name) > CAMPAIGN_NAME_MAX:
            item['reason'] = f'name is longer than {CAMPAIGN_NAME_MAX} characters'; item['problem'] = True; continue
        app_name, why = brand_in_app(brand_cell, who) if brand_cell else (None, 'no Brand')
        if not app_name:
            item['reason'] = why; item['problem'] = bool(brand_cell) and 'matches' in why; continue
        key = (pp.norm(app_name), name.lower())
        if key in seen:
            item['reason'] = 'the same campaign name appears twice for this brand; the first is used'; continue
        seen.add(key)
        body, problems = {'brand': app_name, 'name': name, 'status': STATUS_SENT}, []
        stage, kind = cell(row, 'Stage'), cell(row, 'Type')
        if stage.lower() in STAGE_WORDS:
            body['stage'] = STAGE_WORDS[stage.lower()]
        elif stage.lower() in STAGES_NOT_IN_APP:
            item['no_stage'] = stage
        elif stage:
            problems.append(f'Stage {stage!r} is not in the mapping table at the top of migrate_sheet.py')
        if len(kind) > TYPE_MAX:
            problems.append(f'Type is {len(kind)} characters; the app takes at most {TYPE_MAX}')
        elif kind:
            body['type'] = kind
        for column, (field, longest) in TEXT_FIELDS.items():
            text = cell(row, column)
            if len(text) > longest:
                problems.append(f'{column} is {len(text)} characters; the app takes at most {longest}')
            elif text:
                body[field] = text
        status = cell(row, 'Status')
        if status and status.rstrip('.').strip().lower() not in STATUS_PLAIN:
            line = f'Sheet status: {status}'
            watch = body.get('watchFor', '')
            if line not in watch:
                body['watchFor'] = (watch + '\n' + line if watch else line)[:TEXT_FIELDS['What to watch'][1]]
        if problems:
            item['reason'] = '; '.join(problems); item['problem'] = True; continue
        item['brand'], item['body'] = app_name, body
        old = existing.get(pp.norm(app_name), {}).get(name.lower())
        if old is None:
            item['action'] = 'create'
        elif all(old.get(f) == body[f] for f in CAMPAIGN_COMPARE if f in body):
            item['action'] = 'unchanged'
        else:
            item['action'] = 'update'
    return plan


def planned_date(row, week1):
    """'Scheduled for' if it can be read, else the date of Week / day when the app knows week 1. -> 'YYYY-MM-DD' or None."""
    date = pp.parse_date(cell(row, 'Scheduled for'))
    if date:
        return date
    week, day = gallery.parse_week_day(cell(row, 'Week / day'))
    if week and day < 7 and week1:
        try:
            return (datetime.date.fromisoformat(week1[:10]) + datetime.timedelta(days=(week - 1) * 7 + day)).isoformat()
        except ValueError:
            return None
    return None


def plan_posts(rows, who, context, externals, campaigns=()):
    """-> (scheduled, drafts, skipped). scheduled: dicts with key, brand, body, action, reason. drafts: dicts with key, brand.
    skipped: (label, reason). externals: {app brand name: [external post dicts]}."""
    week1_of, brand_ctx, codes = {}, {}, {}
    ventures = {v.get('id'): v for v in context.get('ventures', [])}
    for b in context.get('brands', []):
        brand_ctx[pp.norm(b.get('name'))] = b
        week1_of[pp.norm(b.get('name'))] = (ventures.get(b.get('ventureId')) or {}).get('scheduleWeek1Start')
        codes[pp.norm(b.get('name'))] = {str(c).lower() for c in b.get('codes', [])}
    scheduled, drafts, skipped, seen = [], [], [], set()
    for row in rows:
        aid, fmt, title = cell(row, 'Asset ID'), cell(row, 'Format'), cell(row, 'Title')
        if not aid and not fmt and not title:
            continue
        label = aid or f'(row titled {title[:30]!r})'
        status = cell(row, 'Status')
        if not aid or aid.lower() == 'text only':
            skipped.append((label, 'no Asset ID (empty or "Text only")')); continue
        if not SAFE_ID.match(aid) or len(aid) > 40:
            skipped.append((aid, 'the Asset ID has characters other than letters, numbers, - and _, or is over 40 long')); continue
        if aid.lower() in seen:
            skipped.append((aid, 'the Asset ID is used by more than one row; the later row is skipped')); continue
        seen.add(aid.lower())
        app_name, why = brand_in_app(cell(row, 'Brand'), who) if cell(row, 'Brand') else (None, 'no Brand')
        if not app_name:
            skipped.append((aid, why)); continue
        if not status:
            skipped.append((aid, 'no Status, so it is not clear whether it is scheduled or a draft')); continue
        if status.lower() == 'draft':
            drafts.append({'key': aid, 'brand': app_name}); continue
        kind = kind_of(fmt)
        if not kind:
            skipped.append((aid, f'Format {fmt!r} is not one the generator makes')); continue
        platforms = platforms_for(row)
        if not platforms:
            skipped.append((aid, 'no platform (Platform and "Also post to" name none the generator knows)')); continue
        shown = title or aid
        cut = len(shown) > TITLE_MAX
        body = {'brand': app_name, 'title': shown[:TITLE_MAX - 1].rstrip() + '\u2026' if cut else shown, 'format': kind, 'platforms': platforms, 'note': NOTE}
        for field, column in (('campaign', 'Campaign'), ('pillar', 'Pillar')):
            if cell(row, column):
                body[field] = cell(row, column)
        date = planned_date(row, week1_of.get(pp.norm(app_name)))
        if date:
            body['plannedDate'] = date
        item = {'key': aid, 'brand': app_name, 'body': body, 'status': status, 'action': 'create', 'reason': '', 'cut': cut}
        have = {str(x.get('key', '')).lower(): x for x in externals.get(app_name, [])}.get(aid.lower())
        if have is not None:
            known = {(c.get('name') or '').strip().lower() for c in brand_ctx.get(pp.norm(app_name), {}).get('campaigns', [])}
            known |= {c['name'].lower() for c in campaigns if c['body'] and c['brand'] == app_name}
            want = dict(body, campaign=body['campaign'] if body.get('campaign', '').lower() in known else None)   # the app never creates a campaign
            same = all((have[f] or '') == (want.get(f) or '') for f in EXTERNAL_COMPARE if f in have) \
                and ('platforms' not in have or sorted(p.lower() for p in have['platforms']) == sorted(p.lower() for p in platforms))
            item['action'] = 'unchanged' if same else 'update'
        elif aid.lower() in codes.get(pp.norm(app_name), set()):
            item['action'] = 'skip'
            item['reason'] = 'the app already has a post or draft with this code, so it cannot also be an external post'
        scheduled.append(item)
    return scheduled, drafts, skipped


# ---------------------------------------------------------------- output
def table(say, headers, rows, indent='  '):
    rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(headers)]
    say(indent + '  '.join(h.ljust(w) for h, w in zip(headers, widths)).rstrip())
    for r in rows:
        say(indent + '  '.join(c.ljust(w) for c, w in zip(r, widths)).rstrip())


CAMPAIGN_WORDS = {'create': 'to create', 'update': 'to update', 'unchanged': 'unchanged', 'skip': 'skipped'}


def show_plan(say, campaigns, scheduled, drafts, skipped, apply):
    say('PLAN' + (' (these are written next)' if apply else ' (nothing has been written)'))
    say('')
    n = {w: sum(1 for c in campaigns if c['action'] == w) for w in CAMPAIGN_WORDS}
    say(f'1. Campaigns: {n["create"]} to create, {n["update"]} to update, {n["unchanged"]} unchanged, {n["skip"]} skipped')
    if campaigns:
        table(say, ['Brand', 'Campaign', 'What happens'], [
            (c['brand'] or '-', c['name'], CAMPAIGN_WORDS[c['action']] + (f': {c["reason"]}' if c['reason'] else '')) for c in campaigns])
    no_stage = [c for c in campaigns if c.get('no_stage') and c['body']]
    if no_stage:
        say(f'  Stage not supported by the app (left empty): {len(no_stage)}')
        for c in no_stage:
            say(f'    {c["brand"]} / {c["name"]}: the sheet says {c["no_stage"]!r}')
    say('')
    n = {w: sum(1 for s in scheduled if s['action'] == w) for w in ('create', 'update', 'unchanged', 'skip')}
    say(f'2. Rows already scheduled elsewhere, to record as external posts (the app never publishes these): '
        f'{n["create"]} to create, {n["update"]} to update, {n["unchanged"]} unchanged, {n["skip"]} not possible')
    for s in scheduled:
        if s['action'] == 'skip':
            say(f'  {s["key"]}: not possible, {s["reason"]}')
    for s in scheduled:
        if s['cut']:
            say(f'  {s["key"]}: the title is over {TITLE_MAX} characters and was cut short with an ellipsis')
    say('')
    say(f'3. Draft rows: {len(drafts)}. This script does not send them (they need their rendered files). '
        'Send them with the command printed at the end.')
    say('')
    say(f'4. Rows skipped: {len(skipped)}')
    for label, reason in skipped:
        say(f'  {label}: {reason}')


# ---------------------------------------------------------------- writing
def apply_plan(client, say, campaigns, scheduled):
    """Write what the plan says. -> (counts, refused, stopped message or None)."""
    counts, refused, stopped = {}, [], None

    def record(kind, word, label, lines=()):
        counts[(kind, word)] = counts.get((kind, word), 0) + 1
        say(f'  {label}  {word}')
        for line in lines:
            say(f'      {line}')
        if word in ('refused', 'errored'):
            refused.append(label)

    def send(kind, label, call, *args):
        try:
            result = guard(call, *args)
        except pp.ApiError as e:
            return record(kind, 'refused' if e.status < 500 else 'errored', label, pp.describe_error(e))
        word = result.get('outcome')
        if word not in ('created', 'updated', 'unchanged'):
            return record(kind, 'errored', label, [f'unexpected outcome {word!r}'])
        record(kind, word, label, [f'warning: {w}' for w in result.get('warnings') or []])

    try:
        say('Campaigns')
        for c in campaigns:
            if c['action'] != 'skip':
                send('campaign', f'{c["brand"]} / {c["name"]}', client.put_campaign, c['body'])
        say('External posts (these go to /import/external-posts only)')
        for s in scheduled:
            if s['action'] != 'skip':
                send('external', s['key'], client.put_external, s['key'], s['body'])
    except Stop as e:
        stopped = str(e)
    return counts, refused, stopped


# ---------------------------------------------------------------- the count check
def count_check(say, client, who, campaigns, scheduled, drafts, strict_drafts):
    """Sheet against app, per brand. -> list of difference sentences (empty when everything matches)."""
    diffs = []
    context = guard(client.context)
    ctx = {pp.norm(b.get('name')): b for b in context.get('brands', [])}
    brands = sorted({c['brand'] for c in campaigns if c['body']} | {s['brand'] for s in scheduled} | {d['brand'] for d in drafts})
    rows = []
    for brand in brands:
        b = ctx.get(pp.norm(brand), {})
        app_campaigns = {(c.get('name') or '').strip().lower() for c in b.get('campaigns', [])}
        sheet_campaigns = [c['name'] for c in campaigns if c['body'] and c['brand'] == brand]
        missing_c = [n for n in sheet_campaigns if n.lower() not in app_campaigns]
        in_app_c = len(sheet_campaigns) - len(missing_c)
        ext = {str(x.get('key', '')).lower() for x in guard(client.external_posts, brand)}
        sheet_s = [s['key'] for s in scheduled if s['brand'] == brand and s['action'] != 'skip']
        missing_s = [k for k in sheet_s if k.lower() not in ext]
        codes = {str(c).lower() for c in b.get('codes', [])}
        sheet_d = [d['key'] for d in drafts if d['brand'] == brand]
        missing_d = [k for k in sheet_d if k.lower() not in codes]
        rows.append((brand, f'{len(sheet_campaigns)} / {in_app_c}', f'{len(sheet_s)} / {len(sheet_s) - len(missing_s)}',
                     f'{len(sheet_d)} / {len(sheet_d) - len(missing_d)}'))
        if missing_c:
            diffs.append(f'{brand}: campaigns in the sheet but not in the app: {", ".join(missing_c)}'
                         + ' (a campaign that has finished is not listed by the app, so check these by hand)')
        if missing_s:
            diffs.append(f'{brand}: Scheduled rows not recorded in the app: {", ".join(missing_s)}')
        if missing_d and strict_drafts:
            diffs.append(f'{brand}: Draft rows not in the app yet: {", ".join(missing_d)}')
    say('COUNT CHECK (sheet / app)')
    table(say, ['Brand', 'Campaigns', 'Scheduled rows', 'Draft rows'], rows)
    if not strict_drafts:
        say('  Draft rows are not sent by this script; they are checked after publisher_push (run again with --final-check).')
    return diffs


# ---------------------------------------------------------------- the run
def run(posts_csv, campaigns_csv, url, key, apply=False, final_check=False, transport=pp.urllib_transport, sleep=time.sleep,
        say=None, command_csv=None):
    say = say or pp.Say(key or '')
    post_rows, campaign_rows = read_csv(posts_csv), read_csv(campaigns_csv)
    client = MigrationClient(url, key, transport, sleep)
    mode = 'APPLY' if apply and not final_check else 'DRY RUN' if not final_check else 'COUNT CHECK ONLY'
    say(f'Move the sheet into the app: {mode}' + ('' if apply and not final_check else ' (nothing is written; add --apply to write)'))
    say(f'App: {url}')
    try:
        who = guard(client.whoami)
        context = guard(client.context)
        names = [b['name'] for b in app_brands(who)]
        say('Brands in the app: ' + (', '.join(names) or 'none'))
        say('')
        campaigns = plan_campaigns(campaign_rows, who, context)
        wanted = {s['brand'] for s in plan_posts(post_rows, who, context, {})[0]}
        externals = {b: guard(client.external_posts, b) for b in sorted(wanted)}
        scheduled, drafts, skipped = plan_posts(post_rows, who, context, externals, campaigns)
    except Stop as e:
        say(str(e)); return 1
    except pp.ApiError as e:
        say('The app could not answer: ' + '; '.join(pp.describe_error(e))); return 1

    show_plan(say, campaigns, scheduled, drafts, skipped, apply and not final_check)
    problems = [c for c in campaigns if c['problem']]
    if problems:
        say('')
        say(f'PROBLEMS: {len(problems)} campaign(s) are not sent because of the sheet\'s words or lengths. '
            'Fix the sheet, or the mapping table at the top of migrate_sheet.py, and run again:')
        for c in problems:
            say(f'  {c["name"]}: {c["reason"]}')
    refused, stopped, diffs = [], None, []
    if apply and not final_check:
        say('')
        say('RESULTS')
        counts, refused, stopped = apply_plan(client, say, campaigns, scheduled)
        for kind, title in (('campaign', 'Campaigns'), ('external', 'External posts')):
            parts = [f'{counts[(kind, w)]} {w}' for w in ('created', 'updated', 'unchanged', 'refused', 'errored') if counts.get((kind, w))]
            say(f'  {title}: ' + (', '.join(parts) or 'nothing sent'))
        if stopped:
            say(stopped)
    if (apply or final_check) and not stopped:
        say('')
        try:
            diffs = count_check(say, client, who, campaigns, scheduled, drafts, final_check)
        except Stop as e:
            say(str(e)); return 1
        except pp.ApiError as e:
            say('The app could not answer the count check: ' + '; '.join(pp.describe_error(e))); return 1
        say('The counts match.' if not diffs else f'{len(diffs)} difference(s):')
        for d in diffs:
            say(f'  - {d}')
    if not final_check:
        say('')
        say(f'DRAFT ROWS: {len(drafts)} row(s) have Status Draft. Send exactly those with (add --dry-run first to see them):')
        say(f'  python publisher_push.py {command_csv or posts_csv} --out out --only-status Draft')
        say('Then check them with: python migrate_sheet.py --posts <posts.csv> --campaigns <campaigns.csv> --final-check')
    if not apply and not final_check:
        say('')
        say('This was a dry run: nothing was written. Read the plan, then add --apply.')
    return 1 if problems or refused or stopped or diffs else 0


def main(argv=None, env=None, transport=pp.urllib_transport, sleep=time.sleep):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--posts', required=True, help='CSV export of the "Social posts" tab')
    ap.add_argument('--campaigns', required=True, help='CSV export of the "Campaigns" tab')
    ap.add_argument('--apply', action='store_true', help='write to the app (the default only reads and prints a plan)')
    ap.add_argument('--final-check', action='store_true', help='read only: run the count check and require every Draft row to be in the app')
    a = ap.parse_args(argv)
    for path in (a.posts, a.campaigns):
        if not Path(path).is_file():
            print(f'error: {path} not found', file=sys.stderr); return 2
    url, key = (env.get('PUBLISHER_URL') or '').strip(), (env.get('PUBLISHER_IMPORT_KEY') or '').strip()
    problem = pp.settings_problem(url, key)
    if problem:
        print(f'error: {problem}', file=sys.stderr); return 2
    try:
        return run(a.posts, a.campaigns, url.rstrip('/'), key, a.apply, a.final_check, transport, sleep, pp.Say(key))
    except OSError as e:
        print(f'error: {type(e).__name__} while reading files: {e.filename or ""}', file=sys.stderr); return 1


if __name__ == '__main__':
    sys.exit(main())
