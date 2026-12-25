"""Live drawing: pictures that draw themselves on as you talk, and the videos made from them. See docs/live.md.

    python live.py example                      # the page to present from, and a still of every step
    python live.py example --video              # 1. a silent video to watch, with the script under it
    python live.py example --voice me.m4a       # 2. your voice in it: a long video, the shorts, and subtitles

    --page          only the page. No Chrome needed
    --tall          with --video: tall in place of wide
    --doc gdd.md    with --video: the document it was written from. Any number in the session that is not in the document is listed
    --private w.txt with --video: words that must not appear, one a line. It stops if one does
    --pen p.json    with --video or --voice: what you scribbled on the live page (its "Save pen" button), drawn again in the video
    --slides        a PDF to post on LinkedIn: a cover, every picture finished, and the end card, with its words. No voice needed
    --watch         a page that shows the picture you are changing each time you save the session. Ctrl+C stops it
    --shorts 1,3-5  with --voice: which pictures make each short. Without it, pictures are joined until each short is 15 seconds or more
    the-train 02    a show with several devlogs needs to know which one, for a video
    example 02 05   without --video or --voice: only the stills of these pictures

A session is a text file, live/sessions/<name>.md, or a path to one anywhere. A show is a folder in live/, for pictures drawn by hand in
code. Everything goes in out/live/<name>/. Set CHROME to its full path if it is not found. Videos need ffmpeg, and --voice needs
faster-whisper as well (see voiceover.py). Exits 1 if any words run off a picture or over each other.
"""
import argparse, array, base64, contextlib, hashlib, html, inspect, io, itertools, json, math, os, pathlib, re, shutil, subprocess, sys, tempfile, time, webbrowser
from concurrent.futures import ThreadPoolExecutor

import captions, cdp, music, voiceover

ROOT = pathlib.Path(__file__).resolve().parent
KIT, OUT = ROOT / 'live', ROOT / 'out' / 'live'
SIZES = {'wide': (1920, 1080), 'tall': (1080, 1350)}
FPS = 30
PACE = 2.2           # words a second in a silent video
TURN = 20            # seconds a silent video waits at "Your turn"
SHORT = 15          # seconds: pictures are joined until a short is at least this long
HOLD = .6           # the last picture stays up this long after the last word
END = 3.5           # seconds the end card is up
# The diagrams a session can use: the fewest and most parts, and whether it names its two sides (live/boards.js draws them).
KINDS = {'list': (1, 7, 0), 'steps': (2, 5, 0), 'loop': (2, 6, 0), 'compare': (2, 4, 0), 'stack': (2, 6, 0), 'graph': (1, 4, 1), 'grid': (4, 4, 1),
         'bars': (2, 6, 0), 'venn': (3, 4, 0), 'code': (1, 12, 0), 'photo': (1, 5, 0)}
TOP = ('foot', 'brand', 'end', 'cover', 'music', 'scratch', 'title', 'post', 'tags', 'hashtags')      # what can go at the top of a session
CATEGORY = {'ideaSquared': 'Science & Technology', 'Wellyboot Games': 'Gaming', 'AdoptDontShop': 'Pets & Animals', 'CreatrGrid': 'Science & Technology'}
MUSIC, SCRATCH = -25, -40          # how loud they are, in LUFS, next to a voice at -14. The music dips further while you talk
SMALL = set('a an and are at be but can do for how if in is it its not of on or our out so that the then this to up was we what when who why with you your'.split())
TONES = ('good', 'bad')
CARDS = ('list', 'steps', 'loop', 'compare', 'stack', 'grid')      # the diagrams with room for an icon
CURVES = ('up', 'down', 'flat', 'speeds up', 'levels off', 'hump', 'dip', 'wave', 'rising wave')


def find_chrome():
    names = [os.environ.get('CHROME'), 'google-chrome', 'chromium', 'chrome']
    names += [os.path.join(os.environ.get(v, ''), r'Google\Chrome\Application\chrome.exe')
              for v in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')]
    names.append('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    for n in names:
        if n and shutil.which(n):
            return shutil.which(n)
    sys.exit('Chrome not found. Set CHROME to its full path.')


def shows():
    return sorted(p.parent.name for p in KIT.glob('*/show.json'))


def pictures(show):
    return sorted((KIT / show).glob('[0-9][0-9]-*.js'))


def read(name):
    return (KIT / name).read_text(encoding='utf-8')


def icons():
    """The names of the little drawings in icons.js."""
    return re.findall(r'^  (\w+): \[', read('icons.js'), re.M)


def brands():
    return sorted(p.stem for p in (KIT / 'brands').glob('*.css'))


def cue(name, said):
    """The word a line is drawn on: the one after a ^, or the first that is in what is shown. -> (what is said, without the ^, and
    [the word, how many times it comes before that] or None for the start of the line)."""
    marked, words = [i for i, w in enumerate(said.split()) if re.match(r'\W*\^\w', w)], said.replace('^', '').split() if '^' in said else said.split()
    plain = [voiceover.plain(w) for w in words]
    shown = {voiceover.plain(w) for w in name.split()} - SMALL - {''}
    same = lambda a, b: a == b or min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))
    at = marked[0] if marked else next((i for i, w in enumerate(plain) if any(same(w, s) for s in shown)), 0)
    return ' '.join(words) if marked else said, [plain[at], plain[:at].count(plain[at])] if at else None


def when(words, on):
    """When the word a line is drawn on is said, in [[start, end, word]], or None if it never is."""
    found = [w[0] for w in words if on and voiceover.plain(w[2]) == on[0]]
    return found[min(on[1], len(found) - 1)] if found else None


def session_file(name):
    """The text file of a session, from its name or a path to it, or None."""
    for p in (KIT / 'sessions' / f'{name}.md', pathlib.Path(name)):
        if p.suffix == '.md' and p.is_file():
            return p
    return None


