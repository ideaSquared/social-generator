"""done.py <folder of the edit> [day it goes live, 2026-01-31]: once the owner has posted or scheduled it. Files the video, its edit and its voice in out/archive/sent/<name>/, deletes the
rendered parts, takes the voice folder off the to-do list, and adds a line to out/archive/sent/gaming-results.csv, for the numbers a week later.
When no video in review uses the recording any more, that goes in its game's folder: what is left among the recordings is new."""
import csv, json, shutil, sys, time
from pathlib import Path
import build
from common import REPO, load

def shelve(E, out):
    """Move the recording beside its work folder, and tell the filed edits. It is only moved: a recording is never deleted"""
    rec = Path(E.get('recording', '')); game = Path(E.get('work', '')).parent; to = game / rec.name; uses = lambda f: load(f).get('recording') == E['recording']
    if not rec.is_file() or rec.parent != game.parent or to.exists() or any(uses(f) for f in out.glob('1-review/*/edit.json')): return
    rec.rename(to)
    for f in (out / 'archive' / 'sent').glob('*/edit.json'):
        if uses(f): f.write_text(json.dumps({**load(f), 'recording': to.as_posix()}, ensure_ascii=False, indent=1), encoding='utf-8')
    return to

def file_away(folder, out, total, today):
    folder = Path(folder).resolve(); E = load(folder / 'edit.json'); to = out / 'archive' / 'sent' / folder.name
    if to.exists(): raise SystemExit(f'{to} is there already: give this folder another name')
    voices = [(folder / v).resolve() for v in E.get('voice', [])]; waiting = (out / '4-voiceover-needed').resolve(); new = []
    shutil.move(folder, to); shutil.rmtree(to / 'parts', ignore_errors=True)
    for v in voices:
        if folder in v.parents: new.append(v.relative_to(folder).as_posix()); continue          # it moved with the edit
        if waiting not in v.parents: new.append(v.as_posix()); continue                          # somebody else's: leave it
        top = waiting / v.relative_to(waiting).parts[0]; there = to / 'voice' / top.name
        if top.exists(): there.parent.mkdir(exist_ok=True); shutil.move(top, there)
        new.append((there / v.relative_to(top)).relative_to(to).as_posix()); readme = waiting / 'README.md'
        if readme.exists(): readme.write_text(''.join(l for l in readme.read_text(encoding='utf-8').splitlines(True) if not l.startswith(f'| {top.name} ')), encoding='utf-8')
    if voices: E['voice'] = new
    (to / 'edit.json').write_text(json.dumps(E, ensure_ascii=False, indent=1), encoding='utf-8'); f = out / 'archive' / 'sent' / 'gaming-results.csv'; first = not f.exists()
    with f.open('a', encoding='utf-8', newline='') as g:
        w = csv.writer(g)
        if first: w.writerow(['posted', 'video', 'shape', 'seconds', 'opens with', 'views after a week', 'watched to the end %', 'what we learned'])
        w.writerow([today, folder.name, E.get('shape', 'tall'), round(total), next((s for b in E['beats'] for s in b.get('say', [])), 'live'), '', '', ''])
    return to

if __name__ == '__main__':
    T = build.read(Path(sys.argv[1]) / 'edit.json')[4]; E = load(Path(sys.argv[1]) / 'edit.json')
    print('filed in', file_away(sys.argv[1], REPO / 'out', T[-1].at + T[-1].frames / 60, sys.argv[2] if len(sys.argv) > 2 else time.strftime('%Y-%m-%d')))
    if to := shelve(E, REPO / 'out'): print('recording moved to', to)
