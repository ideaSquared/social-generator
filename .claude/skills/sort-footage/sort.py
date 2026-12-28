"""Sort a raw recording into clips worth keeping, without losing any quality.
    sort.py tracks <recording>              how busy each sound track is, to find the mic when the tracks have no names
    sort.py used <recording>                the seconds that filed edits take from it
    sort.py cut <recording> <picks.txt> <folder>
        a file for each pick, and clips.md and clips.json beside them. picks.txt, a line each: SHORT 5541-5640 hey boys | what happens, and what it still needs
    sort.py check <folder> [2/4]            plays every clip to the end, or the second quarter of them. Run it through the render queue
Nothing here deletes a recording."""
import json, re, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gaming-short'))
from common import REPO, load, run, save

KINDS = dict(SHORT='A Short on its own', MAYBE='A Short, if what it needs can be done', GROUP='Goes with others, in a grouped Short or a long video', LONG='Carries part of a long video', POSTED='Has been a video already')

def probe(f, *what): return json.loads(run('ffprobe', '-v', 'error', *what, '-of', 'json', f, capture_output=True, text=True, encoding='utf-8').stdout)
def seconds(f): return float(probe(f, '-show_entries', 'format=duration')['format']['duration'])
def voices(f): return len(probe(f, '-select_streams', 'a', '-show_entries', 'stream=index')['streams'])
def clock(s): return f'{int(s) // 60}m{int(s) % 60:02d}s'

