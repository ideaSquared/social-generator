# Two frames of one film, joined so one crumbles into the other in squares: "before" on the left, "after" on the right.
#   python ground.py <film.mp4> <before seconds> <after seconds> <out.png> [edge 0-1, default .55]
# The camera must not move between the two. If something changes in one frame, give times just before and after it: it prints how far apart the skies are.
import subprocess, sys
import numpy as np
from PIL import Image
film, t0, t1, out = sys.argv[1:5]; edge = float(sys.argv[5]) if len(sys.argv) > 5 else .55; W, H, SQ = 1920, 1080, 40
def frame(t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", t, "-i", film, "-frames:v", "1", "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3)
a, b = frame(t0), frame(t1)
print(f"top quarter differs by {np.abs(a[:H // 4].astype(int) - b[:H // 4]).mean():.1f} (above about 3 the camera moved)")
y, x = np.mgrid[0:H // SQ, 0:W // SQ]
p = ((x + .5) * SQ - edge * W + .3 * ((y + .5) * SQ - H / 2)) / 480 + .5
gone = np.kron((np.random.default_rng(4).random(p.shape) < p).astype(np.uint8), np.ones((SQ, SQ), np.uint8))
Image.fromarray(np.where(gone[..., None] > 0, b, a)).save(out)
