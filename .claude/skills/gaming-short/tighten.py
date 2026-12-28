"""tighten.py <work folder> <new folder> "2260.2-2266.3" "what was said" [comms]: a line said in bits, joined into one that flows.
Everybody has a sound track of their own, so a pause can go without cutting into the game or a friend. Every pause in the line is cut down to KEEP seconds.
To leave something out, such as a false start, give the good parts: "2260.2-2261.3 + 2262.5-2266.3". Seconds are seconds of the recording. Nothing is sped up or made up.
Writes voice.wav and voice.json, for `voice` in edit.json, and says how well the words match the sound. `comms` takes the line from Discord. Runs with the .venv of the voiceover skill."""
import json, subprocess, sys, wave
from pathlib import Path
import numpy as np

SR = 48000
KEEP = .09              # seconds of a pause that stay: about what is between two words said in one breath
STEP, FADE = SR // 100, int(.012 * SR)

def speech(a):
    """[(start, end)] in samples of what is said in a mono sound: 30 dB under the loudest is quiet. The end of a word is softer than its start, so it gets more room"""
    e = np.array([np.sqrt((a[i:i + STEP] ** 2).mean()) for i in range(0, len(a), STEP)]); loud = np.flatnonzero(e > max(e.max() / 32, 1e-5)); out = []
    for i in loud:
        s, t = max(0, (i - 2) * STEP), min(len(a), (i + 5) * STEP)
        if out and s - out[-1][1] <= KEEP * SR: out[-1][1] = t
        else: out.append([s, t])
    return [tuple(x) for x in out]

def join(parts):
    """The sounds after each other, with their pauses cut down to KEEP and no click where they meet"""
    out = [np.zeros(int(.1 * SR), np.float32)]
    for a in parts:
        for s, t in speech(a):
            x = a[s:t].copy(); n = min(FADE, len(x) // 2); x[:n] *= np.linspace(0, 1, n); x[len(x) - n:] *= np.linspace(1, 0, n); out += [x, np.zeros(int(KEEP * SR), np.float32)]
    return np.concatenate(out).astype(np.float32)

def sound(file, s, e): return np.frombuffer(subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', str(s), '-t', str(e - s), '-i', str(file), '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True, check=True).stdout, np.float32)

def main(work, folder, when, words, track='mic'):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'voiceover'))
    from fit import aligner, torchaudio, torch                                 # here, because it is slow and the tests do without. It has a common.py of its own
    from align import spoken
    times = [[float(x) for x in p.split('-')] for p in when.split('+')]; parts = [sound(Path(work) / f'{track}.m4a', s, e) for s, e in times]
    a = join(parts); said = words.split(); found = aligner()(torchaudio.functional.resample(torch.from_numpy(a), SR, 16000).numpy(), 0, len(a) / SR, [spoken(w) for w in said])
    out = Path(folder); out.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out / 'voice.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(a, -1, 1) * 32767).astype('<i2').tobytes())
    line = dict(start=0, end=round(len(a) / SR, 3), text=words, words=[[round(float(s), 3), round(float(e), 3), w] for (s, e, _), w in zip(found, said)])
    (out / 'voice.json').write_text(json.dumps([line], ensure_ascii=False), encoding='utf-8')
    print(f'{times[-1][1] - times[0][0]:.1f} s is now {len(a) / SR:.1f} s'); [print(f'{s:.2f}-{e:.2f} {score:.2f} {w}') for (s, e, score), w in zip(found, said)]

if __name__ == '__main__': sys.stdout.reconfigure(encoding='utf-8'); main(*sys.argv[1:])
