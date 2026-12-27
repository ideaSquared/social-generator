import subprocess
import numpy as np

def read(f, rate, chain='anull'):
    """A recording as mono: the louder channel, because some microphones only fill one."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f), '-ac', '2', '-af', chain, '-ar', str(rate), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.float32).reshape(-1, 2)
    return a[:, int((a ** 2).mean(0).argmax())].copy()

def sound(a, rate, hop=.02, under=30):
    """[(start, end)] of the parts within `under` dB of the loud ones, joined over gaps of 0.25 s."""
    n = int(hop * rate); e = 10 * np.log10((a[:len(a) // n * n].reshape(-1, n) ** 2).mean(1) + 1e-12)
    out = []
    for i in np.flatnonzero(e > np.percentile(e, 95) - under):
        t = i * hop
        if out and t - out[-1][1] < .25: out[-1][1] = t + hop
        else: out.append([t, t + hop])
    return out

def quiet(loud, x, y):
    """The longest stretch without sound between x and y. The word times cannot be trusted for this: a number, such as 15, comes out far too short."""
    best, t = 0, x
    for s, e in loud:
        if e > x and s < y: best, t = max(best, s - t), max(t, e)
    return max(best, y - t)
