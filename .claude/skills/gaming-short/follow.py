"""follow.py <edit.json>: where a friend's name tag is, so that their subtitles can go with it. Writes follow.json beside the edit. For wide videos.
The edit has `on`, the game, and `tags`: {"Sam": [220, 111, 246]}, the colour of the dot beside their name. The game's file has `tag`: `sides`, where the
dot goes when they are out of the picture, and `not in`, the map and the list of friends. Only for beats with `lines` in which they can be seen the whole time that they talk."""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from common import cast, game, person
from build import size
from lines import line

FPS, GAP = 30, .4           # looks per second, and the longest time a tag may be hidden, in seconds

def dots(im, colour, skip=()):
    """[(x, y, width)] of every round dot in that colour"""
    from scipy import ndimage
    h, w = im.shape[:2]; m = (np.abs(im.astype(np.int16) - np.array(colour, np.int16)).max(2) < 45); u = h / 1440
    for x, y, a, b in skip: m[y:y + b, x:x + a] = False
    L, _ = ndimage.label(m); out = []
    for i, o in enumerate(ndimage.find_objects(L), 1):
        hh, ww = (s.stop - s.start for s in o)
        if 13 * u <= hh <= 38 * u and abs(hh - ww) <= 5 * u and (L[o] == i).mean() > .66: out.append(((o[1].start + o[1].stop) / 2, (o[0].start + o[0].stop) / 2, ww))
    return out

def path(seen, sides, near=14):
    """One place per look, smoothed, or None if the tag is out of the picture or hidden for too long. seen: [dots] per look"""
    at, last = [], None
    for D in seen:
        D = [d for d in D if sides[0] + near < d[0] < sides[1] - near]
        last = min(D, key=lambda d: abs(d[0] - last[0]) + abs(d[1] - last[1])) if D and last else D[0] if D else None if not at else last
        at.append(last if D else None)
    have = [i for i, a in enumerate(at) if a]
    if not have or have[0] > GAP * FPS or len(at) - 1 - have[-1] > GAP * FPS or max(np.diff(have), default=0) > GAP * FPS: return None
    P = np.array([[np.interp(i, have, [at[j][k] for j in have]) for k in (0, 1)] for i in range(len(at))])
    n = round(.5 * FPS); g = np.exp(-(np.arange(-n, n + 1) / (.16 * FPS)) ** 2 / 2); g /= g.sum()
    return np.stack([np.convolve(np.pad(p, n, mode='edge'), g, 'valid') for p in P.T], 1)

def main(file):
    f = Path(file).resolve(); E = json.loads(f.read_text(encoding='utf-8')); got = json.loads((f.parent / 'lines.json').read_text(encoding='utf-8')); people = cast(); out = {}; W, H = size(E['recording']); tag = game(E.get('on'), W)['tag']
    def look(n, b, name, colour):
        """Where that person's subtitles go for every frame of the beat, or None"""
        L = [w for l, x in zip(b['lines'], got[str(n)]['words']) for w in x if line(l)[0] == name]; s = b['play'][0]
        a, z = max(s, min(w[0] for w in L) - .1), min(b['play'][1], max(w[1] for w in L) + .5); seen = []
        p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', str(a), '-t', str(z - a), '-i', E['recording'], '-vf', f'fps={FPS}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
        while len(x := p.stdout.read(W * H * 3)) == W * H * 3: seen.append(dots(np.frombuffer(x, np.uint8).reshape(H, W, 3), colour, tag['not in']))
        P = path(seen, tag['sides'])
        if P is None: return None
        k = 1920 / W; t = np.arange(round((b['play'][1] - s) * 60)) / 60 + s      # above the tag, in the finished picture
        xy = [np.clip((np.interp(t, a + np.arange(len(P)) / FPS, P[:, i]) + d) * k, lo, hi) for i, d, lo, hi in ((0, 115 * H / 1440, 330, 1590), (1, -78 * H / 1440, 150, 915))]
        return [[round(float(x), 1), round(float(y), 1)] for x, y in zip(*xy)]
    jobs = [(n, b, name, colour) for n, b in enumerate(E['beats']) for name, colour in E.get('tags', {}).items() if any(line(l)[0] == name for l in b.get('lines', []))]
    with ThreadPoolExecutor(4) as x: found = list(x.map(lambda j: look(*j), jobs))
    for (n, b, name, _), at in zip(jobs, found):
        print(f'beat {n}: {name} ' + ('is followed' if at else 'is not in the picture all the time'))
        if at: out.setdefault(str(n), {'play': b['play'], 'at': {}})['at'][person(name, people)] = at
    (f.parent / 'follow.json').write_text(json.dumps(out), encoding='utf-8')

if __name__ == '__main__': main(sys.argv[1])
