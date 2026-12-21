# Cleans up the voice the way a studio would, and makes every recording sound like the same one: vo/VO-<n>.clean.wav.
#   python clean.py      after a new recording has its words.json and align.py has run; vo.py then uses these files
# In order: repair clipped peaks, cut rumble under 70 Hz, light noise reduction, tone matched to VO-1, gentle
# compression under 5 kHz, and one level. Brightening or compressing the S sounds lifted them 8 to 11 dB
# and made them harsh, so from 5 kHz up nothing is raised, compressed or de-essed. Tone and level are measured over the takes in use.
import os, subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import vo

SR = 48000
BANDS = [100, 160, 250, 400, 630, 1000, 1600, 2500, 4000, 6300, 10000, 14000]
CURVE = [1, 1, .5, 0, 0, 0, 0, 0, 0, 0, 0, 0]                # dB on top of VO-1's own tone: a touch of warmth, nothing brighter
TOP = 0                                                    # dB, the most anything from 5 kHz up is raised: more sharpens or smears the S
MOST = 6                                                     # dB, the most a band is ever moved
FLOOR = -78                                                  # dB, the room noise every recording is brought down towards
LEVEL = -20                                                  # dB RMS of the voiced parts, before and after compression

def run(a, chain):
    out = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", chain, "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"],
                         input=a.astype("<f4").tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32)

