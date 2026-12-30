"""Words said twice across a pause, such as "Whisper listens... Whisper listens to it": run it on every cut.
    <venv>/python repeats.py <flow.json> <folder with the sound of each recording>
In a long recording the speech models write a repeated start down once, so the words look right when the sound is not. Here each piece is heard on its own.
flow.json is the list of pieces: "rec" (the sound is <rec>.wav), "a" (its start in that, in seconds), "n" (its length in frames) and "o" (its first frame in the video)."""
import json, re, sys
from pathlib import Path
FPS, SR = 30, 16000

def words(text): return re.findall(r"[a-z0-9']+", text.lower().replace('’', "'"))

def twice(texts):
    """[(which piece, the words)] where a piece starts with two or more words that the one before it ends with, or nearly ends with"""
    found = []
    for i, (one, two) in enumerate(zip(texts, texts[1:]), 1):
        a, b = words(one)[-6:], words(two)
        for n in (5, 4, 3, 2):
            if len(b) >= n and any(a[k:k + n] == b[:n] for k in range(len(a))): found.append((i, ' '.join(b[:n]))); break
    return found

if __name__ == '__main__':
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'voiceover'))
    from common import read
    from hear import model
    sys.stdout.reconfigure(encoding='utf-8')
    pieces = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')); raw = {r: read(str(Path(sys.argv[2]) / f'{r}.wav'), SR) for r in {p['rec'] for p in pieces}}; quiet = np.zeros(SR // 2, np.float32); hits = {}
    for name in ('large-v3-turbo', 'medium.en'):
        m = model(name); texts = []
        for p in pieces:
            x = raw[p['rec']][round(p['a'] * SR):round((p['a'] + p['n'] / FPS) * SR)].astype(np.float32); x = x * (.5 / max(abs(x).max(), .01))
            texts.append(' '.join(s.text.strip() for s in m.transcribe(np.concatenate([quiet, x, quiet]), language='en', beam_size=5, condition_on_previous_text=False)[0]))
        for i, said in twice(texts): hits.setdefault(i, (said, texts[i - 1], texts[i]))
        del m
    for i, (said, one, two) in sorted(hits.items()): t = pieces[i]['o'] / FPS; print(f'{int(t // 60)}:{t % 60:04.1f}  "{said}" twice?  {one} | {two}')
    print(f'{len(pieces)} pieces, {len(hits)} to look at. Some are meant, such as "It doesn\'t... It doesn\'t".')
