#!/usr/bin/env python3
"""Sort every packaged video into "you upload this" and "already up", and make one page to work from.

    python uploads.py            (or double-click out/Refresh.cmd)

Reads the videos package.py made (out/archive/sent/<batch>/posts/, out-drafts/, out-trends/) and asks social-publisher what has
happened to each. Then, for each video on each platform:

    the app has posted it, or you dragged its folder into 3-uploaded    -> out/3-uploaded/<Platform>/<Brand>/
    the app will post it itself (a draft, waiting for approval, scheduled) -> nowhere: there is nothing to do by hand
    anything else                                                       -> out/2-manual/<Platform>/<Brand>/

and writes out/index.html. The app is only read. Videos are hard links, so they take no extra space. See docs/uploads.md.
"""
import datetime, html, json, os, re, shutil, sys, urllib.parse
from pathlib import Path

import publisher_push as pp
from captions import PLATFORMS

MANUAL, DONE, SENT, STATUS = '2-manual', '3-uploaded', 'archive/sent', 'app-status.json'
BY_HAND = ('TikTok', 'X', 'LinkedIn')     # no account of these is linked in the app, so it never posts them. Take one out once it is linked
FOLDER = re.compile(r'^(?P<id>.+)_(?P<platform>' + '|'.join(PLATFORMS) + ')$')
FIELDS = (('title', 'Title'), ('caption', 'Caption'), ('tags', 'Tags'), ('category', 'Category'))      # the words shown on the page, in order
SECTIONS = {'note': 'CHECK FIRST', 'title': 'TITLE', 'caption': 'CAPTION', 'tags': 'TAGS', 'category': 'CATEGORY', 'alt': 'ALT TEXT'}    # the text file's headings, in order
HEADING = re.compile(r'(?m)^=== (' + '|'.join([*SECTIONS.values(), 'DESCRIPTION']) + r') ===[ \t]*$')


def packaged(out):
    """{(asset id, platform): folder} for every packaged video. The newest wins if a video was packaged twice."""
    found = {}
    for root in (out / SENT, out.parent / 'out-drafts', out.parent / 'out-trends'):
        for folder in root.glob('*/posts/*/*/*'):
            video = folder / f'{folder.name}_{folder.parent.name}.mp4'
            key = folder.name, folder.parent.name
            if video.is_file() and (key not in found or video.stat().st_mtime > found[key][1]):
                found[key] = folder, video.stat().st_mtime
    return {k: folder for k, (folder, _) in found.items()}


def fetch(client):
    """Every post in the app, page by page."""
    posts, cursor = [], None
    while True:
        page = client._call('GET', '/posts?limit=500' + (f'&cursor={urllib.parse.quote(cursor)}' if cursor else ''))
        posts += page['posts']
        cursor = page.get('nextCursor')
        if not cursor:
            return posts


def statuses(posts, now):
    """{(asset id, platform): (state, 'YYYY-MM-DD' or '')} where state is posted, scheduled, waiting or by hand."""
    out = {}
    for post in posts:
        for v in post['variants']:
            platform = next((p for p in PLATFORMS if p.lower() == v['platform']), None)
            when = v.get('publishedAt') or v.get('scheduledAt') or v.get('plannedAt') or ''
            if v['status'] == 'published':                   # one recorded as scheduled on the platform itself has a time ahead
                state = 'posted' if when <= now else 'scheduled'
            elif platform in BY_HAND:
                state = 'by hand'
            else:
                state = {'scheduled': 'scheduled', 'publishing': 'scheduled', 'ready_to_post': 'by hand'}.get(v['status'], 'waiting')
            out[post['key'], platform] = state, when[:10]
    return out


def sections(folder):
    """{what: words} from the folder's one text file."""
    f = folder / f'{folder.name}.txt'
    parts = HEADING.split(f.read_text(encoding='utf-8-sig')) if f.is_file() else ['']
    what = {heading: key for key, heading in SECTIONS.items()} | {'DESCRIPTION': 'caption'}
    return {what[h]: words.strip() for h, words in zip(parts[1::2], parts[2::2])}


