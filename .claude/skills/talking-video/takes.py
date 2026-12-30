"""Which lines of a script were said, and where: every take of each line, and the lines with no good one.
    python takes.py <script.txt> <recording.heard.json> ...      the files are from ../voiceover/hear.py, in the order that they were filmed"""
import json, re, sys
from difflib import SequenceMatcher
from pathlib import Path
GOOD, HALF = .8, .5         # the share of the line's words that were heard, in order

def plain(text): return re.findall(r"[a-z0-9]+", text.lower().replace("'", '').replace('’', '').replace('%', ' percent'))

def lines(text):
    """[(part, line)] of what is said. A line that is still a gap, [YOUR TAKE: ...], has no words to look for"""
    part, out = '', []
    for l in text.split('--- say', 1)[-1].split('\n---', 1)[0].splitlines():
        if l.startswith('=='): part = l.strip('= ')
        elif l.strip(): out.append((part, l.split('|')[0].strip()))
    return out

def takes(line, heard):
    """[(share, first word, last word)] of the places where the line was said, in order. heard: the plain words of a recording"""
    want = plain(line); n = len(want); have = set(want); found = []
    if not n: return []
    for i in range(len(heard)):
        if heard[i] not in have: continue
        part = heard[i:i + n + max(3, n // 3)]
        if sum(w in have for w in part) < n * HALF: continue
        blocks = [b for b in SequenceMatcher(None, want, part, autojunk=False).get_matching_blocks() if b.size]
        share = sum(b.size for b in blocks) / n
        if share >= HALF and blocks[0].b == 0: found.append((round(share, 2), i, i + blocks[-1].b + blocks[-1].size - 1))
    best = []
    for t in sorted(found, key=lambda t: (-t[0], t[2] - t[1])):
        if not any(t[1] <= b[2] and t[2] >= b[1] for b in best): best.append(t)
    return sorted(best, key=lambda t: t[1])

def report(script, files):
    recordings = []
    for f in files:
        by = json.loads(Path(f).read_text(encoding='utf-8')); models = []
        for words in by.values():
            flat = [(p, s, e) for s, e, w in words for p in plain(w)]; models.append(flat)
        recordings.append((Path(f).name.split('.')[0], models))
    missing = []; part = None
    for p, line in lines(Path(script).read_text(encoding='utf-8')):
        if p != part: part = p; print(f'\n[{p or "Start"}]')
        if line.startswith('['): print(f'GAP      {line[:90]}'); continue
        got = []
        for name, models in recordings:
            for flat in models:
                for share, a, b in takes(line, [w[0] for w in flat]):
                    s, e = flat[a][1], flat[b][2]; same = next((g for g in got if g[1] == name and g[2] < e and g[3] > s), None)
                    if same: same[0] = max(same[0], share)
                    else: got.append([share, name, s, e])
        ok = [g for g in got if g[0] >= GOOD]
        print(f'{"OK" if ok else "PART" if got else "MISSING":8} {line}'); print(''.join(f'           {g[1]}  {g[2]:.1f}-{g[3]:.1f}  {g[0]:.0%}\n' for g in got), end='')
        if not ok: missing.append((part, line, max((g[0] for g in got), default=0)))
    print(f'\nNo good take of {len(missing)}:'); print(*(f'  {share:4.0%}  [{p}] {line}' for p, line, share in missing), sep='\n')

if __name__ == '__main__':
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    sys.stdout.reconfigure(encoding='utf-8'); report(sys.argv[1], sys.argv[2:])
