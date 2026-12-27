"""Render only what changed: python chunks.py <compose.py> <sound.wav> <out.mp4> --name "<video>"

compose.py must answer two calls:
  compose.py chunks                    prints a JSON list of [first frame, last frame, key]. The key is a hash of everything that is in those frames.
  compose.py <first> <last> <out.mp4> <key>  renders them, and fails if the key is not right before and after, because a file was changed meanwhile.
A chunk that has been rendered before, in any version, is used again. The rest goes through the render queue, a few minutes a turn.

What keeps it safe: a chunk gets its name only when it is whole and nothing changed while it rendered; the finished video replaces the old one only after
its frames, timing and sound are checked; one build at a time in a folder; it stops before the disk is full; and it deletes nothing unless --tidy is given.
"""
import argparse, contextlib, json, os, pathlib, re, shutil, subprocess, sys

QUEUE = 'G:/ideasquared/tools/render-queue/render.py'
FPS, SPEED, TURN = 30, 18, 150          # pictures a second in the video, pictures rendered a second, seconds a turn
SIZE, SPARE = 3_000_000, 10_000_000_000          # bytes a second of video, bytes to leave free on the disk
NAME = re.compile(r'[0-9a-f]{20}(\.new)?\.mp4')


def frames(path):
    """the time of every picture in a video, or nothing if it cannot be read"""
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'packet=pts_time', '-of', 'csv=p=0', str(path)], capture_output=True, text=True)
    return sorted(float(t.strip(',')) for t in r.stdout.split()) if not r.returncode else []


def seconds(path):
    return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)], capture_output=True, text=True, check=True).stdout)


def check_list(chunks):
    """the chunks follow each other from the first frame, and every key is a plain hash"""
    at = 0
    for first, last, key in chunks:
        if first != at or last <= first: raise SystemExit(f'the chunks do not join up at frame {at}')
        if not NAME.fullmatch(f'{key}.mp4'): raise SystemExit(f'not a key: {key}')
        at = last
    if not at: raise SystemExit('compose.py gave no chunks')


@contextlib.contextmanager
def alone(parts):
    """one build at a time in a folder. The system lets go of the lock if the build dies."""
    with open(parts / 'lock', 'a+') as f:
        try:
            if os.name == 'nt': import msvcrt; f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else: import fcntl; fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: raise SystemExit('another build of this video is running') from None
        yield


def unused(parts, chunks):
    """chunks on the disk that this version does not use. Only files with a chunk's name."""
    used = {f'{key}.mp4' for _, _, key in chunks}
    return [f for f in parts.iterdir() if NAME.fullmatch(f.name) and f.name not in used]


def sections(pieces, least=4 * FPS, most=14 * FPS):
    """(first frame, last frame) groups of whole pieces. pieces: [(first frame, frames, name, may a chunk start here)].
    Where one ends depends on the pieces themselves, not on how far in they are, so a cut early on does not move the ends of all that follow."""
    import hashlib
    out, first = [], 0
    for start, _, name, free in pieces:
        marked = int(hashlib.sha256(str(name).encode()).hexdigest(), 16) % 3 == 0
        if free and start - first >= least and (marked or start - first >= most):
            out.append((first, start)); first = start
    return out + [(first, pieces[-1][0] + pieces[-1][1])]


def turns(todo, size=SPEED * TURN):
    """the chunks to render, shared out over turns in the queue"""
    out = []
    for c in todo:
        if out and sum(b - a for a, b, _ in out[-1]) + c[1] - c[0] <= size: out[-1].append(c)
        else: out.append([c])
    return out


def turn(compose, parts, todo):
    total, done = sum(b - a for a, b, _ in todo), 0
    for first, last, key in todo:
        new = parts / f'{key}.new.mp4'
        env = {k: v for k, v in os.environ.items() if k != 'RENDER_PROGRESS'}
        subprocess.run([sys.executable, str(compose), str(first), str(last), str(new), key], check=True, env=env)
        got = len(frames(new))
        if got != last - first: raise SystemExit(f'the chunk at {first / FPS:.1f} s has {got} frames, not {last - first}')
        new.replace(parts / f'{key}.mp4')          # only a whole chunk gets its real name
        done += last - first
        if bar := os.environ.get('RENDER_PROGRESS'): pathlib.Path(bar).write_text(f'{done} {total} frames')


