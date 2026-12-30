"""Sort a raw recording into clips worth keeping, without losing any quality.
    sort.py tracks <recording>              how busy each sound track is, to find the mic when the tracks have no names
    sort.py used <recording>                the seconds that filed edits take from it
    sort.py cut <recording> <picks.txt> <folder>
        a file for each pick, and clips.md and clips.json beside them. A pick that changed is cut again. picks.txt, a line each: SHORT 5541-5640 hey boys | what happens, and what it still needs
    sort.py check <folder> [2/4]            plays every clip to the end, or the second quarter of them, and looks whether it has all of its pick. Run it through the render queue
Nothing here deletes a recording."""
import json, math, re, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gaming-short'))
import build
from common import REPO, cast, load, run, save

KINDS = dict(SHORT='A Short on its own', MAYBE='A Short, if what it needs can be done', GROUP='Goes with others, in a grouped Short or a long video', LONG='Carries part of a long video', POSTED='Has been a video already')

def probe(f, *what): return json.loads(run('ffprobe', '-v', 'error', *what, '-of', 'json', f, capture_output=True, text=True, encoding='utf-8').stdout)
def seconds(f): return float(probe(f, '-show_entries', 'format=duration')['format']['duration'])
def zero(f): return float(probe(f, '-show_entries', 'format=start_time')['format'].get('start_time') or 0)      # ffmpeg counts the seconds of a file from here
def voices(f): return len(probe(f, '-select_streams', 'a', '-show_entries', 'stream=index')['streams'])
def clock(s): return f'{int(s) // 60}m{int(s) % 60:02d}s'

def packets(f, *what): return [p for p in probe(f, '-show_data_hash', 'md5', *what, '-show_entries', 'packet=codec_type,pts_time,duration_time,flags,data_hash').get('packets', []) if 'pts_time' in p]

def back(z, at): return f'{z + at:.3f}' if at > 0 else ''      # from the first packet, without a search, when there is nothing before

def last(f):
    """The second at which what is really in the file ends. The length that a file gives can be more than it has"""
    z = zero(f); return max((float(p['pts_time']) + float(p.get('duration_time') or 0) - z for p in packets(f, '-read_intervals', back(z, seconds(f) - 5) + '%+99')), default=0)      # with an end: without one, ffprobe 9.1 now and then gives no packets, and no error

def begins(rec, f, near):
    """[second of the recording that is second 0 of the file], by looking up the file's first packets in the recording around `near`. An .mkv begins at a key frame before the
    pick, and not always the last one. An .mp4 has that too, but is played from the pick. [] when they are not there, and more than one when every place looks the same"""
    zr, zf = zero(rec), zero(f); there = {}
    for p in packets(rec, '-read_intervals', back(zr, near - 20) + f'%{zr + near + 3:.3f}'): there.setdefault(p['data_hash'], []).append(float(p['pts_time']) - zr)
    mine = [(p['data_hash'], float(p['pts_time']) - zf, p) for p in packets(f, '-read_intervals', '%+2')]; first = next(((h, t) for h, t, p in mine if p['codec_type'] == 'video' and 'K' in p['flags']), None)
    if not first: return []
    fit = {a - first[1]: sum(any(abs(x - t - a + first[1]) < .05 for x in there.get(h, [])) for h, t, _ in mine) for a in there.get(first[0], [])}
    return sorted(b for b, n in fit.items() if n == max(fit.values()))

def misses(B, f, p):
    """What the file does not have of its pick. B = where it begins. A frame or two is not a miss"""
    if not B: return ['cannot tell where in the recording it begins']
    end = B[0] + last(f)
    return [f'it begins at {B[-1]:.1f}, and the pick at {p["start"]:.1f}'] * (B[-1] > p['start'] + .25) + [f'it ends at {end:.1f}, and the pick at {p["end"]:.1f}'] * (end < p['end'] - .25)