def tracks(rec):
    d = seconds(rec); print('track  busy  level')
    for t in range(voices(rec)):
        a = np.concatenate([np.frombuffer(run('ffmpeg', '-nostdin', '-v', 'error', '-ss', d * k, '-t', 40, '-i', rec, '-map', f'0:a:{t}', '-ac', 1, '-ar', 8000, '-f', 'f32le', '-', capture_output=True).stdout, np.float32) for k in (.2, .4, .6, .8)])
        loud = np.sqrt((a[:len(a) // 4000 * 4000].reshape(-1, 4000) ** 2).mean(1)) if len(a) >= 4000 else np.zeros(1)
        print(f'{t + 1:5}  {100 * (loud > .003).mean():3.0f}%  {20 * np.log10(max(1e-6, np.sqrt((loud ** 2).mean()))):4.0f} dB')

def taken(edit):
    """[(from, until)] of the recording in one edit.json. A cut without a length lasts as long as its words: 9 seconds is more than any so far"""
    out = []
    for b in edit['beats']:
        if 'play' in b: out.append(tuple(b['play'][:2]))
        out += [(c[0], c[0] + ((c[1] if len(c) > 1 else None) or 9)) for c in b.get('cuts', []) if not isinstance(c[0], str)]
        for s in b.get('say', []):
            if (m := re.match(r'(\S+) ([\d.]+)(?:-([\d.]+))?(?= |$)', s)) and m[1] != 'vo': out.append((float(m[2]), float(m[3] or float(m[2]) + 5)))
    return out

def used(rec, out=REPO / 'out'):
    """{name of the video: [(from, until)]}. By file name, because a recording moves when its video is filed"""
    E = {f.parent.name: load(f) for f in sorted(Path(out).rglob('edit.json'))}
    return {n: sorted(taken(e)) for n, e in E.items() if Path(e.get('recording', '')).name == Path(rec).name}

def picks(text):
    out = []
    for l in text.splitlines():
        if not l.strip() or l.startswith('#'): continue
        m = re.match(r'(\w+) ([\d.]+)-([\d.]+) ([^|]+?)\s*(?:\|\s*(.*))?$', l)
        if not m or m[1] not in KINDS or float(m[3]) <= float(m[2]): raise SystemExit(f'Not a pick: {l}\nWrite: {"|".join(KINDS)} 5541-5640 a title | what happens')
        out.append(dict(kind=m[1], start=float(m[2]), end=float(m[3]), title=re.sub(r'[<>:"/\\?*]', '', m[4]), why=(m[5] or '').replace('|', '/')))
    return sorted(out, key=lambda p: p['start'])

def lost(P, U):
    """What filed videos use and no clip has: [(video, from, until)]"""
    out = []
    for name, spans in U.items():
        for a, b in spans:
            at = a
            for p in P:
                if p['start'] <= at < p['end']: at = p['end']
            if at < b: out.append((name, at, b))
    return out

def table(rec, P):
    head = f'# {Path(rec).name}\n\n"Starts" is the second of the full recording at which the file begins: the transcript and old edits count from there.\n'
    return head + ''.join(f'\n## {k}: {v}\n\n| File | Length | Starts | What happens, and what it needs | Used in |\n|---|---|---|---|---|\n' + ''.join(
        f'| {p["file"]} | {p["length"]:.0f} s | {p["starts"]:.1f} | {p["why"]} | {", ".join(p["in"])} |\n' for p in P if p['kind'] == k) for k, v in KINDS.items() if any(p['kind'] == k for p in P))

def cut(rec, text, folder):
    rec, folder = Path(rec), Path(folder); P = picks(Path(text).read_text(encoding='utf-8')); U = used(rec); d = seconds(rec); folder.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(P, 1):
        p['end'] = min(p['end'], d); f = folder / f'{p["kind"]} {i:02d} {p["title"]} (from {clock(p["start"])}){rec.suffix}'; p['file'] = f.name
        if not f.exists():                                           # copied, not encoded: it starts at the key frame before
            run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', p['start'], '-i', rec, '-t', p['end'] - p['start'], '-map', '0:v', '-map', '0:a', '-c', 'copy', f.with_name('part' + rec.suffix)); f.with_name('part' + rec.suffix).replace(f)
        p['length'] = seconds(f); p['starts'] = min(p['start'], float(probe(rec, '-select_streams', 'v', '-read_intervals', f'{p["start"]}%+#1', '-show_entries', 'packet=pts_time')['packets'][0]['pts_time']))
        p['in'] = [n for n, s in U.items() if any(a < p['end'] and b > p['start'] for a, b in s)]
    save(folder / 'clips.json', dict(recording=rec.as_posix(), tracks=voices(rec), clips=P), indent=1); (folder / 'clips.md').write_text(table(rec, P), encoding='utf-8')
    print(f'{len(P)} clips, {sum(p["length"] for p in P) / 60:.0f} of {d / 60:.0f} minutes, {sum((folder / p["file"]).stat().st_size for p in P) / 1e9:.1f} of {rec.stat().st_size / 1e9:.1f} GB')
    for f in sorted({f.name for f in folder.glob('*' + rec.suffix)} - {p['file'] for p in P}): print(f'NOTE: {f} is not in the picks any more')
    for n, a, b in lost(P, {n: [(a, min(b, d)) for a, b in s] for n, s in U.items()}): print(f'WRONG: {n} uses {a:.1f}-{b:.1f}, and no clip has it')

def check(folder, part='1/1'):
    folder = Path(folder); J = load(folder / 'clips.json'); k, n = map(int, part.split('/')); bad = 0
    for p in J['clips'][k - 1::n]:
        f = folder / p['file']; wrong = [] if f.exists() else ['it is missing']
        if not wrong:
            r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(f), '-map', '0', '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='replace')
            if r.returncode or r.stderr.strip(): wrong.append('it does not play: ' + r.stderr.strip()[:200])
            if voices(f) != J['tracks']: wrong.append(f'{voices(f)} sound tracks, not {J["tracks"]}')
            if seconds(f) < p['end'] - p['start'] - .5: wrong.append(f'{seconds(f):.0f} s, too short')
        print('WRONG' if wrong else 'OK', p['file'], *wrong, flush=True); bad += bool(wrong)
    return bad

if __name__ == '__main__':
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    what, *a = sys.argv[1:]
    if what == 'used':
        for n, s in used(*a).items(): print(n, ' '.join(f'{x:.1f}-{y:.1f}' for x, y in s))
    else: sys.exit(dict(tracks=tracks, cut=cut, check=check)[what](*a))