def parse_session(text):
    """A session's text -> (about, pictures). about has its name and everything in TOP. A picture is what board() in boards.js takes, with 'id' and 'says' as well.
    Raises ValueError, with the line it is about, when it cannot be drawn."""
    about, out = {'name': None, **dict.fromkeys(TOP, '')}, []

    def part_called(words, n, sign):
        names = [p['name'].strip() for p in out[-1]['parts']]
        close = [i for i, x in enumerate(names) if x == words] or [i for i, x in enumerate(names) if words in x]
        if len(close) != 1:
            stop(n, f'"{sign} {words}" must be {"only one" if close else "a"} line drawn before it: {", ".join(names)}')
        return close[0]

    def stop(n, why):
        raise ValueError(f'line {n}: {why}')
    for n, line in enumerate(text.splitlines(), 1):
        raw, line = line.rstrip(), line.strip()
        if not line or line.startswith('<!--'):
            continue
        if line.startswith('## '):
            out.append({'headline': line[3:].strip(), 'kind': None, 'axes': [], 'parts': [], 'notes': [], 'strikes': [], 'says': [], 'cues': {}, 'turns': [], 'post': '', 'line': n})
        elif line.startswith('# '):
            about['name'] = line[2:].strip()
        elif not out and (m := re.match(rf'({"|".join(TOP)}):\s*(.*)', line, re.I)):
            about[m[1].lower()] = m[2]
            if m[1].lower() == 'brand' and m[2] not in brands():
                stop(n, f'there is no brand called "{m[2]}". Use one of: {", ".join(brands())}')
        elif not out:
            stop(n, 'a picture starts with "## " and its headline')
        elif line[:2] == '? ':
            if not out[-1]['says']:
                stop(n, 'a "? " goes after something to draw')
            out[-1]['turns'].append([len(out[-1]['says']), line[2:].strip()])
        elif line.lower().startswith('post:'):
            out[-1]['post'] = line[5:].strip()
        elif line[:2] in ('- ', '* ', 'x '):
            board = out[-1]
            if not board['kind']:
                stop(n, f'say which diagram first: {", ".join(KINDS)}')
            code = board['kind'] == 'code' and line[0] == '-'
            if code:
                shown, _, said = raw.lstrip()[2:].rpartition(' | ') if ' | ' in raw else (raw.lstrip()[2:].removesuffix(' |'), '', '')
                shown, said = shown.rstrip(), said.strip()
            else:
                shown, _, said = (x.strip() for x in line[2:].partition('|'))
            if not shown.strip():
                stop(n, 'nothing to draw: write it as "- what is shown | what you say"')
            step = len(board['says']) + 1
            tags, target = [], ''
            if line[0] == '*':
                shown, _, target = (x.strip() for x in shown.partition(' -> '))
            elif line[0] == '-':
                shown, tail = re.fullmatch(r'(.*?)((?:\s+@\w+)*)', shown).groups()
                tags = tail.replace('@', '').split()
                if code and not {*tags} <= {*TONES}:
                    shown, tags = shown + tail, []                 # code has its own @
            for tag in tags:
                if tag not in TONES and tag not in icons():
                    stop(n, f'there is no "@{tag}". Use @good, @bad or an icon: {", ".join(icons())}')
                if tag in TONES and board['kind'] == 'venn' or tag not in TONES and board['kind'] not in CARDS:
                    stop(n, f'"@{tag}" cannot go in a {board["kind"]}')
            name, _, more = (shown, '', '') if code else (x.strip() for x in shown.partition(' = '))
            if line[0] == 'x':
                board['strikes'].append({'to': part_called(shown, n, 'x'), 'step': step})
            elif line[0] == '*':
                board['notes'].append({'words': shown, 'step': step})
                if target:
                    board['notes'][-1]['to'] = part_called(target, n, '->')
            else:
                if board['kind'] == 'graph' and more not in CURVES:
                    stop(n, f'a line on a graph is "- Name = shape". Shapes: {", ".join(CURVES)}')
                if board['kind'] == 'bars' and not re.search(r'\d', more):
                    stop(n, 'a bar is "- Name = number"')
                if board['kind'] == 'photo' and not re.fullmatch(r'\d+(\.\d+)?( \d+(\.\d+)?){1}(( \d+(\.\d+)?){2})?', more):
                    stop(n, 'a ring on a photo is "- Words = across down", or "= left top width height", each out of 100')
                board['parts'].append({'name': name, 'more': more, 'step': step, **{'tone' if t in TONES else 'icon': t for t in tags}})
            if not said and (code or line[0] == 'x'):
                if not board['says']:
                    stop(n, 'the first line needs something to say: "- what is shown | what you say"')
                board['says'].append(None)                 # drawn while the line before is still being said
                continue
            said, on = cue('' if code else shown if line[0] == '*' else name, said or (shown if line[0] == '*' else name))
            board['says'].append(said)
            if on:
                board['cues'][step] = on
        else:
            kind, _, axes = (x.strip() for x in line.partition(':'))
            if kind not in KINDS:
                stop(n, f'there is no diagram called "{kind}". Use one of: {", ".join(KINDS)}')
            if out[-1]['kind']:
                stop(n, 'one diagram a picture. Start a new one with "## "')
            out[-1].update(kind=kind, axes=[x.strip() for x in axes.split('>')] if axes else [])
            if kind == 'photo':
                if not re.search(r'\.(png|jpe?g|webp)$', axes, re.I):
                    stop(n, 'write it as "photo: path/to/picture.png"')
                out[-1].update(image=axes, axes=[])
            elif len(out[-1]['axes']) != 2 * KINDS[kind][2]:
                stop(n, f'write it as "{kind}: along the bottom > up the side"' if KINDS[kind][2] else f'"{kind}" goes on a line of its own')
    if not about['name']:
        raise ValueError('line 1: start with "# " and the name of the session')
    if not out:
        raise ValueError('there are no pictures. Each starts with "## " and its headline')
    if about['cover'] and not (about['cover'].isdigit() and 1 <= int(about['cover']) <= len(out)):
        raise ValueError(f'"cover:" is the number of a picture, from 1 to {len(out)}')
    for i, b in enumerate(out, 1):
        least, most, _ = KINDS.get(b['kind'], (1, 0, 0))
        if not least <= len(b['parts']) <= most:
            stop(b['line'], f'"{b["headline"]}" needs {least} to {most} "- " lines, and has {len(b["parts"])}' if b['kind'] else f'"{b["headline"]}" has no diagram')
        b['id'] = f'{i:02d}-' + (re.sub(r'[^a-z0-9]+', '-', b['headline'].lower()).strip('-')[:40].strip('-') or 'picture')
    return about, out


def load(show):
    """A show or a session -> its data: name, foot, facts, notes, the code of each picture, and the groups they come in.
    A group is one video: its title, its pictures, and what is said: [picture, first step, last step, words]. A gap for Alex to talk
    off the script has no steps, its question for words, and 'turn' on the end."""
    path = session_file(show)
    if path:
        about, boards = parse_session(path.read_text(encoding='utf-8'))
        notes, code, says, cues, images = {}, {}, [], {}, {}
        for b in boards:
            for k, note in enumerate(b['notes']):
                note['key'] = f'{b["id"]}.{k}'
                notes[note['key']] = note.pop('words')
            code[b['id']] = 'board(' + json.dumps({k: b[k] for k in ('headline', 'kind', 'axes', 'parts', 'notes', 'strikes', 'image') if k in b}, ensure_ascii=False) + ');'
            if 'image' in b:
                images[b['image']] = picture_file(b['image'], path.parent)
            cues |= {(b['id'], i): on for i, on in b['cues'].items()}
            for i, s in enumerate(b['says'], 1):
                if s is None:
                    next(x for x in reversed(says) if len(x) == 4)[2] = i
                    continue
                says += [[b['id'], i, i, s]] + [[b['id'], i + 1, i, ask, 'turn'] for at, ask in b['turns'] if at == i]
        titles = {b['id']: b['headline'] for b in boards}
        if about['end']:
            code['end'], titles['end'] = f'ending({json.dumps(about["end"], ensure_ascii=False)});', 'End card'
        return {'id': path.stem, **about, 'facts': {}, 'notes': notes, 'code': code, 'cues': cues, 'images': images, 'posts': {b['id']: b['post'] for b in boards},
                'groups': [{'title': about['name'], 'visuals': list(code), 'titles': titles, 'says': says}]}
    if show not in shows():
        raise ValueError(f'there is no session or show called "{show}". There are: {", ".join(shows() + sessions())}')
    about = json.loads(read(f'{show}/show.json'))
    return {'id': show, 'name': about['name'], 'foot': about['foot'], 'facts': json.loads(read(f'{show}/facts.json')),
            'notes': json.loads(read(f'{show}/notes.json')), 'code': {p.stem: p.read_text(encoding='utf-8') for p in pictures(show)}, 'groups': groups(show)}