def spoken(a, segs):
    """Windows of the takes in use that hold voice, not pauses."""
    w = np.concatenate([a[int(x * SR):int(z * SR)] for x, z in segs]); w = w[:len(w) // 4096 * 4096].reshape(-1, 4096)
    e = (w ** 2).mean(1); return w[e > e.max() / 1000]
def level(a, segs): return 10 * np.log10((spoken(a, segs) ** 2).mean())
def quieten(a, most):
    """Noise reduction from the room's own sound: learnt from the quietest tenth of the recording, taken off by up to most dB."""
    n, hop = 2048, 512; win = np.sqrt(np.hanning(n + 1)[:n]).astype(np.float32)
    a = np.pad(a, (n, n + hop)); count = (len(a) - n) // hop + 1; at = np.arange(count) * hop
    frames = np.lib.stride_tricks.sliding_window_view(a, n)[::hop]
    e = np.concatenate([(frames[i:i + 4000] ** 2).mean(1) for i in range(0, count, 4000)])
    live = np.flatnonzero(e > 1e-10); quiet = live[np.argsort(e[live])[:len(live) // 10]]
    room = (np.abs(np.fft.rfft(frames[np.sort(quiet)] * win)) ** 2).mean(0)
    out, low, before = np.zeros(len(a), np.float32), 10 ** (-most / 20), None
    for i in range(0, count, 4000):
        S = np.fft.rfft(frames[i:i + 4000] * win); p = np.abs(S) ** 2
        k = np.ones(5) / 5; p = np.apply_along_axis(np.convolve, 1, p, k, "same")          # over neighbouring pitches, so no warble
        g = np.sqrt(np.clip(1 - 2.5 * room / (p + 1e-20), low ** 2, 1))
        for j in range(len(g)):                                                             # opens at once, closes over about 60 ms
            if before is not None: g[j] = np.maximum(g[j], before * .84)
            before = g[j]
        y = np.fft.irfft(S * g) * win / 2
        for j in range(len(y)): out[at[i + j]:at[i + j] + n] += y[j]
    return out[n:-(n + hop)]
def noise(a):
    """The room: how loud the quietest tenth of the recording is."""
    w = a[:len(a) // 2400 * 2400].reshape(-1, 2400); e = 10 * np.log10((w ** 2).mean(1) + 1e-12)
    return float(np.percentile(e[e > -105], 10))
def tone(a, segs):
    p = (np.abs(np.fft.rfft(spoken(a, segs) * np.hanning(4096))) ** 2).mean(0); f = np.fft.rfftfreq(4096, 1 / SR)
    t = np.array([10 * np.log10(p[(f >= c / 1.26) & (f < c * 1.26)].sum()) for c in BANDS])
    return t - 10 * np.log10(p[f > 80].sum())
def below(a, lo, hi):
    """The part of a under lo Hz, fading to nothing at hi."""
    n = 2 ** int(np.ceil(np.log2(len(a) + SR))); f = np.fft.rfftfreq(n, 1 / SR)
    return np.fft.irfft(np.fft.rfft(a, n) * np.interp(f, [lo, hi], [1, 0]), n)[:len(a)].astype(np.float32)
def late(a, b):
    """Samples b lags a by, so no step shifts the words from their captions."""
    n = 2 ** int(np.ceil(np.log2(2 * len(a)))); c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n))); k = int(np.argmax(c)); return -(k - n if k > n // 2 else k)

if __name__ == "__main__":
    words = vo.load_words(); bl = vo.blocks(); vo.align(bl, words)
    def first(k):                # everything up to the tone, which needs VO-1's first
        raw = vo.read(vo.VOS[k] + ".wav", SR)
        segs = [(x - vo.offset(k), z - vo.offset(k)) for b in bl if b["take"] and b["pickup"] == k for x, z in vo.pieces(b, words)]
        if np.abs(raw).max() > .4975:       # clipped (mono is half the one live channel): repaired once, it is slow
            if not os.path.exists(vo.VOS[k] + ".declip.wav"):
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vo.VOS[k] + ".wav", "-af", "pan=mono|c0=.5*c0+.5*c1,adeclip", "-ar", str(SR), "-c:a", "pcm_f32le", vo.VOS[k] + ".declip.wav"], check=True)
            a = vo.read(vo.VOS[k] + ".declip.wav", SR)
        else: a = raw
        a = run(a, "highpass=f=70")
        a = a * 10 ** ((LEVEL - level(a, segs)) / 20)
        floor = noise(a)
        return raw, segs, quieten(a, np.clip(floor - FLOOR, 6, 12)), floor
    vo.pieces(next(b for b in bl if b["take"]), words); [vo.offset(k) for k in range(len(vo.VOS) + 1)]     # fill vo's caches before the threads
    with ThreadPoolExecutor(3) as p: ready = list(p.map(first, range(len(vo.VOS))))
    target = None
    for v, (raw, segs, a, floor) in zip(vo.VOS, ready):
        t = tone(a, segs)
        if target is None: target = t + CURVE
        eq = np.clip(target - t, -MOST, [TOP if f > 5000 else MOST for f in BANDS]); eq -= np.average(eq, weights=10 ** (t / 10))
        a = run(a, "firequalizer=zero_phase=on:gain_entry='" + ";".join(f"entry({f},{g:.2f})" for f, g in zip(BANDS, eq)) + "'")
        a = a * 10 ** ((LEVEL - level(a, segs)) / 20)
        low = below(a, 4500, 6000); high = a - low      # the S sounds are left out of the compression, which would lift them
        low = run(low, "acompressor=threshold=-24dB:ratio=2.2:attack=15:release=180:knee=6")
        a = low * 10 ** ((LEVEL - level(low, segs)) / 20) + high
        a = a * 10 ** ((LEVEL - level(a, segs)) / 20)
        a = run(a, "alimiter=limit=0.8:level=disabled")
        lag = late(raw, a); a = np.roll(np.pad(a, (0, max(0, len(raw) - len(a))))[:len(raw)], -lag)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s24le", v + ".clean.wav"], input=a.astype("<f4").tobytes(), check=True)
        print(v[-4:], f"room noise {floor:.0f} dB, now {noise(a):.0f} | tone moved by", " ".join(f"{f}:{g:+.1f}" for f, g in zip(BANDS, eq)), f"| shifted back {lag} samples, now {late(raw, a)}")
