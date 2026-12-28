"""Shared by the gaming tools: where things are, and how a recording's words are read."""
import json, os, re, subprocess
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[3]
FONTS = REPO / 'fonts'
PEOPLE = Path(os.environ.get('GAMING_PEOPLE', 'B:/Raw Videos/people'))     # cast.json and voice patterns: private, never in the repo
SR = 48000
# A person keeps their colour in every video
COLOURS = dict(yellow=(255, 200, 60), red=(255, 112, 84), purple=(190, 140, 255), blue=(90, 190, 255), green=(130, 225, 90),
               pink=(255, 130, 205), teal=(70, 225, 205), orange=(255, 160, 60), silver=(215, 222, 228), hotpink=(255, 40, 150), lime=(205, 255, 70), royal=(80, 115, 255))
WHITE = (255, 255, 255)

def load(f): return json.loads(Path(f).read_text(encoding='utf-8'))
def save(f, x, **k): Path(f).write_text(json.dumps(x, ensure_ascii=False, **k), encoding='utf-8')
def game(name, wide):
    """What is the same in every recording of a game: games/<name>.json, for a recording that is `wide` pixels wide. {} without a name"""
    if not name: return {}
    G = load(Path(__file__).resolve().parent / 'games' / f'{name}.json'); k = wide / G['size'][0]; to = lambda B: {n: [round(v * k) for v in b] for n, b in B.items()}
    return {**G, **{n: to(G.get(n, {})) for n in ('always blur', 'blur', 'ui')}, 'tag': {n: [[round(v * k) for v in b] if isinstance(b, list) else round(b * k) for b in B] for n, B in G.get('tag', {}).items()}}
def cast():
    f = PEOPLE / 'cast.json'
    return load(f) if f.exists() else {'me': dict(name='me', also=None, colour='yellow', prints=[])}
def person(who, people):
    """The key in cast.json for a key, a name or a nickname. '?' is somebody not known."""
    for k, p in people.items():
        if who.lower() in (k.lower(), (p.get('name') or '').lower(), (p.get('also') or '').lower()): return k
    if who == '?': return who
    raise SystemExit(f'Nobody in cast.json is called {who}')

def run(*a, **k): return subprocess.run([str(x) for x in a], check=True, **k)
def sound(f, start=0, length=None):
    """[samples, 2] at 48 kHz"""
    c = ['ffmpeg', '-nostdin', '-v', 'error', '-ss', start] + (['-t', length] if length else []) + ['-i', f, '-f', 'f32le', '-ac', 2, '-ar', SR, '-']
    return np.frombuffer(run(*c, capture_output=True).stdout, np.float32).reshape(-1, 2).copy()

def bare(w): return re.sub(r"[^a-z0-9']", '', w.lower())
def lines(words, gap=.25, longest=5):
    """Words [[start, end, word, ...]] as spoken lines [[start, end, text]]"""
    out, cur = [], []
    for w, after in zip(words, [*words[1:], None]):
        cur.append(w)
        if after is None or after[0] - w[1] > gap or w[2][-1] in '.?!' or w[1] - cur[0][0] > longest:
            out.append([cur[0][0], cur[-1][1], ' '.join(x[2] for x in cur)]); cur = []
    return out

def asides(words):
    """[(start, end)] of every "clip that": to mark the moment, and to keep it out of the video. "Click that" counts when it is said on its own"""
    out = []
    for i in range(len(words) - 1):
        a, b = bare(words[i][2]), bare(words[i + 1][2]); s, e = words[i][0], words[i + 1][1]
        alone = (i == 0 or s - words[i - 1][1] > .6) and (i + 2 == len(words) or words[i + 2][0] - e > .6)
        if b in ('that', 'it', 'this', 'dat') and (a in ('clip', 'clips', 'clipped') or a in ('click', 'flip', 'quick') and alone): out.append((s, e))
    return out

def rant(words):
    """(start, end) of the last "start rant" up to "end rant" or the last word, or (None, None)"""
    w = [bare(x[2]) for x in words]; is_rant = lambda i: i < len(w) and (w[i] in ('rant', 'rants', 'ranting') or w[i] in ('the', 'my', 'a') and i + 1 < len(w) and w[i + 1] in ('rant', 'rants'))
    begin = [i for i in range(len(w)) if w[i] in ('start', 'starting', 'begin') and is_rant(i + 1)]
    if not begin: return None, None
    i = begin[-1] + (3 if w[begin[-1] + 1] in ('the', 'my', 'a') else 2); stop = next((j for j in range(i, len(w)) if w[j] in ('end', 'stop', 'finish') and is_rant(j + 1)), len(w))
    return (words[i][0] - .2, words[stop - 1][1] + .3) if stop > i else (None, None)