def write_words(folder, source=None):
    """Gather the folder's words into <ID>_<Platform>.txt, one heading for each box to fill in. Separate files left by an older
    version are moved into it, then anything still missing comes from source. What is already in the file is never changed."""
    one, have = folder / f'{folder.name}.txt', sections(folder)
    new = ''
    for what, heading in SECTIONS.items():
        loose = folder / f'{folder.name}_{what}.txt'
        origin = loose if loose.is_file() else source / loose.name if source else None
        words = origin.read_text(encoding='utf-8-sig').strip() if origin and origin.is_file() else ''
        if words and what not in have:
            new += f'=== {"DESCRIPTION" if what == "caption" and folder.name.endswith("_YouTube") else heading} ===\n{words}\n\n'
    if new:
        old = one.read_text(encoding='utf-8-sig').rstrip() + '\n\n' if one.is_file() else ''
        one.write_text(old + new.rstrip() + '\n', encoding='utf-8')
    have = sections(folder)
    for what in SECTIONS:
        loose = folder / f'{folder.name}_{what}.txt'
        if loose.is_file() and loose.read_text(encoding='utf-8-sig').strip() in ('', have.get(what)):     # only once its words are safely in the file
            loose.unlink()


def fill(source, dest):
    """Put a packaged video in dest: the pictures and videos are links, the words go in one text file you can edit (and are then kept)."""
    dest.mkdir(parents=True, exist_ok=True)
    write_words(dest, source)
    for f in source.iterdir():
        to = dest / f.name
        if f.suffix == '.txt':
            continue
        if not (to.exists() and to.samefile(f)):
            to.unlink(missing_ok=True)
            try:
                os.link(f, to)
            except OSError:                                  # another drive: copy instead
                shutil.copyfile(f, to)


def folders(root):
    """{(asset id, platform): folder} for the upload folders anywhere under root, however they were dragged there."""
    return {(m['id'], m['platform']): d for d in sorted(root.rglob('*')) if d.is_dir() and (m := FOLDER.match(d.name))}


def sort_out(out, state):
    """Move and fill the two folders. -> ([(id, platform, folder)] to upload, the same for uploaded)."""
    source, manual, done = packaged(out), folders(out / MANUAL), folders(out / DONE)
    for key in sorted(set(source) | set(manual) | set(done)):
        aid, platform = key
        brand = source[key].parent.parent.name if key in source else manual[key].parent.name if key in manual else None
        app = state.get(key, ('', ''))[0]
        name = f'{aid}_{platform}'
        if key in done or app == 'posted':
            home = out / DONE / platform / brand / name if brand else done[key]
            if key in done and done[key] != home and not home.exists():      # dropped somewhere else in 3-uploaded
                home.parent.mkdir(parents=True, exist_ok=True)
                done[key].rename(home)
            elif key not in done and key in manual:
                home.parent.mkdir(parents=True, exist_ok=True)
                manual.pop(key).rename(home)
            elif key not in done:
                fill(source[key], home)
            done[key] = home
            if key in manual:                                # it was copied across, not moved
                shutil.rmtree(manual.pop(key))
        elif app in ('scheduled', 'waiting'):
            if key in manual:
                shutil.rmtree(manual.pop(key))
        elif key in source:
            manual[key] = out / MANUAL / platform / brand / name
            fill(source[key], manual[key])
    for folder in (*manual.values(), *done.values()):        # folders made before the words were in one file
        write_words(folder)
    for root in (out / MANUAL, out / DONE):
        root.mkdir(parents=True, exist_ok=True)
        for d in sorted((d for d in root.rglob('*') if d.is_dir()), reverse=True):
            if not any(d.iterdir()):
                d.rmdir()
    return [(*k, manual[k]) for k in sorted(manual)], [(*k, done[k]) for k in sorted(done)]


# ---------------------------------------------------------------- the page
def read(folder, what):
    return sections(folder).get(what, '')


def dates(note):
    """('by' date, 'from' date) from the `By: 2026-12-24` and `From: 2027-01-01` lines of a note."""
    return tuple((m.group(1) if (m := re.search(rf'(?m)^{word}: (\d{{4}}-\d\d-\d\d)$', note)) else '') for word in ('By', 'From'))


def day(iso):
    return f'{int(iso[8:])} {datetime.date.fromisoformat(iso):%b %Y}' if iso else ''


