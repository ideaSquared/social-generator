"""effects.py <folder>: crash.wav, blast.wav and fire.wav, for `sfx` in an edit. Made here from noise, so they are nobody's. Run with .venv.
Nobody can hear them for the owner: ask them to listen. An engine or a gun comes from the game's own sound in the recording: general.m4a in the work folder."""
import sys, wave
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000
def times(s): return (np.arange(int(s * SR)) / SR)[:, None]
def low(x, f): return sosfilt(butter(3, f, fs=SR, output='sos'), x, axis=0)
def band(x, a, b): return sosfilt(butter(2, [a, b], 'band', fs=SR, output='sos'), x, axis=0)

def effects():
    """{name: [samples, 2]}, the same every time"""
    r = np.random.default_rng(7); noise = lambda s: r.standard_normal((int(s * SR), 2)); out = {}
    t = times(.9); x = noise(.9) * np.exp(-t * 26) * 1.2 + band(noise(.9), 300, 2600) * np.exp(-t * 9) * 2.2
    for f in r.uniform(180, 3400, 26): x += np.sin(2 * np.pi * f * t + r.uniform(0, 6)) * np.exp(-t * r.uniform(9, 30)) * r.uniform(.05, .28)          # bent metal
    for _ in range(60): a = int(r.uniform(.03, .6) * SR); k = t[:len(t) - a]; x[a:] += np.sin(2 * np.pi * r.uniform(3800, 9500) * k) * np.exp(-k * r.uniform(50, 160)) * r.uniform(.03, .14) * r.uniform(.3, 1, 2)          # glass
    out['crash'] = x; t = times(2.6)
    x = np.sin(2 * np.pi * np.cumsum(34 + 75 * np.exp(-t * 7), axis=0) / SR) * np.exp(-t * 2.6) * 1.5 + low(noise(2.6), 900) * np.exp(-t * 3.2) * 5 + low(noise(2.6), 170) * np.exp(-t * 1.5) * 9 + band(noise(2.6), 900, 5000) * np.exp(-t * 14) * 1.3
    out['blast'] = x * np.minimum(1, t / .004) * np.minimum(1, (2.6 - t) / .5); t = times(2.4)
    w = low(r.standard_normal((len(t), 1)), 6); w = .6 + .4 * w / np.abs(w).max(); x = low(noise(2.4), 420) * w * 2 + band(noise(2.4), 900, 3500) * w * .12
    for _ in range(70): a = int(r.uniform(0, 2.3) * SR); k = t[:min(len(t) - a, 1500)]; x[a:a + len(k)] += r.standard_normal((len(k), 1)) * np.exp(-k * r.uniform(300, 900)) * r.uniform(.1, .6)          # crackle
    out['fire'] = x * np.minimum(1, np.minimum(t / .3, (2.4 - t) / .4))
    for n, x in out.items(): x = np.tanh(x / np.abs(x).max() * 1.5); out[n] = x / np.abs(x).max() * .89
    return out

if __name__ == '__main__':
    d = Path(sys.argv[1]); d.mkdir(parents=True, exist_ok=True)
    for n, x in effects().items():
        with wave.open(str(d / f'{n}.wav'), 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype('<i2').tobytes())
        print(d / f'{n}.wav')
