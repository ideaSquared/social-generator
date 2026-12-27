"""prepare.py <recording> <work folder> [mic=4 comms=3 general=2]: everything needed before an edit, once per recording. Run it with .venv, through the render queue.
Writes the sound tracks, the words with their times, who said what (lines.txt).
A moment is marked with the OBS hotkey "Add chapter marker", or by saying "clip that". "Start rant" and "end rant" on the mic give VO-1.wav and rant.txt."""
import glob, json, os, re, subprocess, sys, wave
from pathlib import Path
import numpy as np
from common import asides, cast, lines, load, rant, run, save

TRACKS = dict(mic=r'mic', comms=r'comm|discord|chat', general=r'general|game|desktop')

def split(rec, work, given):
    """The recording's tracks by the names they have in OBS"""
    names = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream_tags=title,handler_name', '-of', 'json', str(rec)], capture_output=True, text=True, encoding='utf-8', check=True).stdout
    names = [' '.join(x.get('tags', {}).values()) for x in json.loads(names)['streams']]
    c = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', rec]
    for t, like in TRACKS.items():
        n = int(given[t]) - 1 if t in given else next((i for i, x in enumerate(names) if re.search(like, x, re.I)), None)
        if n is None: raise SystemExit(f'No track is called {t}. The recording has {names}: say which is which, for example mic=4 comms=3 general=2')
        c += ['-map', f'0:a:{n}', '-c:a', 'aac', '-b:a', '256k', work / f'{t}.m4a']
        if t != 'general': c += ['-map', f'0:a:{n}', '-ac', 1, '-ar', 16000, work / f'{t}.16k.wav']
    run(*c)

def ear():
    """The speech model, on the graphics card"""
    for d in glob.glob(sys.prefix + '/Lib/site-packages/nvidia/*/bin'): os.add_dll_directory(d); os.environ['PATH'] = d + ';' + os.environ['PATH']
    from faster_whisper import WhisperModel
    return WhisperModel('large-v3-turbo', device='cuda', compute_type='int8_float16')

def hear(work, tracks=('mic', 'comms'), careful=None):
    """careful: an ear(). Slower, and it does not skip speech under game sound. For checking a finished video, not for hours of recording"""
    from faster_whisper import BatchedInferencePipeline
    m = careful or ear(); how = dict(condition_on_previous_text=False)
    if not careful: m = BatchedInferencePipeline(m); how = dict(batch_size=8, vad_filter=True, vad_parameters=dict(min_silence_duration_ms=400))
    for t in tracks:
        w = wave.open(str(work / f'{t}.16k.wav')); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768; out = []
        for s in m.transcribe(a, language='en', beam_size=5, word_timestamps=True, **how)[0]:
            out.append(dict(words=[[round(float(x.start), 2), round(float(x.end), 2), x.word.strip(), round(float(x.probability), 2)] for x in s.words if x.word.strip()]))
            if p := os.environ.get('RENDER_PROGRESS'): Path(p).write_text(f'{int(s.end)} {len(a) // 16000} {t}')
        save(work / f'{t}.words.json', out)

def transcript(L, marks):
    """Everything said, one line per turn, so that all of it can be read: "2475 Sam: Every raid's the same." """
    out = []
    for a, b, who, text in L:
        if out and out[-1][2] == who and a - out[-1][1] < 2 and len(out[-1][3]) < 160: out[-1][1] = b; out[-1][3] += ' ' + text
        else: out.append([a, b, who, text])
    return '\n'.join(t for _, t in sorted([(a, f'{a:.0f} {who}: {text}') for a, _, who, text in out] + [(t, f'>>> {t:.0f} MARKED: the good bit is before this') for t in marks]))

def chapters(rec):
    """Markers from the OBS hotkey "Add chapter marker" (Hybrid MP4 only). OBS puts one at the start by itself"""
    c = json.loads(run('ffprobe', '-v', 'error', '-show_chapters', '-of', 'json', rec, capture_output=True, text=True, encoding='utf-8').stdout).get('chapters', [])
    return [t for x in c if (t := float(x['start_time'])) > 1]

if __name__ == '__main__':
    rec, work = Path(sys.argv[1]), Path(sys.argv[2]); work.mkdir(parents=True, exist_ok=True)
    if not (work / 'mic.16k.wav').exists(): split(rec, work, dict(x.split('=') for x in sys.argv[3:]))
    if not (work / 'comms.words.json').exists(): hear(work)
    import people
    who, _ = people.match(work); names = {k: p['name'] or k for k, p in cast().items()}; mic = [w for s in load(work / 'mic.words.json') for w in s['words']]
    marks = sorted(chapters(rec) + [t for t, _ in asides(mic)]); start, end = rant(mic)
    L = sorted([[a, b, names['me'], t] for a, b, t in lines(mic)] + [[o[0], o[1], names.get(o[2], '?'), o[5]] for o in who])
    (work / 'lines.txt').write_text(transcript([l for l in L if start is None or l[0] < start], marks), encoding='utf-8')
    print(f'lines.txt: {len(L)} lines, {len(marks)} marked')
    if start is not None:
        run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', start, '-to', end, '-i', work / 'mic.m4a', '-ar', 48000, work / 'VO-1.wav')
        R = lines([[a - start, b - start, w] for a, b, w, *_ in mic if start <= a and b <= end + .1], .6, 12)
        (work / 'rant.txt').write_text('\n'.join(f'{a:.1f}-{b:.1f} | {t}' for a, b, t in R), encoding='utf-8'); print(f'rant.txt and VO-1.wav: {end - start:.0f} s of rant')
