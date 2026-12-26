"""Is the game footage that a video uses good? python motion.py out/1-review/<name>. make.py in the elevenlabs skill asks before every build, and stops when it is not.
A clip from clips/field that build.py names must have been watched by guard.cs since it was filmed (motion.txt says "fine"), and must have no jump in it (cuts.py).
A fault that you have looked at and that is meant gets a line in field.cs, with the reason:      // motion ok: <take> <why>"""
import re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

def jump(clip):
    """What cuts.py says of one clip, or nothing."""
    r = subprocess.run([sys.executable, str(Path(__file__).with_name("cuts.py")), str(clip)], capture_output=True, text=True)
    return "" if r.returncode == 0 else (r.stdout.strip() or r.stderr.strip()[-200:]).replace("\n", ", ")

def faults(here, jump=jump):
    """One line for each thing that is wrong; empty when all is well."""
    here = Path(here); field = here / "clips/field"; build = here / "build.py"
    if not field.is_dir() or not build.is_file(): return []
    text = build.read_text(encoding="utf8"); script = here / "field.cs"; note = field / "motion.txt"
    used = [c for c in sorted(field.glob("*-tall.mp4")) if re.search(r"['\"/]" + re.escape(c.name[:-9]) + r"['\"]", text)]
    fine = set(re.findall(r"//\s*motion ok:\s*(\S+)[ \t]+\S", script.read_text(encoding="utf8"))) if script.is_file() else set()
    said = {}
    for line in note.read_text(encoding="utf8").splitlines() if note.is_file() else []:
        take, _, what = line.partition("  "); said.setdefault(take, []).append(what.strip())
    out = []
    with ThreadPoolExecutor(4) as pool: jumps = list(pool.map(jump, used))
    for clip, cut in zip(used, jumps):
        take = clip.name[:-9]
        if take in fine: continue
        if take not in said or clip.stat().st_mtime > note.stat().st_mtime + 5: out.append(f"{take}  NOT CHECKED: film it with take.sh, which watches how things move")
        else: out += [f"{take}  {what}" for what in said[take] if not what.startswith("fine")]
        if cut: out.append(f"{take}  {cut}")
    return out

if __name__ == "__main__":
    found = faults(sys.argv[1]); print("\n".join(found) or "game footage: nothing slides, jumps or is greyed out"); sys.exit(bool(found))
