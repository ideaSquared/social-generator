"""Live drawing: pictures that draw themselves on as you talk, and the videos made from them. See docs/live.md.

    python live.py example                      # the page to present from, and a still of every step
    python live.py example --video              # 1. a silent video to watch, with the script under it
    python live.py example --voice me.m4a       # 2. your voice in it: a long video, the shorts, and subtitles

    --page          only the page. No Chrome needed
    --tall          with --video: tall in place of wide
    --doc gdd.md    with --video: the document it was written from. Any number in the session that is not in the document is listed
    --private w.txt with --video: words that must not appear, one a line. It stops if one does
    --shorts 1,3-5  with --voice: which pictures make each short. Without it, pictures are joined until each short is 15 seconds or more
    the-train 02    a show with several devlogs needs to know which one, for a video
    example 02 05   without --video or --voice: only the stills of these pictures

A session is a text file, live/sessions/<name>.md, or a path to one anywhere. A show is a folder in live/, for pictures drawn by hand in
code. Everything goes in out/live/<name>/. Set CHROME to its full path if it is not found. Videos need ffmpeg, and --voice needs
faster-whisper as well (see voiceover.py). Exits 1 if any words run off a picture or over each other.
"""
import argparse, array, base64, contextlib, hashlib, html, itertools, json, math, os, pathlib, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

import cdp, voiceover

ROOT = pathlib.Path(__file__).resolve().parent
KIT, OUT = ROOT / 'live', ROOT / 'out' / 'live'
SIZES = {'wide': (1920, 1080), 'tall': (1080, 1350)}
FPS = 30
PACE = 2.2           # words a second in a silent video
TURN = 20            # seconds a silent video waits at "Your turn"
SHORT = 15          # seconds: pictures are joined until a short is at least this long
HOLD = .6           # the last picture stays up this long after the last word
# The diagrams a session can use: the fewest and most parts, and whether it names its two sides (live/boards.js draws them).
KINDS = {'list': (1, 7, 0), 'steps': (2, 5, 0), 'loop': (2, 6, 0), 'compare': (2, 4, 0), 'stack': (2, 6, 0), 'graph': (1, 4, 1), 'grid': (4, 4, 1),
         'bars': (2, 6, 0), 'venn': (3, 4, 0)}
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


def session_file(name):
    """The text file of a session, from its name or a path to it, or None."""
    for p in (KIT / 'sessions' / f'{name}.md', pathlib.Path(name)):
        if p.suffix == '.md' and p.is_file():
            return p
    return None


