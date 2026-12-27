"""Clean a recording, cut out the takes in said.txt and find every word in them.
    <venv>/python fit.py <recording> [<reference recording>]      reads said.txt beside it, writes voice.wav and voice.json there
said.txt has a line for each line of the script, in order: `16.2-18.4 + 22.6-25.0 | One of you owns the farm, + but that does not mean ...`
The words are the ones that were SAID. A + joins two takes. An empty line is a new picture (drawing videos only)."""
import json, re, subprocess, sys, wave
from pathlib import Path
import numpy as np, torch, torchaudio
from common import quiet, read, sound

SR = 48000
BANDS = [100, 160, 250, 400, 630, 1000, 1600, 2500, 4000, 6300, 10000, 14000]
LONGEST = .45           # seconds: a longer pause inside a line is cut down to about this
BETWEEN, PICTURE = .35, .7      # seconds between lines, and before a new picture

def run(a, chain):
    out = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', '-af', chain, '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-'],
                         input=a.astype('<f4').tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).copy()
def voiced(a):
    w = a[:len(a) // 4096 * 4096].reshape(-1, 4096); e = (w ** 2).mean(1); return w[e > e.max() / 1000]
def level(a): return 10 * np.log10((voiced(a) ** 2).mean())
def tone(a):
    p = (np.abs(np.fft.rfft(voiced(a) * np.hanning(4096))) ** 2).mean(0); f = np.fft.rfftfreq(4096, 1 / SR)
    return np.array([10 * np.log10(p[(f >= c / 1.26) & (f < c * 1.26)].sum() / p[f > 80].sum()) for c in BANDS])
def below(a, lo, hi):
    f = np.fft.rfftfreq(len(a), 1 / SR); return np.fft.irfft(np.fft.rfft(a) * np.interp(f, [lo, hi], [1, 0]), len(a)).astype(np.float32)

def clean(file, like):
    """Nothing from 5 kHz up is ever raised, compressed or de-essed: that makes the S sounds harsh. The low mids are not cut: that sounds tinny."""
    raw = read(file, SR); clipped = int((np.abs(raw) > .995).sum())
    a = read(file, SR, 'adeclip') if clipped else raw
    a = run(a, 'highpass=f=70,afftdn=nr=8:nf=-60')
    if like:
        t = tone(a); eq = np.clip(tone(read(like, SR)) - t, [-1.5 if f > 5000 else -6 for f in BANDS], [0 if f > 5000 else 6 for f in BANDS]); eq -= np.average(eq, weights=10 ** (t / 10))
        eq[-3:] = np.minimum(eq[-3:], 0)
        a = run(a, "firequalizer=zero_phase=on:gain_entry='" + ';'.join(f'entry({f},{g:.2f})' for f, g in zip(BANDS, eq)) + "'")
        print('tone moved by', ' '.join(f'{f}:{g:+.1f}' for f, g in zip(BANDS, eq)))
    a = a * 10 ** ((-20 - level(a)) / 20); low = below(a, 4500, 6000); high = a - low; was = level(low)
    low = run(low, 'acompressor=threshold=-24dB:ratio=2.2:attack=15:release=180:knee=6')[:len(high)]
    a = run(low * 10 ** ((was - level(low)) / 20) + high[:len(low)], 'alimiter=limit=0.8:level=disabled')
    a = np.pad(a, (0, max(0, len(raw) - len(a))))[:len(raw)]
    n = 2 ** 20; x, y = (np.pad(v, (0, max(0, n - len(v))))[:n] for v in (raw, a))      # no filter may move the words
    c = np.fft.irfft(np.fft.rfft(y) * np.conj(np.fft.rfft(x))); k = int(np.argmax(c)); a = np.roll(a, -(k - n if k > n // 2 else k))
    hiss = tone(a)[-3:] - tone(raw)[-3:]
    print(f'{clipped} clipped samples repaired | above 5 kHz against the raw recording: ' + ' '.join(f'{h:+.1f}' for h in hiss) + ' dB (keep within about 2)')
    return a

def aligner():
    b = torchaudio.pipelines.MMS_FA; m, tok, al = b.get_model(with_star=True), b.get_tokenizer(), b.get_aligner()
    def place(a16, t0, t1, words):
        wav = torch.from_numpy(a16[int(max(0, t0) * 16000):int(t1 * 16000)].copy())[None]
        with torch.inference_mode(): em, _ = m(wav)
        toks = ['*'] + [t for w in words for t in (re.sub(r"[^a-z']", '', w.lower().replace('\u2019', "'")) or '*', '*')]
        k = wav.shape[1] / em.shape[1] / 16000; t0 = max(0, t0)
        return [(t0 + s[0].start * k, t0 + s[-1].end * k, float(np.mean([x.score for x in s]))) for s in al(em[0], tok(toks))[1::2]]
    return place

def main():
    sys.stdout.reconfigure(encoding='utf-8')
    file = Path(sys.argv[1]); like = sys.argv[2] if len(sys.argv) > 2 else None
    a, a16, place = clean(file, like), read(file, 16000), aligner()
    loud = sound(a16, 16000, under=38)
    out, lines, gap, unsure = [np.zeros(int(.2 * SR), np.float32)], [], 0, []
    at = lambda: sum(map(len, out)) / SR
    for row in (file.parent / 'said.txt').read_text(encoding='utf-8').strip().split('\n'):
        if not row.strip(): gap = PICTURE; continue
        when, text = row.split('|', 1)
        parts, spans = [p.strip() for p in text.split(' + ')], [tuple(map(float, s.split('-'))) for s in when.split('+')]
        assert len(parts) == len(spans), row
        if lines: out.append(np.zeros(int((gap or BETWEEN) * SR), np.float32))
        gap, start, words = 0, at(), []
        for part, (t0, t1) in zip(parts, spans):
            w = part.split(); got = place(a16, t0 - .15, t1 + .25, w); unsure += [(s, x, part) for (_, _, s), x in zip(got, w)]
            i = 0
            while i < len(w):                          # a run of words with no long pause in it
                j = i
                while j + 1 < len(w) and quiet(loud, got[j][1], got[j + 1][0]) <= LONGEST: j += 1
                x, y = got[i][0] - .07, got[j][1] + .1
                y = min(max([y] + [e + .05 for s, e in loud if s < got[j][1] < e]), y + .35, got[j + 1][0] - .05 if j + 1 < len(w) else t1 + .4)    # the tail of the last word
                if words and not i: out.append(np.zeros(int(.12 * SR), np.float32))
                if j + 1 < len(w): y = min(y + LONGEST - .17, got[j + 1][0] - .07)      # the room goes on through the pause: silence sounds like a dropped call
                here = at(); cut = a[int(max(0, x) * SR):int(y * SR)].copy(); n = int(.012 * SR)
                cut[:n] *= np.linspace(0, 1, n); cut[-n:] *= np.linspace(1, 0, n); out.append(cut)
                words += [[round(here + g[0] - max(0, x), 3), round(here + g[1] - max(0, x), 3), v] for g, v in zip(got[i:j + 1], w[i:j + 1])]
                i = j + 1
        lines.append({'text': ' '.join(parts), 'start': round(start, 3), 'end': round(at(), 3), 'words': words})
    out.append(np.zeros(int(.2 * SR), np.float32)); v = np.concatenate(out)
    with wave.open(str(file.parent / 'voice.wav'), 'wb') as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes((np.clip(v, -1, 1) * 32767).astype('<i2').tobytes())
    (file.parent / 'voice.json').write_text(json.dumps(lines, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(lines)} lines, {len(v) / SR:.1f} s. Least sure: ' + ', '.join(f'{x} {s:.2f}' for s, x, _ in sorted(unsure)[:6]))

if __name__ == '__main__': main()