def page(out, todo, done, state, titles, today, asked):
    e = html.escape
    titles = {a: t for a, _, f in done + todo if (t := read(f, 'title'))} | titles       # a YouTube title also names the video's other cards
    up = {(a, p) for a, p, _ in done}
    hand = {(a, p) for a, p, _ in todo}

    def chips(aid):
        bits = []
        for p in PLATFORMS:
            app, when = state.get((aid, p), ('', ''))
            if (aid, p) in up:
                bits.append(f'<li class="up">{p}: uploaded{" " + day(when) if app == "posted" else ""}</li>')
            elif (aid, p) in hand:
                bits.append(f'<li class="do">{p}: upload by hand</li>')
            elif app:
                bits.append(f'<li>{p}: {"scheduled " + day(when) if app == "scheduled" else "waiting in the app"}</li>')
        return f'<ul class="chips">{"".join(bits)}</ul>'

    def due(aid, platform, folder):
        """The note's dates. With neither, the day the app has for this platform, else the latest it has for the video."""
        by, start = dates(read(folder, 'note'))
        if by or start:
            return by, start
        return '', state.get((aid, platform), ('', ''))[1] or max((when for (a, _), (_, when) in state.items() if a == aid), default='')

    def order(item):
        by, start = due(*item)
        return (2, start) if start > today else (0, by) if by else (1, ''), item[1], item[0]

    cards = []
    for aid, platform, folder in sorted(todo, key=order):
        note = read(folder, 'note')
        by, start = due(aid, platform, folder)
        title = read(folder, 'title') or titles.get(aid) or read(folder, 'caption').split('\n')[0]
        when = (f'<b class="late">Too late: was for {day(by)}</b>' if by and by < today else f'<b class="soon">Upload by {day(by)}</b>' if by
                else f'<b class="wait">Wait until {day(start)}</b>' if start > today else '')
        words = '\n'.join(ln for ln in note.split('\n') if not re.match(r'(By|From): ', ln)).strip()
        rel = urllib.parse.quote((folder / f'{folder.name}.mp4').relative_to(out).as_posix())
        fields = [('Video file', str((folder / f'{folder.name}.mp4').resolve()))]
        fields += [('Description' if (what, platform) == ('caption', 'YouTube') else label, text) for what, label in FIELDS if (text := read(folder, what))]
        body = ''.join(f'<div class="f"><div class="h"><b>{label}</b><button type="button" aria-label="Copy {label.lower()}: {e(aid)}, {platform}">Copy</button></div>'
                       f'<pre>{e(text)}</pre></div>' for label, text in fields)
        cards.append(f'<article data-p="{platform}" data-b="{e(folder.parent.name)}"><header><span class="p {platform}">{platform}</span><h3>{e(title)}</h3></header>'
                     f'<p class="meta">{e(aid)} · {e(folder.parent.name)} · <a href="{rel}">Watch</a>{" · Made for kids: No" if platform == "YouTube" else ""} {when}</p>'
                     f'{f"<p class=note>{e(words)}</p>" if words else ""}{body}{chips(aid)}</article>')
    by_video = {}
    for aid, platform, folder in done:
        by_video.setdefault((folder.parent.name, aid), []).append((platform, folder))
    rows = ''.join(f'<tr data-b="{e(brand)}" data-p="{" ".join(p for p, _ in where)}"><td>{e(aid)}</td><td>{e(brand)}</td><td>{e(titles.get(aid) or read(where[0][1], "title"))}</td><td>{chips(aid)}</td></tr>'
                   for (brand, aid), where in sorted(by_video.items()))
    brands = sorted({f.parent.name for _, _, f in todo + done})
    options = lambda values: ''.join(f'<option>{e(v)}</option>' for v in values)
    (out / 'index.html').write_text(f'''<!doctype html><html lang="en-GB"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Uploads</title>
<style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui;max-width:960px;margin:0 auto;padding:16px}}article{{border:1px solid #8886;border-radius:8px;padding:12px 16px;margin:16px 0}}
header{{display:flex;gap:12px;align-items:center}}h3{{margin:0;font-size:1.1rem}}.p{{font-weight:700;border-radius:6px;padding:2px 10px;background:#444;color:#fff}}.p.YouTube{{background:#b80000}}.p.TikTok{{background:#00626b}}.p.Instagram{{background:#9c2070}}.p.Facebook{{background:#0b57b8}}.p.LinkedIn{{background:#0a4f86}}.p.X{{background:#222}}
.meta{{margin:6px 0}}.note{{border-left:4px solid #d80;padding-left:10px}}.meta b{{padding:1px 8px;border-radius:6px;color:#fff;margin-left:8px}}.soon{{background:#8a4b00}}.late{{background:#a00000}}.wait{{background:#555}}
.h{{display:flex;justify-content:space-between;align-items:center;margin-top:10px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;background:#8882;border-radius:6px;padding:8px 10px;margin:4px 0}}button,select,input{{font:inherit;padding:4px 12px}}
.chips{{display:flex;flex-wrap:wrap;gap:6px;list-style:none;padding:0;margin:10px 0 0;font-size:.9rem}}.chips li{{border:1px solid #8886;border-radius:6px;padding:0 8px}}.chips .do{{border-color:#d80;border-width:2px}}.chips .up{{background:#2a82}}
.bar{{position:sticky;top:0;background:Canvas;padding:8px 0;display:flex;gap:12px;flex-wrap:wrap;align-items:center}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;vertical-align:top;border-top:1px solid #8884;padding:6px 8px}}[hidden]{{display:none!important}}</style>
<h1>Uploads</h1><ol><li>Pick a card. Copy the video file path and paste it into the platform's file box, then copy each field.</li><li>Drag that video's folder from <b>2-manual</b> into <b>3-uploaded</b>.</li><li>Double-click <b>Refresh.cmd</b> to update this page.</li></ol><p>App last checked: {e(asked)}</p>
<div class="bar"><label>Platform <select id="p"><option value="">All</option>{options(p for p in PLATFORMS if any(p == x[1] for x in todo + done))}</select></label><label>Brand <select id="b"><option value="">All</option>{options(brands)}</select></label><label>Find <input id="q" type="search"></label></div>
<h2>To upload by hand: <span id="n1"></span></h2>{''.join(cards)}<h2>Uploaded: <span id="n2"></span></h2><table><thead><tr><th>Post</th><th>Brand</th><th>Title</th><th>Where it is</th></tr></thead><tbody>{rows}</tbody></table>
<script>const g=i=>document.getElementById(i);function f(){{for(const[s,n]of[['article','n1'],['tbody tr','n2']]){{let k=0;for(const a of document.querySelectorAll(s)){{const y=(!g('p').value||a.dataset.p.split(' ').includes(g('p').value))&&(!g('b').value||a.dataset.b===g('b').value)&&a.textContent.toLowerCase().includes(g('q').value.toLowerCase());a.hidden=!y;k+=y}}g(n).textContent=k}}}}
for(const i of['p','b','q'])g(i).addEventListener('input',f);f();document.addEventListener('click',async e=>{{const b=e.target.closest('article button');if(!b)return;const p=b.closest('.f').querySelector('pre');try{{await navigator.clipboard.writeText(p.textContent);b.textContent='Copied'}}catch{{getSelection().selectAllChildren(p);b.textContent='Press Ctrl+C'}}setTimeout(()=>b.textContent='Copy',1500)}})</script></html>''', encoding='utf-8')


