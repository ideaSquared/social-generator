"""Looks for a cut or a jump that nobody planned: python cuts.py <video> <planned cut times, 3,4.5,6>. It finds single frames where the whole picture changes, and compares them with the plan.
Says JUMP for one inside a shot, and SHORT for a shot under .4 s. Exits with 1 when there is one."""
import subprocess, sys
import numpy as np
W, H, FPS = 54, 96, 60

def jumps(x):
    """Frames whose picture differs from the one before far more than those around it do."""
    d = np.abs(np.diff(x.astype(float), axis=0)).mean((1, 2)); out = []
    for i in range(len(d)):
        near = np.r_[d[max(0, i - 8):i], d[i + 1:i + 9]]
        if d[i] > 6 and d[i] > 6 * (np.median(near) + .3): out.append(i + 1)
    return out

def judge(found, planned, length):
    """What is wrong, in words. found and planned in seconds."""
    said = [f"JUMP at {t:.2f} s, inside a shot" for t in found if all(abs(t - p) > .05 for p in planned)]; edges = [0, *planned, length]
    return said + [f"SHORT: the shot at {a:.2f} s lasts {b - a:.2f} s" for a, b in zip(edges, edges[1:]) if b - a < .39]

if __name__ == "__main__":
    # the captions come and go in the lower part, so only the top 60 % counts
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", f"fps={FPS},crop=iw:ih*.6:0:0,scale={W}:{H},format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout, np.uint8).reshape(-1, H, W)
    planned = [float(t) for t in sys.argv[2].split(",") if t] if len(sys.argv) > 2 else []; said = judge([i / FPS for i in jumps(x)], planned, len(x) / FPS)
    print("\n".join(said) or "cuts: only the planned ones"); sys.exit(bool(said))
