"""Everything after the stills look right, in one go: films what is missing, builds the video, checks it.

    python .claude/skills/elevenlabs/make.py out/1-review/<name> [shot,shot]      run it in the background. Name shots to film them again; without names, those whose clip is missing or older than set.py

Every shot goes through the PC's render queue one by one, so that other projects can go in between. The build goes on the processor lane, beside the shots. Then it prints one report: words, loudness, flashes, overlaps, and a sheet of
frames (sheet.jpg) for you to look at. Exits with 1 when something is wrong. A clip from Unity that is not there yet, or in which something slides or jumps (unity-film skill), stops the build, not the filming."""
import ast, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'voice.py').is_file()); SKILLS = ROOT / '.claude/skills'; QUEUE = ROOT.parents[1] / 'tools/render-queue/render.py'
def sh(*cmd): return subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True, encoding='utf8', errors='replace', env={**os.environ, 'PYTHONUTF8': '1'})
def queued(name, minutes, *cmd, lane=()):
    if not QUEUE.is_file(): print('no render queue on this PC, running straight away:', name, flush=True); return sh(*cmd)
    return sh(sys.executable, QUEUE, *lane, '-n', name, '-m', round(minutes, 1), *cmd)
def stop(why, r): print(f'{why}\n{(r.stdout + r.stderr)[-1500:]}'); sys.exit(1)

here = (ROOT / sys.argv[1]).resolve(); at = here.relative_to(ROOT).as_posix(); title = here.name.replace('-', ' ').capitalize(); again = sys.argv[2].split(',') if len(sys.argv) > 2 else None
if (here / 'set.py').is_file():
    tree = ast.parse((here / 'set.py').read_text(encoding='utf8')); shots = next(n.value for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'SHOTS'); shots = {k.value: v.args[0].value for k, v in zip(shots.keys, shots.values)}
    for name, seconds in shots.items():
        clip = here / f'clips/{name}-tall.mp4'
        if name not in again if again else clip.is_file() and clip.stat().st_mtime > (here / 'set.py').stat().st_mtime: continue
        r = queued(f'{title}, {name}', seconds + .3, 'sh', SKILLS / 'blender-scenes/film.sh', f'{at}/set.py', name)
        if r.returncode: stop(f'FILMING {name} WENT WRONG', r)
        print('filmed', name, flush=True)
r = sh(sys.executable, SKILLS / 'unity-film/motion.py', here)
if r.returncode: stop('THE GAME FOOTAGE HAS FAULTS (see the unity-film skill)', r)
r = queued(f'{title}, build the video', .8, sys.executable, f'{at}/build.py', lane=['--cpu']); video = here / f'{here.name}-tall.mp4'
if r.returncode: stop('THE BUILD WENT WRONG', r)
wrong = ['words overlap'] if 'OVERLAPS' in r.stdout else []
with ThreadPoolExecutor(4) as pool:
    said = pool.submit(queued, f'{title}, check the words', .5, ROOT / '.venv/Scripts/python.exe', SKILLS / 'voiceover/hear.py', video); flash = pool.submit(queued, f'{title}, count the flashes', .5, sys.executable, SKILLS / 'blender-scenes/flashes.py', video, lane=['--cpu'])
    loud = pool.submit(sh, 'ffmpeg', '-hide_banner', '-i', video, '-af', 'ebur128=framelog=quiet', '-f', 'null', '-'); info = pool.submit(sh, 'ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'stream=width,height,avg_frame_rate,duration', '-of', 'csv=p=0', video)
    pool.submit(sh, 'ffmpeg', '-v', 'error', '-y', '-i', video, '-vf', 'fps=2,scale=200:-1,tile=11x5', '-frames:v', 1, here / 'sheet.jpg')
level = float(loud.result().stderr.split('I:')[-1].split('LUFS')[0])
if abs(level + 14) > 1.2: wrong.append('loudness')
if flash.result().returncode: wrong.append('flashes')
if not info.result().stdout.startswith('1080,1920,60/1'): wrong.append('size or frame rate')
print(r.stdout.replace('render.py: my turn\n', ''), said.result().stdout, flash.result().stdout, f'{level} LUFS   {info.result().stdout}', 'WRONG: ' + ', '.join(wrong) if wrong else 'numbers fine. Now look at sheet.jpg, and read the words above against the script', sep='\n'); sys.exit(bool(wrong))