def main(out=Path('out'), env=os.environ, client=None):
    out = Path(out).resolve()
    (out / SENT).mkdir(parents=True, exist_ok=True)
    cache = out / SENT / STATUS
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        if client is None:
            client = pp.Client(env['PUBLISHER_URL'], env['PUBLISHER_IMPORT_KEY'])
        saved = {'asked': now.isoformat(timespec='minutes'), 'posts': fetch(client)}
        cache.write_text(json.dumps(saved, ensure_ascii=False), encoding='utf-8')
    except (KeyError, pp.ApiError, pp.Unreachable, pp.RateLimited) as err:
        if not cache.is_file():                              # without it, everything the app has posted would look like work to do
            print(f'error: could not ask social-publisher what is posted ({err!r}). Set PUBLISHER_URL and PUBLISHER_IMPORT_KEY: docs/publisher.md', file=sys.stderr)
            return 1
        saved = json.loads(cache.read_text(encoding='utf-8'))
        print(f'warning: could not ask social-publisher ({type(err).__name__}), so this uses what it said at {saved["asked"]}', file=sys.stderr)
    state = statuses(saved['posts'], now.isoformat())
    todo, done = sort_out(out, state)
    page(out, todo, done, state, {p['key']: p['title'] for p in saved['posts']}, datetime.date.today().isoformat(), saved['asked'].replace('T', ' ')[:16] + ' UTC')
    (out / 'Refresh.cmd').write_text('@echo off\ncd /d "%~dp0.."\npy uploads.py || pause\nstart "" "%~dp0index.html"\n', encoding='ascii')
    print(f'uploads: {len(todo)} to upload by hand, {len(done)} uploaded. Open {out / "index.html"}')
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:2]))                           # python uploads.py [out folder]
