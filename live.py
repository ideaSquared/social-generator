"""Build a live drawing page: pictures that draw themselves on as you talk, with a pen to draw over them.

    python live.py the-train               # the page, and a still of every step
    python live.py the-train 02 05         # the page, and the stills of just these pictures
    python live.py the-train --page        # only the page. No Chrome needed

out/live/<show>/live.html                         open this in a browser to present
out/live/<show>/<picture>/wide-1.png, tall-1.png  one still per step (1920x1080 and 1080x1350)
out/live/<show>/index.html                        every still on one page, to look through

A show is a folder in live/. See docs/live.md. Set CHROME to its full path if it is not found.
Exits 1 if any words run off a picture or over each other.
"""
import base64, html, json, os, pathlib, re, shutil, subprocess, sys, tempfile

import cdp

ROOT = pathlib.Path(__file__).resolve().parent
KIT, OUT = ROOT / 'live', ROOT / 'out' / 'live'
SIZES = {'wide': (1920, 1080), 'tall': (1080, 1350)}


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


def groups(show):
    """The pictures in devlog order: each devlog's title, and the pictures it uses."""
    out = []
    for p in sorted((KIT / show / 'devlogs').glob('[0-9][0-9]-*.md')):
        md = p.read_text(encoding='utf-8')
        stems = re.findall(r'`([\w-]+)`', re.search(r'^\*\*Pictures:\*\* (.+)', md, re.M).group(1))
        out.append({'title': re.search(r'^# \d+: (.+)', md).group(1), 'visuals': stems,
                    'titles': {v: v[3:].replace('-', ' ').capitalize() for v in stems}})
    return out


def live_page(show):
    """Every picture, the fonts and the presenting controls in one file that opens on its own."""
    about = json.loads(read(f'{show}/show.json'))
    css = re.sub(r'url\((fonts/[^)]+)\)',
                 lambda m: 'url(data:font/woff2;base64,' + base64.b64encode((KIT / m[1]).read_bytes()).decode() + ')', read('kit.css'))
    data = ''.join(f'const {k} = {json.dumps(v, ensure_ascii=False)};\n' for k, v in
                   (('SHOW', about), ('FACTS', json.loads(read(f'{show}/facts.json'))),
                    ('NOTES', json.loads(read(f'{show}/notes.json'))), ('GROUPS', groups(show))))
    visuals = ''.join(f'VISUALS[{json.dumps(p.stem)}] = () => {{\n{p.read_text(encoding="utf-8")}\n}};\n' for p in pictures(show))
    page = read('live.html')
    for mark, text in (('/*NAME*/', html.escape(about['name'])), ('/*KIT*/', css), ('/*DATA*/', data), ('/*SCRIPTS*/', read('kit.js') + visuals + read('live.js'))):
        page = page.replace(mark, text)
    return page


def draw(page, paths, chrome):
    problems, made = [], {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        proc = subprocess.Popen(cdp.launch_args(chrome, os.path.join(tmp, 'profile')),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
            for path in paths:
                folder = page.parent / path.stem
                shutil.rmtree(folder, ignore_errors=True)
                folder.mkdir(parents=True)
                for shape, (w, h) in SIZES.items():
                    tab.call('Emulation.setDeviceMetricsOverride', cdp.metrics(w, h, 1, False))
                    js(f'build({json.dumps(path.stem)}, {json.dumps(shape)})')
                    n = js('steps()')
                    for i in range(1, n + 1):
                        js(f'show({i}); new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))')
                        shot = tab.call('Page.captureScreenshot', {'format': 'png'}, timeout=120)
                        (folder / f'{shape}-{i}.png').write_bytes(base64.b64decode(shot['data']))
                    problems += [f'{path.stem} {shape}: {f}' for f in js('faults()')]
                    made.setdefault(path.stem, {})[shape] = n
        finally:
            cdp._shut_down(proc, ws)
    return made, problems


def index(out):
    """One page with every picture that has been drawn, and its steps."""
    body = ''
    for folder in sorted(p for p in out.iterdir() if p.is_dir()):
        body += f'<h2>{html.escape(folder.name)}</h2>'
        for shape in SIZES:
            shots = sorted(folder.glob(f'{shape}-*.png'), key=lambda p: int(p.stem.split('-')[1]))
            body += '<p>' + ''.join(f'<a href="{folder.name}/{s.name}"><img src="{folder.name}/{s.name}" alt="{shape}, step {s.stem.split("-")[1]}" height="260"></a> '
                                    for s in shots) + '</p>'
    (out / 'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Visuals</title>'
                                    f'<style>body{{font:16px sans-serif;margin:24px}}</style>{body}', encoding='utf-8')


def main(args):
    page_only = '--page' in args
    args = [a for a in args if a != '--page']
    if not args or args[0] not in shows():
        sys.exit(f'Say which show: {", ".join(shows())}')
    show, wanted = args[0], args[1:]
    unknown = [w for w in wanted if not any(p.stem.startswith(w) for p in pictures(show))]
    if unknown:
        sys.exit(f'No picture starts with: {", ".join(unknown)}')
    page = OUT / show / 'live.html'
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(live_page(show), encoding='utf-8', newline='\n')
    problems = []
    if not page_only:
        made, problems = draw(page, [p for p in pictures(show) if not wanted or any(p.stem.startswith(w) for w in wanted)], find_chrome())
        index(page.parent)
        for name, shapes in made.items():
            print(f'{name}: ' + ', '.join(f'{s} {n} step{"s" * (n > 1)}' for s, n in shapes.items()))
        for p in problems:
            print('FAIL', p)
        print(f'Stills: {page.parent / "index.html"}')
    print(f'Present from: {page}')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
