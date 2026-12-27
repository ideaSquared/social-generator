"""prepare.py <recording.mkv> <work folder>: everything needed before an edit, once per recording. Run it with .venv, through the render queue.
Writes the sound tracks, the words with their times, who said what (lines.txt) and the best moments (moments.txt).
Said on the mic while playing: "clip that" marks the moment before it. "Start rant" makes everything after it VO-1.wav."""
import glob, os, re, subprocess, sys, wave
from pathlib import Path
import numpy as np
from censor import swears
from common import bare, cast, lines, load, run, save

TRACKS = dict(mic=r'mic', comms=r'comm|discord|chat', general=r'general|game|desktop')

def split(rec, work):
    """The recording's tracks by the names they have in OBS"""
    names = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream_tags=title', '-of', 'csv=p=0', str(rec)], capture_output=True, text=True, check=True).stdout.splitlines()
    c = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', rec]
    for t, like in TRACKS.items():
        n = next((i for i, x in enumerate(names) if re.search(like, x, re.I)), None)
        if n is None: raise SystemExit(f'No {t} track. The recording has: {names}')
        c += ['-map', f'0:a:{n}', '-c:a', 'aac', '-b:a', '256k', work / f'{t}.m4a']
        if t != 'general': c += ['-map', f'0:a:{n}', '-ac', 1, '-ar', 16000, work / f'{t}.16k.wav']
    run(*c)

def hear(work, tracks=('mic', 'comms'), careful=False):
    """careful: slower, and it does not skip speech under game sound. For checking a finished video, not for hours of recording"""
    for d in glob.glob(sys.prefix + '/Lib/site-packages/nvidia/*/bin'): os.add_dll_directory(d); os.environ['PATH'] = d + ';' + os.environ['PATH']
    from faster_whisper import BatchedInferencePipeline, WhisperModel
    m = WhisperModel('large-v3-turbo', device='cuda', compute_type='int8_float16'); how = dict(condition_on_previous_text=False)
    if not careful: m = BatchedInferencePipeline(m); how = dict(batch_size=8, vad_filter=True, vad_parameters=dict(min_silence_duration_ms=400))
    for t in tracks:
        w = wave.open(str(work / f'{t}.16k.wav')); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768; out = []
        for s in m.transcribe(a, language='en', beam_size=5, word_timestamps=True, **how)[0]:
            out.append(dict(words=[[round(float(x.start), 2), round(float(x.end), 2), x.word.strip(), round(float(x.probability), 2)] for x in s.words if x.word.strip()]))
            if p := os.environ.get('RENDER_PROGRESS'): Path(p).write_text(f'{int(s.end)} {len(a) // 16000} {t}')
        save(work / f'{t}.words.json', out)

def said(words, phrase):
    """When a phrase was said: [seconds]"""
    p = phrase.split(); w = [bare(x[2]) for x in words]; return [words[i][0] for i in range(len(w) - len(p) + 1) if w[i:i + len(p)] == p]

def best(L, marks, loud, n=20):
    """The moments worth looking at: marked ones first, then the loud, sweary, crowded ones, 25 seconds apart. [(second, why)]"""
    out = [(t, 'CLIP THAT') for t in marks]; score = []
    for a, b, who, t in L:
        near = [x for x in L if abs(x[0] - a) < 6]
        score.append((loud(a, b) + 3 * any(swears(w) for w in t.split()) + 2 * ('!' in t) + 1.5 * len({x[2] for x in near}) + min(4, len(t.split()) / 3), a))
    for s, a in sorted(score, reverse=True):
        if len(out) >= n + len(marks): break
        if all(abs(a - t) > 25 for t, _ in out): out.append((a, 'lively'))
    return sorted(out)

if __name__ == '__main__':
    rec, work = Path(sys.argv[1]), Path(sys.argv[2]); work.mkdir(parents=True, exist_ok=True)
    if not (work / 'comms.16k.wav').exists(): split(rec, work)
    if not (work / 'comms.words.json').exists(): hear(work)
    import people
    who, _ = people.match(work); names = {k: p['name'] or k for k, p in cast().items()}; mic = [w for s in load(work / 'mic.words.json') for w in s['words']]
    L = sorted([[a, b, names['me'], t] for a, b, t in lines(mic)] + [[o[0], o[1], names.get(o[2], '?'), o[5]] for o in who])
    (work / 'lines.txt').write_text('\n'.join(f'{a:.2f}-{b:.2f} {w}: {t}' for a, b, w, t in L), encoding='utf-8')
    au = {}
    for t in ('mic', 'comms'):
        w = wave.open(str(work / f'{t}.16k.wav')); x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32); e = np.sqrt((x[:len(x) // 1600 * 1600].reshape(-1, 1600) ** 2).mean(1)); au[t] = e / np.percentile(e, 95)
    loud = lambda a, b: 3 * max(float(e[int(a * 10):int(b * 10) + 1].max(initial=0)) for e in au.values())
    M = best(L, said(mic, 'clip that'), loud)
    text = '\n\n'.join(f'== {t:.0f} s, {why}\n' + '\n'.join(f'{a:.2f}-{b:.2f} {w}: {x}' for a, b, w, x in L if t - (30 if why == 'CLIP THAT' else 7) < a < t + 8) for t, why in M)
    (work / 'moments.txt').write_text(text, encoding='utf-8')
    if rant := said(mic, 'start rant'): run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', rant[-1] + 1, '-i', work / 'mic.m4a', '-ar', 48000, work / 'VO-1.wav')
    print(f'{len(M)} moments in moments.txt, {len(L)} lines in lines.txt' + (', the rant is VO-1.wav' if rant else ''))
