"""Is this footage smooth? Prints the share of repeated frames and the longest freeze. Needs numpy: run with .venv/Scripts/python.exe.
    smooth.py <clip.mp4> ...
Run it on the game clips before rendering. A finished video always has still parts (the diagrams), so its numbers mean less."""
import subprocess, sys
import numpy as np

for f in sys.argv[1:]:
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-vf', 'fps=30,scale=180:320,format=gray', '-f', 'rawvideo', '-'], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 320 * 180).astype(int)
    same, run, longest = np.abs(np.diff(frames, axis=0)).mean(1) < .05, 0, 0
    for s in same:
        run = run + 1 if s else 0
        longest = max(longest, run)
    print(f'{f}: {len(frames) / 30:.1f}s, {same.mean():.0%} repeated, longest freeze {longest / 30:.1f}s', '<- LAGGY' if same.mean() > .1 or longest > 15 else '')