def picture_file(name, beside):
    """A picture for a "photo", small enough to go in the page: {'src', 'w', 'h'}. name is a path from the session, or from here."""
    from PIL import Image, ImageOps
    file = next((p for p in (beside / name, ROOT / name) if p.is_file()), None)
    if not file:
        raise ValueError(f'there is no picture at {name}')
    with Image.open(file) as im:
        im = ImageOps.exif_transpose(im)
        im.thumbnail((1920, 1920))
        out = io.BytesIO()
        im.convert('RGBA').save(out, 'PNG')
        return {'src': 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode(), 'w': im.width, 'h': im.height}


def sessions():
    return sorted(p.stem for p in (KIT / 'sessions').glob('*.md'))


def groups(show):
    """The pictures of a show in devlog order, with what is said over them, from its devlogs."""
    out = []
    for p in sorted((KIT / show / 'devlogs').glob('[0-9][0-9]-*.md')):
        md = p.read_text(encoding='utf-8')
        stems = re.findall(r'`([\w-]+)`', re.search(r'^\*\*Pictures:\*\* (.+)', md, re.M).group(1))
        titles = {v: v[3:].replace('-', ' ').capitalize() for v in stems}
        says, last = [], {}
        for name, a, b, words in re.findall(r'^\| (.+?)(?:, steps? (\d+)(?: (?:to|and) (\d+))?)? \| (.+?) \|$', md, re.M):
            if not a:
                if name == 'Your turn' and says:
                    stem = says[-1][0]
                    says.append([stem, last[stem] + 1, last[stem], words, 'turn'])
                continue
            stem = next((v for v, t in titles.items() if t == name), None)
            if not stem:
                raise ValueError(f'{p.name}: there is no picture called "{name}"')
            says.append([stem, last.get(stem, 0) + 1, int(b or a), words])      # steps the script jumps over are drawn with the next line
            last[stem] = int(b or a)
        out.append({'title': re.search(r'^# \d+: (.+)', md).group(1), 'visuals': stems, 'titles': titles, 'says': says})
    return out


def live_page(show, watch=''):
    """Every picture, the fonts and the presenting controls in one file that opens on its own. watch: a stamp, for a page that
    loads itself again when changed.js beside it has another."""
    d = load(show)
    brand = d.get('brand')
    css = ''.join(re.sub(r'url\(([^)]+\.woff2)\)', lambda m: 'url(data:font/woff2;base64,' + base64.b64encode((p.parent / m[1]).read_bytes()).decode() + ')', p.read_text(encoding='utf-8'))
                  for p in [KIT / 'kit.css'] + ([KIT / 'brands' / f'{brand}.css'] if brand else []))
    about = {k: d[k] for k in ('id', 'name', 'foot')} | ({'watch': watch} if watch else {})
    if brand:
        about |= {'brand': brand, 'mark': read(f'brands/{brand}.svg').strip()}
    data = ''.join(f'const {k} = {json.dumps(v, ensure_ascii=False)};\n'.replace('</', '<\\/') for k, v in
                   (('SHOW', about), ('FACTS', d['facts']), ('NOTES', d['notes']), ('IMAGES', d.get('images', {})), ('GROUPS', d['groups'])))
    code = ''.join(f'VISUALS[{json.dumps(k)}] = () => {{\n{v}\n}};\n'.replace('</script', '<\\/script') for k, v in d['code'].items())
    page = read('live.html')
    for mark, text in (('/*NAME*/', html.escape(d['name'])), ('/*KIT*/', css), ('/*DATA*/', data),
                       ('/*SCRIPTS*/', read('kit.js') + read('icons.js') + read('boards.js') + code + read('live.js'))):
        page = page.replace(mark, text)
    return page


