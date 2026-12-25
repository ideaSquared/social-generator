"""Counts bright flashes in a video: python flashes.py <video>. More than 3 in any second can give somebody a seizure. Cuts to a brighter shot count too. Exits with 1 when there are too many."""
import subprocess, sys
import numpy as np
W, H, FPS = 54, 96, 60
x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", f"fps={FPS},scale={W}:{H},format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout, np.uint8).reshape(-1, H, W) / 255
light = x ** 2.2; ups = []
for i in range(3, len(x)):          # a quarter of the picture gets a tenth brighter within 3 frames
    if ((light[i] - light[i - 3]) > .1).mean() > .25 and (not ups or i - ups[-1] > 6): ups.append(i)
most = max((sum(u <= v < u + FPS for v in ups) for u in ups), default=0)
print(f"{len(x)} frames, flashes at", [round(u / FPS, 2) for u in ups]); print(f"most in one second: {most}", "TOO MANY" if most > 3 else "fine"); sys.exit(most > 3)
