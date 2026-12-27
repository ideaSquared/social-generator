"""Who is talking on the Discord track. Everybody in cast.json has one colour, the same in every video.
    people.py match <work>            comms.people.json: [[start, end, person or null, how alike, lead, text]]
    people.py new <work>              somebody we do not know: gives each new voice a free colour, and a clip to name it by
    people.py clips <work>            a clip of everybody, in <people folder>/who-is-this/
    people.py name P9=Sam P10=Kit     write down who they are
    people.py ok Sam Kit              they said yes to their voice and in-game name being in videos: asked once, not for every video
cast.json and the voice patterns are personal data: they stay on this PC."""
import sys, wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from common import COLOURS, PEOPLE, cast, lines, load, person, run, save

def prints(work, L):
    """{line: voice pattern}, for lines long enough to have one"""
    import sherpa_onnx as so
    w = wave.open(str(work / 'comms.16k.wav')); A = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    def some(k):
        e = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(model=str(PEOPLE / 'voice-model.onnx'), num_threads=1)); out = []
        for i in range(k, len(L), 4):
            a, b = L[i][:2]
            if b - a < .5: continue
            s = e.create_stream(); s.accept_waveform(16000, A[int(max(0, a - .05) * 16000):int((b + .1) * 16000)]); s.input_finished()
            v = np.array(e.compute(s)); out.append((i, v / np.linalg.norm(v)))
        return out
    with ThreadPoolExecutor(4) as x: return dict(sum(x.map(some, range(4)), []))

def closest(v, people, least=.4):
    """(person or None, how alike, lead over the next person). A pattern marked mixed is several people, so it names nobody."""
    s = sorted(((max(float(np.dot(q, v)) for q in p['prints']), k) for k, p in people.items() if p['prints']), reverse=True)
    if not s: return None, 0, 0
    top, k = s[0]; lead = top - s[1][0] if len(s) > 1 else top
    return (k if top >= least and not people[k].get('mixed') else None), round(top, 2), round(lead, 2)

def match(work):
    L = lines([w for s in load(work / 'comms.words.json') for w in s['words']]); E = prints(work, L); people = cast()
    out = [[a, b, *(closest(E[i], people) if i in E else (None, 0, 0)), t] for i, (a, b, t) in enumerate(L)]
    save(work / 'comms.people.json', out)
    print('Lines each:', {p['name'] or k: sum(o[2] == k for o in out) for k, p in people.items() if p['prints'] and not p.get('mixed')}, '| not sure:', sum(o[2] is None for o in out))
    return out, E

def new(work):
    from sklearn.cluster import AgglomerativeClustering
    out, E = match(work); people = cast(); ids = [i for i, o in enumerate(out) if o[2] is None and i in E and o[1] - o[0] >= 1.3]
    if len(ids) < 8: return print('Nobody new talks enough to tell apart')
    X = np.array([E[i] for i in ids]); y = AgglomerativeClustering(None, metric='cosine', linkage='average', distance_threshold=.62).fit_predict(X); added = []
    for c in np.argsort(-np.bincount(y)):
        if (y == c).sum() < 8: break
        v = X[y == c].mean(0); v /= np.linalg.norm(v)
        if closest(v, people, .62)[1] >= .62: continue            # known already, or the mixed one
        free = [n for n in COLOURS if n not in [p['colour'] for p in people.values()]]
        if not free: print('No colour left: add one to COLOURS'); break
        k = f'P{len(people)}'; people[k] = dict(name=None, also=None, colour=free[0], prints=[[round(float(q), 5) for q in v]]); added.append(k)
    save(PEOPLE / 'cast.json', people, indent=1); match(work); clips(work, added); print('New:', {k: people[k]['colour'] for k in added})

def clips(work, only=None):
    people = cast(); L = load(work / 'comms.people.json'); (PEOPLE / 'who-is-this').mkdir(exist_ok=True)
    for k, p in people.items():
        best = sorted(sorted([o for o in L if o[2] == k and 1.5 <= o[1] - o[0] <= 5], key=lambda o: -o[3] - o[4])[:6])
        if not best or (only is not None and k not in only): continue
        f = ''.join(f'[0:a]atrim={max(0, o[0] - .08):.2f}:{o[1] + .15:.2f},asetpts=PTS-STARTPTS,apad=pad_dur=0.35[s{i}];' for i, o in enumerate(best))
        f += ''.join(f'[s{i}]' for i in range(len(best))) + f'concat=n={len(best)}:v=0:a=1,loudnorm=I=-16'
        run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', work / 'comms.m4a', '-filter_complex', f, '-ar', 48000, '-b:a', '160k', PEOPLE / 'who-is-this' / f"{p['colour']}.mp3")

if __name__ == '__main__':
    what, *a = sys.argv[1:]
    if what == 'name':
        people = cast()
        for x in a: k, n = x.split('=', 1); people[k]['name'] = n
        save(PEOPLE / 'cast.json', people, indent=1)
    elif what == 'ok':
        people = cast()
        for x in a: people[person(x, people)]['ok'] = True
        save(PEOPLE / 'cast.json', people, indent=1)
    else: dict(match=match, new=new, clips=clips)[what](Path(a[0]))