def parse_session(text):
    """A session's text -> (title, foot, pictures). A picture is what board() in boards.js takes, with 'id' and 'says' as well.
    Raises ValueError, with the line it is about, when it cannot be drawn."""
    title, foot, out = None, '', []

    def stop(n, why):
        raise ValueError(f'line {n}: {why}')
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('<!--'):
            continue
        if line.startswith('## '):
            out.append({'headline': line[3:].strip(), 'kind': None, 'axes': [], 'parts': [], 'notes': [], 'says': [], 'turns': [], 'line': n})
        elif line.startswith('# '):
            title = line[2:].strip()
        elif line.lower().startswith('foot:'):
            foot = line[5:].strip()
        elif not out:
            stop(n, 'a picture starts with "## " and its headline')
        elif line[:2] == '? ':
            if not out[-1]['says']:
                stop(n, 'a "? " goes after something to draw')
            out[-1]['turns'].append([len(out[-1]['says']), line[2:].strip()])
        elif line[:2] in ('- ', '* '):
            board = out[-1]
            if not board['kind']:
                stop(n, f'say which diagram first: {", ".join(KINDS)}')
            shown, _, said = (x.strip() for x in line[2:].partition('|'))
            if not shown:
                stop(n, 'nothing to draw: write it as "- what is shown | what you say"')
            step = len(board['says']) + 1
            name, _, more = (x.strip() for x in shown.partition(' = '))
            if line[0] == '*':
                board['notes'].append({'words': shown, 'step': step})
            else:
                if board['kind'] == 'graph' and more not in CURVES:
                    stop(n, f'a line on a graph is "- Name = shape". Shapes: {", ".join(CURVES)}')
                if board['kind'] == 'bars' and not re.search(r'\d', more):
                    stop(n, 'a bar is "- Name = number"')
                board['parts'].append({'name': name, 'more': more, 'step': step})
            board['says'].append(said or (shown if line[0] == '*' else name))
        else:
            kind, _, axes = (x.strip() for x in line.partition(':'))
            if kind not in KINDS:
                stop(n, f'there is no diagram called "{kind}". Use one of: {", ".join(KINDS)}')
            if out[-1]['kind']:
                stop(n, 'one diagram a picture. Start a new one with "## "')
            out[-1].update(kind=kind, axes=[x.strip() for x in axes.split('>')] if axes else [])
            if len(out[-1]['axes']) != 2 * KINDS[kind][2]:
                stop(n, f'write it as "{kind}: along the bottom > up the side"' if KINDS[kind][2] else f'"{kind}" goes on a line of its own')
    if not title:
        raise ValueError('line 1: start with "# " and the name of the session')
    if not out:
        raise ValueError('there are no pictures. Each starts with "## " and its headline')
    for i, b in enumerate(out, 1):
        least, most, _ = KINDS.get(b['kind'], (1, 0, 0))
        if not least <= len(b['parts']) <= most:
            stop(b['line'], f'"{b["headline"]}" needs {least} to {most} "- " lines, and has {len(b["parts"])}' if b['kind'] else f'"{b["headline"]}" has no diagram')
        b['id'] = f'{i:02d}-' + (re.sub(r'[^a-z0-9]+', '-', b['headline'].lower()).strip('-')[:40].strip('-') or 'picture')
    return title, foot, out


def load(show):
    """A show or a session -> its data: name, foot, facts, notes, the code of each picture, and the groups they come in.
    A group is one video: its title, its pictures, and what is said: [picture, first step, last step, words]. A gap for Alex to talk
    off the script has no steps, its question for words, and 'turn' on the end."""
    path = session_file(show)
    if path:
        title, foot, boards = parse_session(path.read_text(encoding='utf-8'))
        notes, code, says = {}, {}, []
        for b in boards:
            for k, note in enumerate(b['notes']):
                note['key'] = f'{b["id"]}.{k}'
                notes[note['key']] = note.pop('words')
            code[b['id']] = 'board(' + json.dumps({k: b[k] for k in ('headline', 'kind', 'axes', 'parts', 'notes')}, ensure_ascii=False) + ');'
            for i, s in enumerate(b['says'], 1):
                says += [[b['id'], i, i, s]] + [[b['id'], i + 1, i, ask, 'turn'] for at, ask in b['turns'] if at == i]
        return {'id': path.stem, 'name': title, 'foot': foot, 'facts': {}, 'notes': notes, 'code': code,
                'groups': [{'title': title, 'visuals': list(code), 'titles': {b['id']: b['headline'] for b in boards}, 'says': says}]}
    if show not in shows():
        raise ValueError(f'there is no session or show called "{show}". There are: {", ".join(shows() + sessions())}')
    about = json.loads(read(f'{show}/show.json'))
    return {'id': show, 'name': about['name'], 'foot': about['foot'], 'facts': json.loads(read(f'{show}/facts.json')),
            'notes': json.loads(read(f'{show}/notes.json')), 'code': {p.stem: p.read_text(encoding='utf-8') for p in pictures(show)}, 'groups': groups(show)}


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