@contextlib.contextmanager
def opened(page):
    """The page in a Chrome of its own -> (its tab, a function that runs a line of script in it)."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        proc = subprocess.Popen(cdp.launch_args(find_chrome(), os.path.join(tmp, 'profile')), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ws = None
        try:
            port = cdp._debug_port(os.path.join(tmp, 'profile'), proc)
            ws = cdp.WebSocket('127.0.0.1', port, cdp._page_socket(port))
            tab = cdp.Page(ws)
            tab.call('Page.enable')

            def js(code):
                r = tab.call('Runtime.evaluate', {'expression': code, 'returnByValue': True, 'awaitPromise': True})
                if 'exceptionDetails' in r:
                    raise cdp.CDPError(r['exceptionDetails'].get('exception', {}).get('description', 'script error'))
                return r['result'].get('value')
            tab.events = []
            tab.call('Page.navigate', {'url': page.as_uri() + '#still'})
            tab.wait_event('Page.loadEventFired', 30)
            # Fonts load when first used, and shapes do not wait for them: ask for them all up front.
            js('Promise.all([...document.fonts].map(f => f.load())).then(() => true)')
            yield tab, js
        finally:
            cdp._shut_down(proc, ws)


def faults(page, names):
    """What is wrong with how these pictures are laid out, in both shapes, without taking any stills."""
    out = []
    with opened(page) as (tab, js):
        for shape, (w, h) in SIZES.items():
            tab.call('Emulation.setDeviceMetricsOverride', cdp.metrics(w, h, 1, False))
            for name in names:
                out += [f'{name} {shape}: {f}' for f in js(f'build({json.dumps(name)}, {json.dumps(shape)}); show(steps()); faults()')]
    return out


def sheet(files, out):
    """One small image with every picture finished, to look at in one go."""
    from PIL import Image
    across, w = min(4, len(files)), 480
    with Image.open(files[0]) as im:
        h = round(im.height * w / im.width)
    whole = Image.new('RGB', (across * w, -(-len(files) // across) * h))
    for i, f in enumerate(files):
        with Image.open(f) as im:
            whole.paste(im.convert('RGB').resize((w, h)), (i % across * w, i // across * h))
    whole.save(out, quality=85)
    print(f'Every picture, finished: {out}')


NUMBERS = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split()


def numbers(text):
    """Every number in some text, whether in figures or words. One, two and three are left out: they are mostly just ways of talking."""
    text = re.sub(r'(?<=\d),(?=\d{3})', '', text.lower())
    out = {int(n) for n in re.findall(r'\d+', text)}
    for tens, unit in re.findall(rf'\b({"|".join(TENS)})(?:[- ]({"|".join(NUMBERS[1:10])}))?\b', text):
        out.add((TENS.index(tens) + 2) * 10 + (NUMBERS.index(unit) if unit else 0))
    out |= {NUMBERS.index(w) for w in re.findall(rf'\b({"|".join(NUMBERS[4:])})\b', re.sub(rf'\b({"|".join(TENS)})[- ]\w+', '', text))}
    return out - {1, 2, 3}


def everything(d, g):
    """All the words of one video, said and shown."""
    code = ' '.join(d['code'][v] for v in g['visuals'] if d['code'][v].startswith('board('))
    return '\n'.join([g['title'], *(d.get(k, '') for k in ('foot', 'end', 'title', 'post', 'tags', 'hashtags')), *d.get('posts', {}).values(), *(s[3] for s in g['says']), *d['notes'].values(), *re.findall(r'"(?:headline|name|more)": "((?:[^"\\]|\\.)*)"', code)])


def check(d, g, page, doc, private):
    """Everything that can be checked without a person. Raises ValueError for what must be put right, and prints what needs a look."""
    text = everything(d, g)
    words = [w.strip() for w in private.read_text(encoding='utf-8').splitlines() if w.strip()] if private else []
    wrong = [f'the words "{w}" are private' for w in words if w.lower() in (text + ''.join(d['code'][v] for v in g['visuals'])).lower()] + faults(page, g['visuals'])
    if wrong:
        raise ValueError('put these right first:\n  ' + '\n  '.join(wrong))
    if doc:
        loose = sorted(numbers(text) - numbers(doc.read_text(encoding='utf-8')))
        print(f'Not in {doc.name}, so check them: {", ".join(map(str, loose))}' if loose else f'Every number is in {doc.name}.')
    said = [s for s in g['says'] if len(s) == 4]
    long = [s[3] for s in said if len(s[3].split()) > 60]
    if long:
        print('Long to say in one breath:' + ''.join(f'\n  {x[:70]}...' for x in long))
    print(f'{len(scenes(g["says"]))} pictures, {sum(len(s[3].split()) for s in said)} words, {len(g["says"]) - len(said)} gaps for you to talk')


def draw(page, names):
    """A still of every step -> ({picture: {shape: steps}}, what is wrong with them)."""
    problems, made = [], {}
    with opened(page) as (tab, js):
        for name in names:
            folder = page.parent / name
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            for shape, (w, h) in SIZES.items():
                tab.call('Emulation.setDeviceMetricsOverride', cdp.metrics(w, h, 1, False))
                js(f'build({json.dumps(name)}, {json.dumps(shape)})')
                n = js('steps()')
                for i in range(1, n + 1):
                    js(f'show({i}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))')
                    shot = tab.call('Page.captureScreenshot', {'format': 'png'}, timeout=120)
                    (folder / f'{shape}-{i}.png').write_bytes(base64.b64decode(shot['data']))
                problems += [f'{name} {shape}: {f}' for f in js('faults()')]
                made.setdefault(name, {})[shape] = n
    return made, problems


# ---------------------------------------------------------------- video
def film_key(d, scene, shape):
    """A name for one picture's film that is another as soon as anything in it is: its code, its words and timing, and how it is drawn."""
    name = scene['name']
    mine = d['notes'] if not name[:2].isdigit() or d['facts'] else {k: v for k, v in d['notes'].items() if k.startswith(name + '.')}
    brand = d.get('brand')
    look = [read(f) for f in ('kit.css', 'kit.js', 'icons.js', 'boards.js', 'film.js', 'live.html')] + ([read(f'brands/{brand}.{x}') for x in ('css', 'svg')] if brand else [])
    images = [v for k, v in d.get('images', {}).items() if json.dumps(k, ensure_ascii=False) in d['code'][name]]
    rounded = lambda x: round(x, 3) if isinstance(x, float) else [rounded(y) for y in x] if isinstance(x, (list, tuple)) else {k: rounded(v) for k, v in x.items()} if isinstance(x, dict) else x
    whole = json.dumps([shape, FPS, PACE, TURN, d['code'][name], mine, d['facts'], d['foot'], brand, images, look, inspect.getsource(film), inspect.getsource(voiceover.subtitles),
                        rounded({k: v for k, v in scene.items() if k not in ('at', 'lines')})], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(whole.replace(name, '').encode()).hexdigest()[:20]       # its number can change, when one is put in before it


def film(page, scene, shape, folder):
    """Photograph one picture frame by frame. scene: {'name', 'rows': [[first step, last step, words said]]} to go at reading pace, and for
    a voice also 'times' (when each row is said), 'words' (when each word is) and 'frames'. Either can have 'cues' (how far into each row its
    drawing starts, 0 to 1) and 'pen' (what was scribbled on it). -> (a file for each frame, its subtitles, when something is being drawn)."""
    w, h = SIZES[shape]
    high = 1920 if shape == 'tall' else h                    # a tall video is taller than the picture
    files, last = [], None
    with opened(page) as (tab, js):
        tab.call('Emulation.setDeviceMetricsOverride', cdp.metrics(w, high, 1, False))
        js(read('film.js') + f';build({json.dumps(scene["name"])}, {json.dumps(shape)});frame({json.dumps(shape)})')
        rows = [[a, b, TURN if turn else len(said.split()) / PACE + .7, *t, on] for (a, b, said, *turn), t, on in
                zip(scene['rows'], scene.get('times') or [[None, None]] * len(scene['rows']), scene.get('cues') or [0] * len(scene['rows']))]
        js('Promise.all([...stage.querySelectorAll("img")].map(i => i.decode())).then(() => true)')
        plan = js(f'paced({json.dumps(rows)})')
        words = scene.get('words') or [x for (_, _, said, *turn), t in zip(scene['rows'], plan['times']) if not turn for x in voiceover.spread(said, *t)]
        n = scene.get('frames') or math.ceil(plan['length'] * FPS)
        subs = [[a, min(b, n / FPS), text] for a, b, text in voiceover.subtitles(words, shape == 'wide')]
        subs += [[*t, f'Your turn: {voiceover.no_stops(ask)}'] for (_, _, ask, *turn), t in zip(scene['rows'], plan['times']) if turn]
        shown = [[*s, [[w[0], voiceover.no_stops(w[2])] for w in words if s[0] - .001 <= w[0] < s[1]]] if shape == 'tall' and not s[2].startswith('Your turn:') else s for s in subs]
        pen = js(f'var strokes = scribbled({json.dumps(scene.get("pen", {}).get(shape, []))}, {json.dumps(plan["events"])}, {n / FPS}); strokes.map(s => [s.t, s.t + s.long])')
        js(f'cue({json.dumps(plan["events"])}, {json.dumps(shown)}, strokes)')
        for i in range(n):
            now = js(f'seek({i / FPS})')
            if now != last:
                shot = tab.call('Page.captureScreenshot', {'format': 'jpeg', 'quality': 95}, timeout=120)
                file, last = folder / f'{scene["name"]}-{shape}-{i:06d}.jpg', now
                file.write_bytes(base64.b64decode(shot['data']))
            files.append(file)
        gone = js('seek(1e6), missing()')
        if gone:
            raise RuntimeError(f'{scene["name"]}: these words never showed: {" ".join(gone)}')
    return files, subs, [[e['t'], e['t'] + e['long']] for e in plan['events']] + pen


def films(d, page, wanted, kept):
    """Film several pictures with a few Chromes at once. wanted: [(scene, shape)]. What was filmed last time and has not changed is in the folder
    kept, and is used again. What is there and not wanted now goes."""
    kept.mkdir(parents=True, exist_ok=True)
    keys = [film_key(d, *w) for w in wanted]
    new = {k: w for k, w in zip(keys, wanted) if not (kept / k / 'film.json').is_file()}

    def make(item):
        key, (scene, shape) = item
        part, done = kept / f'{key}.part', kept / key
        for old in (part, done):
            shutil.rmtree(old, ignore_errors=True)
        part.mkdir()
        files, subs, marks = film(page, scene, shape, part)
        (part / 'film.json').write_text(json.dumps([[f.name for f in files], subs, marks]), encoding='utf-8')
        for go in range(20):                                   # a virus scanner can hold a new file for a moment on Windows
            try:
                part.rename(done)
                break
            except PermissionError:
                if go == 19:
                    raise
                time.sleep(.25)
    if new:
        with ThreadPoolExecutor(min(4, os.cpu_count() or 1, len(new))) as pool:
            list(pool.map(make, new.items()))
    for old in kept.iterdir():
        if old.name not in keys:
            shutil.rmtree(old, ignore_errors=True)
    print(f'Filmed {len(new)} of {len(wanted)}. The rest had not changed.' if len(new) < len(wanted) else f'Filmed all {len(wanted)}.')
    out = []
    for k in keys:
        names, subs, marks = json.loads((kept / k / 'film.json').read_text(encoding='utf-8'))
        out.append(([kept / k / n for n in names], subs, marks))
    return out


def run(args):
    p = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', *map(str, args)], capture_output=True)
    if p.returncode:
        raise RuntimeError('ffmpeg: ' + p.stderr.decode(errors='replace')[-600:])
    return p.stderr.decode(errors='replace')


def clean(recording, folder):
    """A recording in any format, at a steady loudness -> (its samples, its silences as [(start, end)])."""
    first, out = folder / 'first.wav', folder / 'voice.wav'
    # Rumble out, a little noise off, then one change of volume for all of it. Nothing is brightened: that made the voice harsh before.
    run(['-i', recording, '-vn', '-ac', 1, '-ar', voiceover.RATE, '-af', 'highpass=f=70,afftdn=nr=8', first])
    found = re.findall(r'^\s+I:\s+(-?[\d.]+) LUFS', run(['-i', first, '-af', 'ebur128', '-f', 'null', '-']), re.M)
    if not found or float(found[-1]) < -60:
        raise ValueError(f'there is no sound in {recording}')
    said = run(['-i', first, '-af', f'volume={min(40.0, -14 - float(found[-1])):.2f}dB,alimiter=limit=0.84:level=disabled,'
                f'silencedetect=n=-38dB:d={voiceover.QUIET}', '-c:a', 'pcm_s16le', '-f', 's16le', out])
    samples = array.array('h', out.read_bytes())
    starts, ends = ([float(x) for x in re.findall(rf'silence_{k}: (-?[\d.]+)', said)] for k in ('start', 'end'))
    return samples, [(max(0, a), b) for a, b in zip(starts, ends + [len(samples) / voiceover.RATE])]


def end_card(d):
    """The end card as a scene for film(), in a list, or nothing if there is none."""
    return [{'name': 'end', 'rows': [[1, 1, '']], 'times': [[0, END]], 'frames': round(END * FPS)}] if d.get('end') else []


def scratches(marks, length, folder):
    """The sound of a pen for as long as something is being drawn, and silence between. marks: [[start, end]]. -> a raw file."""
    loop, rate = folder / 'pen.raw', voiceover.RATE
    if not loop.is_file():
        # Soft noise that swells a few times a second, as a pen does going back and forth.
        run(['-f', 'lavfi', '-i', f'anoisesrc=color=pink:r={rate}:d=30:seed=7', '-af', 'highpass=f=1500,lowpass=f=6500,tremolo=f=5.3:d=0.75,tremolo=f=1.7:d=0.35,'
             f'loudnorm=I={SCRATCH + 14}:TP=-6,volume=-14dB', '-ar', rate, '-ac', 1, '-c:a', 'pcm_s16le', '-f', 's16le', loop])
    noise, whole = array.array('h', loop.read_bytes()), array.array('h', bytes(2 * round(length * rate)))
    for a, b in marks:
        i, n = round(a * rate), min(round((b - a) * rate), len(noise), len(whole) - round(a * rate))
        if n > rate // 10:
            begin = i % (len(noise) - n + 1)
            whole[i:i + n] = voiceover.splice(noise, [(begin / rate, (begin + n) / rate)])[:n]
    file = folder / f'pen-{len(list(folder.glob("pen-*")))}.raw'
    file.write_bytes(whole.tobytes())
    return file


def tune(d):
    """The music for a session's videos -> (its file, where to start), or None. "music: none" is silence, and "music: vintage" picks one."""
    pool, wish = music.tracks_for(d.get('brand')), d.get('music', '').lower()
    if wish in music.OFF or not pool and not wish:
        return None
    if wish:
        pool = [t for t in pool if pathlib.Path(t).stem == wish]
        if not pool:
            raise ValueError(f'there is no music called "{wish}" for {d.get("brand") or "a session with no brand"}')
    track = pool[int(hashlib.sha256(d['id'].encode()).hexdigest(), 16) % len(pool)]
    file = music.music_dir() / track
    return file, music.steady_start(file, track, music.load_cuts(), 0.0)


def mix(voice, pen, song, length):
    """ffmpeg's inputs and filter for the sound of a video, after input 0: the voice, the pen under it, and music that dips while someone talks."""
    raw = ['-f', 's16le', '-ar', voiceover.RATE, '-ac', 1]
    args, chain, names = [*raw, '-i', voice], f'[1:a]apad=whole_dur={length:.4f}', '[v]'
    if song:
        file, start = song
        loud = float(re.findall(r'^\s+I:\s+(-?[\d.]+) LUFS', run(['-i', file, '-af', 'ebur128', '-f', 'null', '-']), re.M)[-1])
        args += ['-stream_loop', -1, '-i', file]
        chain += f',asplit[v][key];[2:a]atrim=start={start}:end={start + length:.4f},asetpts=PTS-STARTPTS,aresample={voiceover.RATE},aformat=channel_layouts=mono,volume={MUSIC - loud:.2f}dB[m0];' \
                 f'[m0][key]sidechaincompress=threshold=0.02:ratio=2:attack=60:release=700,afade=t=in:d=0.6,afade=t=out:st={max(0, length - 1.5):.3f}:d=1.5[m]'
        names += '[m]'
    else:
        chain += '[v]'
    if pen:
        args += [*raw, '-i', pen]
        names += f'[{3 if song else 2}:a]'
    count = names.count('[')
    return args, chain + (f';{names}amix=inputs={count}:normalize=0:duration=first,' if count > 1 else f';{names}') + 'alimiter=limit=0.84:level=disabled[a]'


def save(made, samples, out, end=(), d=None, song=None):
    """Write the pictures already filmed, one after the other, then the end card if there is one, as an mp4 with its subtitles beside it.
    -> its length in seconds."""
    files = [f for one, *_ in made for f in one]
    if samples is not None:
        files += [files[-1]] * round(HOLD * FPS)
    files += [f for one, *_ in end for f in one]
    out.parent.mkdir(parents=True, exist_ok=True)
    subs, marks, at = [], [], 0
    for one, some, drawn in made:
        marks += [[a + at, b + at] for a, b in drawn if a * FPS < len(one)]
        subs += [[a + at, b + at, text] for a, b, text in some]
        at += len(one) / FPS
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # Each picture is read once and held, not read again for every frame it is up: most of a long video is held.
        held = pathlib.Path(tmp) / 'frames.txt'
        held.write_text(''.join("file '" + f.as_posix().replace("'", "'\\''") + f"'\noption framerate {FPS}\nduration {len(list(same)) / FPS:.6f}\n" for f, same in itertools.groupby(files)), encoding='utf-8')
        args = ['-f', 'concat', '-safe', '0', '-i', held]
        if samples is not None:
            raw = pathlib.Path(tmp) / 'voice.raw'
            raw.write_bytes(samples.tobytes())
            length = len(files) / FPS
            pen = None if (d or {}).get('scratch', '').lower() in music.OFF else scratches(marks, length, pathlib.Path(tmp))
            more, chain = mix(raw, pen, song, length)
            args += [*more, '-filter_complex', chain, '-map', '0:v', '-map', '[a]', '-c:a', 'aac', '-b:a', '192k']
            out.with_suffix('.srt').write_text(voiceover.srt(subs), encoding='utf-8')
        run([*args, '-vf', f'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,fps={FPS},tpad=stop_mode=clone:stop=-1', '-frames:v', len(files),
             '-c:v', 'libx264', '-preset', 'veryfast' if samples is None else 'medium', '-crf', 17, '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
             '-color_range', 'tv', '-movflags', '+faststart', out])
    return len(files) / FPS


def group(d, which):
    """One video of a session or show -> (its group, the start of its file names)."""
    if which is None and len(d['groups']) > 1:
        raise ValueError('say which one: ' + ', '.join(f'{i:02d} ({g["title"]})' for i, g in enumerate(d['groups'], 1)))
    if which is not None and not (which.isdigit() and 1 <= int(which) <= len(d['groups'])):
        raise ValueError(f'which video is a number from 1 to {len(d["groups"])}, not {which}')
    i = int(which or 1)
    return d['groups'][i - 1], d['id'] + (f'-{i:02d}' if len(d['groups']) > 1 else '')


def scenes(says):
    """Lines of script -> its pictures: [{'name', 'rows'}]."""
    out = []
    for name, *row in says:
        if not out or out[-1]['name'] != name:
            out.append({'name': name, 'rows': []})
        out[-1]['rows'].append(row)
    return out


def covers(page, wanted):
    """Covers for videos. wanted: [(picture, shape, file)]."""
    with opened(page) as (tab, js):
        js(read('film.js'))
        for name, shape, file in wanted:
            w, h = SIZES[shape]
            tab.call('Emulation.setDeviceMetricsOverride', cdp.metrics(w, 1920 if shape == 'tall' else h, 1, False))
            js(f'as_cover = true; build({json.dumps(name)}, {json.dumps(shape)}); frame({json.dumps(shape)}); if (wide) stage.style.cssText = ""; show(steps());'
               'Promise.all([...stage.querySelectorAll("img")].map(i => i.decode())).then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true)))))')
            file.write_bytes(base64.b64decode(tab.call('Page.captureScreenshot', {'format': 'jpeg', 'quality': 92}, timeout=120)['data']))


def slides(d, page, g, name):
    """The pictures as a PDF, which LinkedIn shows as slides, and the words to post with it."""
    from package import write_pdf
    folder, pics = page.parent / 'video', scenes(g['says'])
    folder.mkdir(parents=True, exist_ok=True)
    title = d.get('title') or g['title']
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        files = []
        with opened(page) as (tab, js):
            tab.call('Emulation.setDeviceMetricsOverride', cdp.metrics(*SIZES['tall'], 1, False))
            for picture, words in [(cover_picture(d, pics), title), *((s['name'], '') for s in pics), *((s['name'], '') for s in end_card(d))]:
                js(f'as_cover = {json.dumps(bool(words))}; cover_words = {json.dumps(words)}; build({json.dumps(picture)}, "tall"); show(steps());'
                   'Promise.all([...stage.querySelectorAll("img")].map(i => i.decode())).then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true)))))')
                files.append(pathlib.Path(tmp) / f'{len(files):02d}.png')
                files[-1].write_bytes(base64.b64decode(tab.call('Page.captureScreenshot', {'format': 'png'}, timeout=120)['data']))
        out = folder / f'{name}-slides.pdf'
        write_pdf(files, out)
        sheet(files, out.with_suffix('.jpg'))
    marks = [t if t.startswith('#') else '#' + t for t in d.get('hashtags', '').replace(',', ' ').split()][:captions.RULES['LinkedIn']['hashtags']]
    words = d.get('post') or '\n\n'.join(x for x in (title, d.get('end')) if x)
    parts = [('CHECK FIRST', f'On LinkedIn: start a post, add a document, and choose {out.name}.'), ('LINKEDIN: DOCUMENT TITLE', title),
             ('LINKEDIN: POST', words + ('\n\n' + ' '.join(marks) if marks else ''))]
    out.with_name(f'{name}-slides-post.txt').write_text('\n\n'.join(f'=== {h} ===\n{x}' for h, x in parts) + '\n', encoding='utf-8')
    print(f'{out} ({len(files)} slides). Its words: {name}-slides-post.txt')


def cover_picture(d, pics):
    """The picture a long video's cover is made from: "cover: 3", or the first that was said."""
    wish = f'{int(d["cover"]):02d}-' if d.get('cover') else ''
    return next((p['name'] for p in pics if wish and p['name'].startswith(wish)), pics[0]['name'])


def post_words(d, g, pics, video, short):
    """Everything to paste when one video is uploaded, as the text of its post.txt. pics: its pictures, with 'at' and 'frames'."""
    first = pics[0]['name']
    title = g['titles'][first] if short else d.get('title') or g['title']
    words = (d.get('posts', {}).get(first) if short else d.get('post')) or '\n\n'.join(x for x in (title, d.get('end')) if x)
    marks = [t if t.startswith('#') else '#' + t for t in d.get('hashtags', '').replace(',', ' ').split()]
    tags = [t.strip() for t in d.get('tags', '').split(',') if t.strip()]
    hashed = lambda n, more=(): '\n\n' + ' '.join([*more, *marks][:n]) if marks or more else ''
    starts = [p['at'] / FPS for p in pics]
    # YouTube makes chapters of a list of times when there are three or more, each at least ten seconds.
    chapters = '' if short or len(pics) < 3 or min(p['frames'] for p in pics) < 10 * FPS else '\n\n' + '\n'.join(
        f'{int(t) // 60}:{int(t) % 60:02d} {g["titles"][p["name"]]}' for t, p in zip(starts, pics))
    for wrong in captions.youtube_problems(title, tags):
        print(f'  {video.name}: ' + re.sub(r' \(.*', '', wrong) + (' (add a "tags:" line at the top of the session)' if wrong.startswith('no tags') else ''))
    parts = [('CHECK FIRST', f'Upload {video.name}' + (' to all three.' if short else ' to YouTube as an ordinary video.') + f'\nCover: {video.stem}-cover.jpg\nTurn automatic captions off: they are already on the video.')]
    if short:
        parts.append(('TIKTOK: CAPTION', words + hashed(captions.RULES['TikTok']['hashtags'])))
    kind = 'YOUTUBE SHORTS' if short else 'YOUTUBE'
    parts += [(f'{kind}: TITLE', title), (f'{kind}: DESCRIPTION', words + chapters + hashed(captions.RULES['YouTube']['hashtags'], ['#Shorts'] if short else [])),
              (f'{kind}: TAGS', ', '.join(tags)), (f'{kind}: SETTINGS', 'Not made for kids.' + (f' Category: {CATEGORY[d["brand"]]}.' if d.get('brand') in CATEGORY else ''))]
    if short:
        parts.append(('META REELS, INSTAGRAM AND FACEBOOK: CAPTION', words + hashed(captions.RULES['Instagram']['hashtags'])))
    return '\n\n'.join(f'=== {h} ===\n{x}' for h, x in parts) + '\n'


def pen_marks(file, d):
    """What "Save pen" on the live page made -> {picture: {shape: strokes}}."""
    if not file:
        return {}
    try:
        found = json.loads(file.read_text(encoding='utf-8'))['pictures']
    except (ValueError, KeyError, TypeError):
        raise ValueError(f'{file} is not a pen file. "Save pen" on the live page makes one') from None
    for name in sorted(set(found) - set(d['code'])):
        print(f'  the pen marks on "{name}" are left out: there is no picture called that now')
    return found


def silent(d, page, g, shape, out, pen):
    """The video to watch and read over, and the script to read from. -> its length in seconds."""
    pics = scenes(g['says'])
    for s in pics:
        s['pen'] = pen.get(s['name'], {})
        s['cues'] = [when(voiceover.spread(said, 0, 1), d.get('cues', {}).get((s['name'], b))) or 0 if a == b else 0 for a, b, said, *_ in s['rows']]
    script = f'{g["title"]}\n' + ''.join(f'\n[{g["titles"][s["name"]]}]\n' + ''.join(f'    >> Your turn: {said}\n' if turn else f'{said}\n' for _, _, said, *turn in s['rows']) for s in pics)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_name(out.name.replace(f'-{shape}-silent.mp4', '-script.txt')).write_text(script, encoding='utf-8')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        made = films(d, page, [(s, shape) for s in pics + end_card(d)], page.parent / 'kept' / out.stem)
        sheet([files[-1] for files, *_ in made], out.with_suffix('.jpg'))
        cover = out.with_name(out.name.replace('-silent.mp4', '-cover.jpg'))
        covers(page, [(cover_picture(d, pics), shape, cover)])
        print(f'The cover: {cover}')
        return save(made[:len(pics)], None, out, made[len(pics):])


def timed(says, words, length, cues=None):
    """The pictures, with when everything in them happens, from the words said: [[start, end, word, which line]].
    -> (scenes for film(), each with its first frame 'at', and the lines that were never said)."""
    starts, unsaid, lines = {}, [], []
    for start, _, _, k in words:
        starts.setdefault(k, max(0, start - voiceover.LEAD))
    first = {}
    for k, (name, a, b, said) in enumerate(says):
        if k in starts:
            lines.append([name, first.pop(name, a), b, said, k])
            continue
        unsaid.append(said)
        if lines and lines[-1][0] == name:
            lines[-1][2] = b                                   # its drawing comes with the line before
        else:
            first.setdefault(name, a)                          # or with the line after
    out = []
    for name, a, b, said, k in lines:
        if not out or out[-1]['name'] != name:
            out.append({'name': name, 'rows': [], 'lines': [], 'at': round(starts[k] * FPS) if out else 0})
        out[-1]['rows'].append([a, b, said])
        out[-1]['lines'].append(k)
    for s, end in zip(out, [s['at'] for s in out[1:]] + [math.ceil(length * FPS)]):
        zero = s['at'] / FPS
        s['frames'] = end - s['at']
        begins = [max(0, starts[k] - zero) for k in s['lines']]
        s['times'] = [list(t) for t in zip(begins, begins[1:] + [s['frames'] / FPS])]
        s['cues'] = [0] * len(s['lines'])
        for i, (k, (a, b, _), (t0, t1)) in enumerate(zip(s['lines'], s['rows'], s['times'])):
            at = when([w for w in words if w[3] == k], (cues or {}).get((s['name'], b))) if a == b else None
            if at is not None:
                s['cues'][i] = max(0, (at - voiceover.LEAD - zero - t0) / max(.1, t1 - t0))
        s['words'] = [[max(0, a - zero), b - zero, w] for a, b, w, k in words if k in s['lines']]
    return out, unsaid


def shorts(pics, wanted):
    """Which pictures go in each short: [[place in pics]]. wanted is --shorts, like "1,3-5", where the pictures are numbered as in the script."""
    if wanted:
        out = []
        for part in wanted.split(','):
            m = re.fullmatch(r'\s*(\d+)(?:-(\d+))?\s*', part)
            a, b = (int(m[1]), int(m[2] or m[1])) if m else (0, 0)
            if not 1 <= a <= b <= len(pics):
                raise ValueError(f'--shorts is like 1,3-5, with pictures from 1 to {len(pics)}. It cannot be "{part.strip()}"')
            out.append(list(range(a - 1, b)))
        return out
    out = [[]]
    for i in range(len(pics)):
        if out[-1] and sum(pics[k]['frames'] for k in out[-1]) >= SHORT * FPS:
            out.append([])
        out[-1].append(i)
    if len(out) > 1 and sum(pics[k]['frames'] for k in out[-1]) < SHORT * FPS:
        last = out.pop()
        out[-1] += last
    return out


def voiced(d, page, g, name, recording, wanted, pen):
    """Put a voice in: the long video, the shorts and their subtitles, saying what was made and what was cut."""
    lines = [s for s in g['says'] if len(s) == 4]             # what is said in the gaps belongs to the line before
    folder, song = page.parent / 'video', tune(d)
    folder.mkdir(parents=True, exist_ok=True)
    heard_file, key = folder / f'{name}-heard.json', hashlib.sha256(recording.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = pathlib.Path(tmp)
        samples, quiet = clean(recording, tmp)
        kept = json.loads(heard_file.read_text(encoding='utf-8')) if heard_file.is_file() else {}
        heard = kept['words'] if kept.get('recording') == key else voiceover.hear(recording)
        heard_file.write_text(f'{{"recording": "{key}", "words": [\n' + ',\n'.join(json.dumps(w, ensure_ascii=False) for w in heard) + '\n]}\n', encoding='utf-8')
        words, gone = voiceover.match([line[3] for line in lines], heard)
        if not words:
            raise ValueError(f'no words were heard in {recording}')
        keep = voiceover.cuts(heard, gone, quiet, len(samples) / voiceover.RATE)
        words = [[voiceover.moved(a, keep), voiceover.moved(b, keep), w, k] for a, b, w, k in words]
        before, samples = len(samples), voiceover.splice(samples, keep)
        pics, unsaid = timed(lines, words, len(samples) / voiceover.RATE, d.get('cues'))
        for s in pics:
            s['pen'] = pen.get(s['name'], {})
        split = shorts(pics, wanted)
        tall = sorted({i for one in split for i in one})
        last = end_card(d)
        made = films(d, page, [(s, 'wide') for s in pics] + [(pics[i], 'tall') for i in tall] + [(s, shape) for shape in SIZES for s in last], page.parent / 'kept' / f'{name}-voice')
        wide_end, tall_end = ([made[-2]], [made[-1]]) if last else ([], [])
        sheet([files[-1] for files, *_ in made[:len(pics)]], folder / f'{name}-long.jpg')
        secs = save(made[:len(pics)], samples, folder / f'{name}-long.mp4', wide_end, d, song)
        print(f'{folder / f"{name}-long.mp4"} ({secs:.0f} seconds)')
        for old in folder.glob(f'{name}-short-*'):
            old.unlink()
        wanted_covers = [(cover_picture(d, pics), 'wide', folder / f'{name}-long-cover.jpg')]
        (folder / f'{name}-long-post.txt').write_text(post_words(d, g, pics, folder / f'{name}-long.mp4', False), encoding='utf-8')
        for n, one in enumerate(split, 1):
            a, b = pics[one[0]]['at'], pics[one[-1]]['at'] + pics[one[-1]]['frames']
            part = voiceover.splice(samples, [(a / FPS, b / FPS)])
            out = folder / f'{name}-short-{n}.mp4'
            wanted_covers.append((pics[one[0]]['name'], 'tall', folder / f'{name}-short-{n}-cover.jpg'))
            (folder / f'{name}-short-{n}-post.txt').write_text(post_words(d, g, [pics[i] for i in one], out, True), encoding='utf-8')
            print(f'{out} ({save([made[len(pics) + tall.index(i)] for i in one], part, out, tall_end, d, song):.0f} seconds): ' + ', '.join(g['titles'][pics[i]['name']] for i in one))
        covers(page, wanted_covers)
        print('Beside each video: its cover, and post.txt with the words to paste.' + (f' Music: {song[0].stem}.' if song else ''))
        print(f'Cut {(before - len(samples)) / voiceover.RATE:.0f} seconds of silence and first tries.')
        for a, b in gone:
            print(f'  said again, so the first try went ({heard[a][0]:.1f}s): {" ".join(w[2] for w in heard[a:b])}')
        for line in unsaid:
            print(f'  never said: {line}')
        print(f'Every word heard is in {heard_file}. Put a wrong one right there and run this again.')


def watch(show):
    """A page that shows the picture being changed, each time the session is saved."""
    file = session_file(show)
    if not file:
        raise ValueError('--watch needs a session')
    folder = OUT / file.stem
    folder.mkdir(parents=True, exist_ok=True)
    page, note = folder / 'preview.html', folder / 'changed.js'
    seen, before, stamp, opened_ = None, {}, '', False
    print(f'Watching {file}. Save it to see the change. Ctrl+C stops.', flush=True)
    while True:
        now = file.stat().st_mtime_ns if file.is_file() else seen
        if now != seen:
            seen, changed, error = now, '', ''
            try:
                code = load(show)['code']
                changed = next((k for k, v in code.items() if before.get(k) != v), '') if before else ''
                stamp = str(now)
                page.write_text(live_page(show, stamp), encoding='utf-8', newline='\n')
                before = code
                print(f'{time.strftime("%H:%M:%S")} {changed or "ready"}', flush=True)
            except (ValueError, OSError) as e:
                error = str(e)
                print(f'{time.strftime("%H:%M:%S")} {error}', flush=True)
            note.write_text(f'changed({json.dumps({"stamp": stamp, "picture": changed, "error": error})});', encoding='utf-8')
            if not opened_ and page.is_file():
                opened_ = webbrowser.open(page.as_uri()) or True
        time.sleep(.3)


def write_page(show):
    d = load(show)
    page = OUT / d['id'] / 'live.html'
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(live_page(show), encoding='utf-8', newline='\n')
    return d, page


def index(out):
    """One page with every picture that has been drawn, and its steps."""
    body = ''
    for folder in sorted(p for p in out.iterdir() if re.match(r'\d\d-', p.name)):
        body += f'<h2>{html.escape(folder.name)}</h2>'
        for shape in SIZES:
            shots = sorted(folder.glob(f'{shape}-*.png'), key=lambda p: int(p.stem.split('-')[1]))
            body += '<p>' + ''.join(f'<a href="{folder.name}/{s.name}"><img src="{folder.name}/{s.name}" alt="{shape}, step {s.stem.split("-")[1]}" height="260"></a> '
                                    for s in shots) + '</p>'
    (out / 'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Visuals</title>'
                                    f'<style>body{{font:16px sans-serif;margin:24px}}</style>{body}', encoding='utf-8')


def main(args):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('name')
    ap.add_argument('which', nargs='*')
    for flag in ('--page', '--video', '--tall', '--watch', '--slides'):
        ap.add_argument(flag, action='store_true')
    ap.add_argument('--voice', type=pathlib.Path)
    ap.add_argument('--shorts')
    ap.add_argument('--pen', type=pathlib.Path)
    ap.add_argument('--doc', type=pathlib.Path)
    ap.add_argument('--private', type=pathlib.Path)
    a = ap.parse_intermixed_args(args)
    problems = []
    try:
        if a.voice and not a.voice.is_file():
            raise ValueError(f'there is no recording at {a.voice}')
        if a.watch:
            return watch(a.name)
        d, page = write_page(a.name)
        if a.voice or a.video or a.slides:
            pen = pen_marks(a.pen, d)
            if len(a.which) > 1:
                raise ValueError('one video at a time')
            g, name = group(d, a.which[0] if a.which else None)
            if a.slides:
                check(d, g, page, a.doc, a.private)
                slides(d, page, g, name)
            elif a.voice:
                voiced(d, page, g, name, a.voice, a.shorts, pen)
            else:
                check(d, g, page, a.doc, a.private)
                shape = 'tall' if a.tall else 'wide'
                out = page.parent / 'video' / f'{name}-{shape}-silent.mp4'
                print(f'{out} ({silent(d, page, g, shape, out, pen):.0f} seconds)\nThe script: {out.parent / f"{name}-script.txt"}')
            return 0
        unknown = [w for w in a.which if not any(n.startswith(w) for n in d['code'])]
        if unknown:
            raise ValueError(f'no picture starts with: {", ".join(unknown)}')
        if not a.page:
            made, problems = draw(page, [n for n in d['code'] if not a.which or any(n.startswith(w) for w in a.which)])
            index(page.parent)
            for name, shapes in made.items():
                print(f'{name}: ' + ', '.join(f'{s} {n} step{"s" * (n > 1)}' for s, n in shapes.items()))
            for p in problems:
                print('FAIL', p)
            print(f'Stills: {page.parent / "index.html"}')
        print(f'Present from: {page}')
    except (ValueError, OSError, RuntimeError, voiceover.VoiceError, cdp.CDPError) as e:
        sys.exit(f'error: {e}')
    except KeyboardInterrupt:
        return 0
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
