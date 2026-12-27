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
               pink=(255, 130, 205), teal=(70, 225, 205), orange=(255, 160, 60), silver=(215, 222, 228))
WHITE = (255, 255, 255)

def load(f): return json.loads(Path(f).read_text(encoding='utf-8'))
def save(f, x, **k): Path(f).write_text(json.dumps(x, ensure_ascii=False, **k), encoding='utf-8')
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
