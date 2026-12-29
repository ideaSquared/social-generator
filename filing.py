#!/usr/bin/env python3
"""The last step of every video: file it once it is uploaded or scheduled.

    python filing.py <folder> [day it goes live, 2026-01-31] [--clips]

Moves the folder from out/1-review to out/archive/sent (one that is there already stays), with its voice from out/4-voiceover-needed,
and adds a line to results.csv there, for the numbers a week later. What a build makes again by itself is deleted once the video is
live, not before. --clips deletes the filmed clips then as well: they take hours to make again. Studio's "File away" button does the
same. See docs/studio.md.
"""
import argparse, csv, datetime, json, re, shutil, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SENT, VOICE, FILED, RESULTS, OLD_RESULTS = 'archive/sent', '4-voiceover-needed', 'filed.json', 'results.csv', 'gaming-results.csv'
REBUILT, CLIPS = ('parts', '__pycache__'), 'clips'
COLUMNS = ['posted', 'video', 'shape', 'seconds', 'opens with', 'views after a week', 'watched to the end %', 'what we learned']


def load(f):
    return json.loads(Path(f).read_text(encoding='utf-8'))


def save(f, x):
    Path(f).write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding='utf-8')


def measure(video):
    """(tall or wide, seconds) of a video, or two empty strings if ffprobe cannot say."""
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:format=duration', '-of', 'json', str(video)],
                           capture_output=True, text=True, timeout=30)
        found = json.loads(r.stdout)
        return 'tall' if found['streams'][0]['height'] > found['streams'][0]['width'] else 'wide', round(float(found['format']['duration']))
    except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired):
        return '', ''


def bring_voice(folder, to, out, edit):
    """Move the voice that edit.json names off the to-do list, and return where each one is now."""
    waiting, new = (out / VOICE).resolve(), []
    for v in ((folder / v).resolve() for v in edit.get('voice', [])):
        if folder in v.parents:                              # it moved with the edit
            new.append(v.relative_to(folder).as_posix())
        elif waiting not in v.parents:                       # somebody else's: leave it
            new.append(v.as_posix())
        else:
            top = waiting / v.relative_to(waiting).parts[0]
            there = to / 'voice' / top.name
            if top.exists():
                there.parent.mkdir(exist_ok=True)
                try:
                    top.rename(there)
                except PermissionError:                      # open somewhere: it stays on the list, and the edit still finds it
                    new.append(v.as_posix())
                    continue
            new.append((there / v.relative_to(top)).relative_to(to).as_posix())
            readme = waiting / 'README.md'
            if readme.exists():
                readme.write_text(''.join(l for l in readme.read_text(encoding='utf-8').splitlines(True) if not l.startswith(f'| {top.name} ')), encoding='utf-8')
    return new


def log(sent, row):
    f = sent / RESULTS
    if not f.exists() and (sent / OLD_RESULTS).exists():
        (sent / OLD_RESULTS).rename(f)
    first = not f.exists()
    with f.open('a', encoding='utf-8', newline='') as g:
        w = csv.writer(g)
        if first:
            w.writerow(COLUMNS)
        w.writerow([*row, '', '', ''])


def file_away(folder, out, live, shape='', seconds='', opens='', clips=False):
    """-> where the video is now. Raises FileExistsError or PermissionError with nothing moved."""
    folder, out = Path(folder).resolve(), Path(out).resolve()
    live = datetime.date.fromisoformat(live).isoformat()
    sent = out / SENT
    to = sent / folder.name
    if (folder / FILED).exists():
        raise FileExistsError(f'{folder.name} is filed already')
    if folder != to:
        if to.exists():
            raise FileExistsError(f'{to} is there already: give this folder another name')
        sent.mkdir(parents=True, exist_ok=True)
        folder.rename(to)                                    # all of it or nothing: a file that is open stops it
    if (to / 'edit.json').exists():
        edit = load(to / 'edit.json')
        if edit.get('voice'):
            edit['voice'] = bring_voice(folder, to, out, edit)
            save(to / 'edit.json', edit)
        opens = opens or next((s for b in edit.get('beats', []) for s in b.get('say', [])), 'live')
    save(to / FILED, {'live': live, 'clear': [*REBUILT, *([CLIPS] if clips else [])]})
    log(sent, [live, to.name, shape, seconds, opens])
    clear(out)
    return to


def clear(out, today=None):
    """Delete what filed.json lists, in every filed video that is live by now. -> the folders deleted. Only file_away writes that list."""
    today, gone = today or datetime.date.today().isoformat(), []
    for f in (Path(out) / SENT).glob(f'*/{FILED}'):
        filed = load(f)
        if not filed.get('clear') or filed['live'] > today:
            continue
        for name in filed['clear']:
            d = f.parent / name
            if name in (*REBUILT, CLIPS) and d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
                gone.append(d)
        save(f, {**filed, 'clear': [n for n in filed['clear'] if (f.parent / n).exists()]})      # one that was open is tried again
    return gone


def shelve(edit, out):
    """Move the recording into its game's folder once no video in review uses it, and tell the filed edits. It is never deleted.
    Only one that lies loose beside the games' folders is moved: in a game's folder it is where it belongs."""
    rec, work = Path(edit.get('recording', '')), Path(edit.get('work', ''))
    if not rec.is_file() or rec.parent not in work.parents:
        return None
    game = rec.parent / work.relative_to(rec.parent).parts[0]
    to = game / rec.name
    uses = lambda f: load(f).get('recording') == edit['recording']
    if game == work or re.search(r'(^|-)work$', game.name) or to.exists() or any(uses(f) for f in Path(out).glob('1-review/*/edit.json')):
        return None
    rec.rename(to)
    for f in (Path(out) / SENT).glob('*/edit.json'):
        if uses(f):
            save(f, {**load(f), 'recording': to.as_posix()})
    return to


def finish(folder, out, live, video=None, title='', clips=False):
    """All of it. -> (where the video is, where its recording went or None)"""
    folder = Path(folder)
    shape, seconds = measure(video) if video else ('', '')
    to = file_away(folder, out, live, shape, seconds, '' if (folder / 'edit.json').exists() else title, clips)
    return to, shelve(load(to / 'edit.json'), out) if (to / 'edit.json').exists() else None


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folder', type=Path)
    ap.add_argument('live', nargs='?', default=datetime.date.today().isoformat())
    ap.add_argument('--clips', action='store_true', help='also delete the filmed clips once it is live')
    a = ap.parse_args()
    try:
        videos = sorted(a.folder.glob('*.mp4'), key=lambda f: f.stat().st_mtime)
        where, recording = finish(a.folder, ROOT / 'out', a.live, videos[-1] if videos else None, clips=a.clips)
    except (OSError, ValueError) as err:
        raise SystemExit(f'Not filed: {err}')
    print('filed in', where)
    if recording:
        print('recording moved to', recording)
