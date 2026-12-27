"""align.py <edit.json>: when each word of the `lines` in an edit was said. Writes lines.json beside it, which build.py uses.
The times in the transcript are up to two seconds out after a pause. These come from matching the words with the sound. The words must be the ones
that were said: a low score means that they are not, or that somebody else talks in between. Then say about when: "Sam @12.5-14: Where are you?". Runs with the .venv of the voiceover skill, on the processor."""
import json, re, sys, wave
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'voiceover'))
from fit import aligner
from lines import line

SMALL = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split()

def spoken(w):
    """A number as it is said: the matching only knows letters"""
    n = re.sub(r'\D', '', w)
    if not n or len(n) > 2: return w
    n = int(n); return SMALL[n] if n < 20 else TENS[n // 10 - 2] + (SMALL[n % 10] if n % 10 else '')

def main(file):
    f = Path(file).resolve(); E = json.loads(f.read_text(encoding='utf-8')); out, place = {}, aligner(); sound = {}
    for t in ('mic', 'comms'):
        with wave.open(str(Path(E['work']) / f'{t}.16k.wav')) as w: sound[t] = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    had = f.parent / 'lines.json'; had = list(json.loads(had.read_text(encoding='utf-8')).values()) if had.exists() else []
    for n, b in enumerate(E['beats']):
        if not b.get('lines'): continue
        if kept := next((h for h in had if (h.get('play'), h['lines']) == (b['play'][:2], b['lines'])), None): out[str(n)] = kept; continue
        s, e = b['play'][:2]; L = [line(l) for l in b['lines']]; got = [None] * len(L)
        for t in ('mic', 'comms'):
            mine = [i for i, l in enumerate(L) if (l[0] == 'me') == (t == 'mic')]
            for group in [[i for i in mine if not L[i][2]], *([i] for i in mine if L[i][2])]:
                if not group: continue
                words = [(i, w) for i in group for w in L[i][1].split()]; found = place(sound[t], *(L[group[0]][2] or (s, e)), [spoken(w) for _, w in words])
                for i in group:
                    mark = [(w, x) for (j, w), x in zip(words, found) if j == i]; got[i] = [[round(float(x[0]), 3), round(float(x[1]), 3), w] for w, x in mark]
                    print(f'beat {n} {got[i][0][0]:.1f}-{got[i][-1][1]:.1f} {np.mean([x[2] for _, x in mark]):.2f} {b["lines"][i]}')
        out[str(n)] = {'play': b['play'][:2], 'lines': b['lines'], 'words': got}
    (f.parent / 'lines.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')

if __name__ == '__main__': sys.stdout.reconfigure(encoding='utf-8'); main(sys.argv[1])