def live_page(show):
    """Every picture, the fonts and the presenting controls in one file that opens on its own."""
    d = load(show)
    css = re.sub(r'url\((fonts/[^)]+)\)',
                 lambda m: 'url(data:font/woff2;base64,' + base64.b64encode((KIT / m[1]).read_bytes()).decode() + ')', read('kit.css'))
    about = {k: d[k] for k in ('id', 'name', 'foot')}
    data = ''.join(f'const {k} = {json.dumps(v, ensure_ascii=False)};\n'.replace('</', '<\\/') for k, v in
                   (('SHOW', about), ('FACTS', d['facts']), ('NOTES', d['notes']), ('GROUPS', d['groups'])))
    code = ''.join(f'VISUALS[{json.dumps(k)}] = () => {{\n{v}\n}};\n'.replace('</script', '<\\/script') for k, v in d['code'].items())
    page = read('live.html')
    for mark, text in (('/*NAME*/', html.escape(d['name'])), ('/*KIT*/', css), ('/*DATA*/', data),
                       ('/*SCRIPTS*/', read('kit.js') + read('boards.js') + code + read('live.js'))):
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
    return '\n'.join([g['title'], d['foot'], *(s[3] for s in g['says']), *d['notes'].values(), *re.findall(r'"(?:headline|name|more)": "((?:[^"\\]|\\.)*)"', code)])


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
    print(f'{len(g["visuals"])} pictures, {sum(len(s[3].split()) for s in said)} words, {len(g["says"]) - len(said)} gaps for you to talk')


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
def film(page, scene, shape, folder):
    """Photograph one picture frame by frame. scene: {'name', 'rows': [[first step, last step, words said]]} to go at reading pace, and for
    a voice also 'times' (when each row is said), 'words' (when each word is) and 'frames'. -> (a file for each frame, its subtitles)."""
    w, h = SIZES[shape]
    high = 1920 if shape == 'tall' else h                    # a tall video is taller than the picture
    files, last = [], None
    with opened(page) as (tab, js):
        tab.call('Emulation.setDeviceMetricsOverride', cdp.metrics(w, high, 1, False))
        js(read('film.js') + f';frame({json.dumps(shape)});build({json.dumps(scene["name"])}, {json.dumps(shape)})')
        rows = [[a, b, TURN if turn else len(said.split()) / PACE + .7, *t] for (a, b, said, *turn), t in zip(scene['rows'], scene.get('times') or [[]] * len(scene['rows']))]
        plan = js(f'paced({json.dumps(rows)})')
        words = scene.get('words') or [x for (_, _, said, *turn), t in zip(scene['rows'], plan['times']) if not turn for x in voiceover.spread(said, *t)]
        n = scene.get('frames') or math.ceil(plan['length'] * FPS)
        subs = [[a, min(b, n / FPS), text] for a, b, text in voiceover.subtitles(words, shape == 'wide')]
        subs += [[*t, f'Your turn: {ask}'] for (_, _, ask, *turn), t in zip(scene['rows'], plan['times']) if turn]
        js(f'cue({json.dumps(plan["events"])}, {json.dumps(subs)})')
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
    return files, subs


def films(page, wanted, folder):
    """Film several pictures with a few Chromes at once. wanted: [(scene, shape)]."""
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1, len(wanted))) as pool:
        return list(pool.map(lambda w: film(page, *w, folder), wanted))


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


def save(made, samples, out):
    """Write the pictures already filmed, one after the other, as an mp4 with its subtitles beside it. -> its length in seconds."""
    files = [f for one, _ in made for f in one]
    if samples is not None:
        files += [files[-1]] * round(HOLD * FPS)
    out.parent.mkdir(parents=True, exist_ok=True)
    subs, at = [], 0
    for one, some in made:
        subs += [[a + at, b + at, text] for a, b, text in some]
        at += len(one) / FPS
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # Each picture is read once and held, not read again for every frame it is up: most of a long video is held.
        held = pathlib.Path(tmp) / 'frames.txt'
        held.write_text(''.join(f"file '{f.as_posix()}'\noption framerate {FPS}\nduration {len(list(same)) / FPS:.6f}\n" for f, same in itertools.groupby(files)), encoding='utf-8')
        args = ['-f', 'concat', '-safe', '0', '-i', held]
        if samples is not None:
            raw = pathlib.Path(tmp) / 'voice.raw'
            raw.write_bytes(samples.tobytes())
            args += ['-f', 's16le', '-ar', voiceover.RATE, '-ac', 1, '-i', raw, '-af', f'apad=whole_dur={len(files) / FPS:.4f}',
                     '-c:a', 'aac', '-b:a', '192k']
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