def tracks(rec):
    d = seconds(rec); print('track  busy  level')
    for t in range(voices(rec)):
        a = np.concatenate([np.frombuffer(run('ffmpeg', '-nostdin', '-v', 'error', '-ss', d * k, '-t', 40, '-i', rec, '-map', f'0:a:{t}', '-ac', 1, '-ar', 8000, '-f', 'f32le', '-', capture_output=True).stdout, np.float32) for k in (.2, .4, .6, .8)])
        loud = np.sqrt((a[:len(a) // 4000 * 4000].reshape(-1, 4000) ** 2).mean(1)) if len(a) >= 4000 else np.zeros(1)
        print(f'{t + 1:5}  {100 * (loud > .003).mean():3.0f}%  {20 * np.log10(max(1e-6, np.sqrt((loud ** 2).mean()))):4.0f} dB')

def taken(edit, folder='.'):
    """[(from, until)] of the recording in the edit.json of this folder. Until infinity: it cannot be known, because the words or the narration that the edit was made with are gone.
    build.py finds the words, so that they are the ones that are in the video"""
    out, people, voice, words = [], cast(), [], {}; E = {**edit, 'recording': None}
    for t in ('mic', 'comms'):
        if (f := Path(edit.get('work') or '.') / f'{t}.words.json').exists(): words[t] = [w for s in load(f) for w in s['words']]
    V = [Path(folder) / v / 'voice.json' for v in edit.get('voice', [])]
    if all(f.exists() for f in V): voice = [{**l, 'file': ''} for f in V for l in load(f)]
    def said(l):                                                     # (from, until) of a line, in the recording or in the narration
        try: return build.timeline({**E, 'beats': [dict(say=[l], cuts=[])]}, voice, words, people)[0].talk[0][2:4]
        except (SystemExit, LookupError, AssertionError): pass
        who, when = l.split(' ', 2)[:2]; s, _, e = when.partition('-')
        return (0, math.inf) if who == 'vo' else (float(s), float(e)) if e else (max(0, float(s) - 15), math.inf)        # the words can be 15 seconds away: see find in build.py
    for b in edit['beats']:
        if 'play' in b: out.append(tuple(b['play'][:2])); long = b['play'][1] - b['play'][0]
        else:
            L = [said(l) for l in b.get('say', [])]; out += [x for l, x in zip(b.get('say', []), L) if not l.startswith('vo ')]
            long = b.get('before', 0) + sum(e - s + .06 for s, e in L) + b.get('after', 0)           # as long as timeline in build.py makes it
        ever = 10 ** 9; out += [(at, at + n / build.FPS if n < ever / 2 else math.inf) for src, at, n, _ in build.pictures(b.get('cuts') or [], build.frames(long) if long < math.inf else ever, E) if src is None]
    if c := edit.get('cover'): out.append((c['at'], c['at'] + .1))
    return out

def used(rec, out=REPO / 'out'):
    """{name of the video: [(from, until)]}. By file name, because a recording moves when its video is filed"""
    E = {f.parent.name: (load(f), f.parent) for f in sorted(Path(out).rglob('edit.json'))}
    return {n: sorted(taken(e, d)) for n, (e, d) in E.items() if Path(e.get('recording', '')).name == Path(rec).name}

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
    rec, folder = Path(rec), Path(folder); P = picks(Path(text).read_text(encoding='utf-8')); U = used(rec); d = seconds(rec); folder.mkdir(parents=True, exist_ok=True); part = folder / ('part' + rec.suffix)
    old = load(folder / 'clips.json') if (folder / 'clips.json').exists() else {}; was = {c['file']: (c['start'], c['end']) for c in old.get('clips', []) if Path(old['recording']).name == rec.name}
    for i, p in enumerate(P, 1):
        p['end'] = min(p['end'], d); f = folder / f'{p["kind"]} {i:02d} {p["title"]} (from {clock(p["start"])}){rec.suffix}'; p['file'] = f.name
        B = begins(rec, f, p['start']) if f.exists() and was.get(f.name) == (p['start'], p['end']) else []
        if not B or misses(B, f, p):                                 # new, or its pick is not what it was. Copied, not encoded: it starts at a key frame before
            run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', p['start'], '-i', rec, '-t', p['end'] - p['start'], '-map', '0:v', '-map', '0:a', '-c', 'copy', part); B = begins(rec, part, p['start'])[-1:]
            if m := misses(B, part, p): raise SystemExit(f'WRONG: {f.name} cannot be cut: {", ".join(m)}. Nothing was replaced: the copy is {part.name}')
            if f.exists(): print(f'AGAIN: {f.name} is cut again, for {p["start"]:.1f}-{p["end"]:.1f}')
            part.replace(f)
        p['length'] = seconds(f); p['starts'] = round(B[-1], 3)
        p['in'] = [n for n, s in U.items() if any(a < p['end'] and b > p['start'] for a, b in s)]
    save(folder / 'clips.json', dict(recording=rec.as_posix(), tracks=voices(rec), measured=True, clips=P), indent=1); (folder / 'clips.md').write_text(table(rec, P), encoding='utf-8')
    print(f'{len(P)} clips, {sum(p["length"] for p in P) / 60:.0f} of {d / 60:.0f} minutes, {sum((folder / p["file"]).stat().st_size for p in P) / 1e9:.1f} of {rec.stat().st_size / 1e9:.1f} GB')
    for f in sorted({f.name for f in folder.glob('*' + rec.suffix)} - {p['file'] for p in P}): print(f'NOTE: {f} is not in the picks any more')
    for n, a, b in lost(P, {n: [(a, min(b, d) if b < math.inf else b) for a, b in s] for n, s in U.items()}):
        print(f'WRONG: {n} uses {a:.1f}-{b:.1f}, and no clip has it' if b < math.inf else f'WRONG: {n} uses something from {a:.1f} on, and it cannot tell until when: the words (`work`) or the narration (`voice`) of its edit.json are not there any more. Look at the video')

def check(folder, part='1/1'):
    folder = Path(folder); J = load(folder / 'clips.json'); rec = Path(J['recording']); k, n = map(int, part.split('/')); bad = 0
    for p in J['clips'][k - 1::n]:
        f = folder / p['file']; wrong = [] if f.exists() else ['it is missing']
        if not wrong:
            r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(f), '-map', '0', '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='replace')
            if r.returncode or r.stderr.strip(): wrong.append('it does not play: ' + r.stderr.strip()[:200])
            if voices(f) != J['tracks']: wrong.append(f'{voices(f)} sound tracks, not {J["tracks"]}')
            B = begins(rec, f, p['start']) if rec.exists() else [p['starts']] if J.get('measured') else []         # an older clips.json has its picks, not what is in the files
            wrong += misses(B, f, p) if B or rec.exists() else [f'cannot tell whether it has all of its pick: the list is of an older version and the recording is not at {rec}. Run cut again']
        print('WRONG' if wrong else 'OK', p['file'], *wrong, flush=True); bad += bool(wrong)
    return bad

if __name__ == '__main__':
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    what, *a = sys.argv[1:]
    if what == 'used':
        for n, s in used(*a).items(): print(n, ' '.join(f'{x:.1f}-{y:.1f}' for x, y in s))
    else: sys.exit(dict(tracks=tracks, cut=cut, check=check)[what](*a))