def join(parts, chunks, sound, out):
    bad = [parts / f'{key}.mp4' for first, last, key in chunks if len(frames(parts / f'{key}.mp4')) != last - first]
    if bad: raise SystemExit('damaged, delete and run again: ' + ', '.join(map(str, bad)))
    listing, new = parts / 'list.txt', out.with_name(out.stem + '.new' + out.suffix)
    # the exact length of each: files round theirs, and over 60 chunks that adds up
    listing.write_text(''.join(f"file '{key}.mp4'\nduration {(last - first) / FPS:.6f}\n" for first, last, key in chunks), encoding='utf-8')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(listing), '-i', str(sound), '-map', '0:v', '-map', '1:a', '-map_metadata', '-1',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', str(new)], check=True)
    times, want = frames(new), chunks[-1][1]
    if len(times) != want: raise SystemExit(f'{new} has {len(times)} frames, not {want}')
    late = [i for i, t in enumerate(times) if abs(t - times[0] - i / FPS) > .004]
    if late: raise SystemExit(f'{new}: the picture drifts from frame {late[0]}')
    new.replace(out)          # the version before stays until this one is known to be right


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('compose', type=pathlib.Path); p.add_argument('sound', type=pathlib.Path); p.add_argument('out', type=pathlib.Path)
    p.add_argument('--name', default='Talking video'); p.add_argument('--dry-run', action='store_true', help='say what would be rendered')
    p.add_argument('--tidy', action='store_true', help='afterwards, delete the chunks that this version does not use')
    p.add_argument('--turn', help=argparse.SUPPRESS)
    a = p.parse_args(); compose = a.compose.resolve(); parts = compose.parent / 'chunks'; parts.mkdir(exist_ok=True)
    if a.turn: return turn(compose, parts, json.loads(a.turn))
    with alone(parts): build(a, compose, parts)


def build(a, compose, parts):
    r = subprocess.run([sys.executable, str(compose), 'chunks'], stdout=subprocess.PIPE, text=True)
    if r.returncode: sys.exit(r.returncode)
    chunks = json.loads(r.stdout); check_list(chunks); length = chunks[-1][1] / FPS
    todo = [c for c in chunks if not (parts / f'{c[2]}.mp4').exists()]; n = sum(b - x for x, b, _ in todo)
    print(f'{len(todo)} of {len(chunks)} chunks to render: {n / FPS:.0f} of {length:.0f} seconds')
    for first, last, _ in todo: print(f'  {first / FPS:.1f} to {last / FPS:.1f}')
    if abs(seconds(a.sound) - length) > .1: raise SystemExit(f'{a.sound} is {seconds(a.sound):.2f} s and the picture {length:.2f} s: make the sound again')
    if a.dry_run: return
    free = min(shutil.disk_usage(parts).free, shutil.disk_usage(a.out.resolve().parent).free)
    if free < SPARE + (n / FPS + length) * SIZE: raise SystemExit(f'only {free / 1e9:.0f} GB free on the disk: make room first')
    batches = turns(todo)
    for i, batch in enumerate(batches):
        minutes = max(1, round(sum(b - x for x, b, _ in batch) / SPEED / 60))
        name = a.name + (f', part {i + 1} of {len(batches)}' if len(batches) > 1 else ', the parts that changed')
        r = subprocess.run([sys.executable, QUEUE, '-n', name, '-m', str(minutes), sys.executable, str(pathlib.Path(__file__).resolve()), str(compose), str(a.sound.resolve()), str(a.out.resolve()), '--turn', json.dumps(batch)])
        if r.returncode: sys.exit(r.returncode)          # 130: somebody stopped it. What is finished is kept
    join(parts, chunks, a.sound, a.out); print(a.out, f'{chunks[-1][1]} frames, checked')
    old = unused(parts, chunks); size = sum(f.stat().st_size for f in old) / 1e9
    if old and a.tidy:
        for f in old: f.unlink()
    if old: print(f'{len(old)} chunks of earlier versions, {size:.1f} GB', 'deleted' if a.tidy else 'kept: --tidy deletes them')


if __name__ == '__main__': main()