def silent(page, g, shape, out):
    """The video to watch and read over, and the script to read from. -> its length in seconds."""
    pics = scenes(g['says'])
    script = f'{g["title"]}\n' + ''.join(f'\n[{g["titles"][s["name"]]}]\n' + ''.join(f'    >> Your turn: {said}\n' if turn else f'{said}\n' for _, _, said, *turn in s['rows']) for s in pics)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_name(out.name.replace(f'-{shape}-silent.mp4', '-script.txt')).write_text(script, encoding='utf-8')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        made = films(page, [(s, shape) for s in pics], pathlib.Path(tmp))
        sheet([files[-1] for files, _ in made], out.with_suffix('.jpg'))
        return save(made, None, out)


def timed(says, words, length):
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


def voiced(page, g, name, recording, wanted):
    """Put a voice in: the long video, the shorts and their subtitles, saying what was made and what was cut."""
    lines = [s for s in g['says'] if len(s) == 4]             # what is said in the gaps belongs to the line before
    folder = page.parent / 'video'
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
        pics, unsaid = timed(lines, words, len(samples) / voiceover.RATE)
        split = shorts(pics, wanted)
        tall = sorted({i for one in split for i in one})
        made = films(page, [(s, 'wide') for s in pics] + [(pics[i], 'tall') for i in tall], tmp)
        sheet([files[-1] for files, _ in made[:len(pics)]], folder / f'{name}-long.jpg')
        secs = save(made[:len(pics)], samples, folder / f'{name}-long.mp4')
        print(f'{folder / f"{name}-long.mp4"} ({secs:.0f} seconds)')
        for old in folder.glob(f'{name}-short-*'):
            old.unlink()
        for n, one in enumerate(split, 1):
            a, b = pics[one[0]]['at'], pics[one[-1]]['at'] + pics[one[-1]]['frames']
            part = voiceover.splice(samples, [(a / FPS, b / FPS)])
            out = folder / f'{name}-short-{n}.mp4'
            print(f'{out} ({save([made[len(pics) + tall.index(i)] for i in one], part, out):.0f} seconds): ' + ', '.join(g['titles'][pics[i]['name']] for i in one))
        print(f'Cut {(before - len(samples)) / voiceover.RATE:.0f} seconds of silence and first tries.')
        for a, b in gone:
            print(f'  said again, so the first try went ({heard[a][0]:.1f}s): {" ".join(w[2] for w in heard[a:b])}')
        for line in unsaid:
            print(f'  never said: {line}')
        print(f'Every word heard is in {heard_file}. Put a wrong one right there and run this again.')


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
    for flag in ('--page', '--video', '--tall'):
        ap.add_argument(flag, action='store_true')
    ap.add_argument('--voice', type=pathlib.Path)
    ap.add_argument('--shorts')
    ap.add_argument('--doc', type=pathlib.Path)
    ap.add_argument('--private', type=pathlib.Path)
    a = ap.parse_intermixed_args(args)
    problems = []
    try:
        if a.voice and not a.voice.is_file():
            raise ValueError(f'there is no recording at {a.voice}')
        d, page = write_page(a.name)
        if a.voice or a.video:
            if len(a.which) > 1:
                raise ValueError('one video at a time')
            g, name = group(d, a.which[0] if a.which else None)
            if a.voice:
                voiced(page, g, name, a.voice, a.shorts)
            else:
                check(d, g, page, a.doc, a.private)
                shape = 'tall' if a.tall else 'wide'
                out = page.parent / 'video' / f'{name}-{shape}-silent.mp4'
                print(f'{out} ({silent(page, g, shape, out):.0f} seconds)\nThe script: {out.parent / f"{name}-script.txt"}')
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
    except (ValueError, OSError, RuntimeError, voiceover.VoiceError) as e:
        sys.exit(f'error: {e}')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
