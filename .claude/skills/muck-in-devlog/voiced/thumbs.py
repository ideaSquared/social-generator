# YouTube thumbnails for the 0.5 devlog, 1280 x 720, drawn as HTML and photographed by headless Chrome.
#   python thumbs.py      thumbs/thumb-<name>.png (and the frames they use, in thumbs/frames/)
import os, subprocess, pathlib, tempfile, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(f"{HERE}/../../../.."))
import render                                            # for CHROME
import cut
OUT = f"{HERE}/thumbs"; FR = f"{OUT}/frames"
CREAM, ORANGE, MUD, GRASS = "#fff3e0", "#ff7a2f", "#2a1a0e", "#7cc04b"

FRAMES = {"hover": ("207", 1.2), "house-before": ("226/before-house", 1.0), "house-after": ("226/house", 1.0),
          "cow": ("227/before-animals", 1.2)}

CSS = f"""*{{margin:0;padding:0;box-sizing:border-box}} body{{width:1280px;height:720px;overflow:hidden;position:relative;background:#6fa0e6;
font-family:'Arial Black',sans-serif}}
.t{{position:absolute;color:{CREAM};-webkit-text-stroke:14px {MUD};paint-order:stroke fill;line-height:.92;letter-spacing:-1px;
text-shadow:0 8px 0 {MUD}}}
.o{{color:{ORANGE}}}
.tag{{position:absolute;left:34px;top:30px;background:{GRASS};color:{MUD};font-size:34px;padding:8px 20px 6px;border-radius:12px;
border:5px solid {MUD};transform:rotate(-3deg)}}
img.bg{{position:absolute}}
.lab{{position:absolute;top:28px;font-size:58px;-webkit-text-stroke:11px {MUD};paint-order:stroke fill;color:{CREAM}}}"""

def page(body):
    return f"<!doctype html><html><head><meta charset=utf-8><style>{CSS}</style></head><body>{body}</body></html>"

def f(name): return pathlib.Path(f"{FR}/{name}.png").resolve().as_uri()

THUMBS = {
    # The floating tractor, big, with an arrow at the gap under its wheels.
    "floats": page(f"""<img class=bg src="{f('hover')}" style="width:1500px;left:-190px;top:-10px">
<div class=tag>DEVLOG 0.5</div>
<div class=t style="right:40px;top:40px;font-size:96px;text-align:right">MY TRACTOR<br><span class=o style="font-size:150px">FLOATS?!</span></div>
<svg style="position:absolute;left:0;top:0" width="1280" height="720" viewBox="0 0 1280 720">
<g fill="none" stroke-linecap="round" stroke-linejoin="round">
<path d="M1010 330 C 990 480, 820 560, 610 548" stroke="{MUD}" stroke-width="30"/>
<path d="M655 505 L 600 548 L 660 590" stroke="{MUD}" stroke-width="30"/>
<path d="M1010 330 C 990 480, 820 560, 610 548" stroke="{ORANGE}" stroke-width="16"/>
<path d="M655 505 L 600 548 L 660 590" stroke="{ORANGE}" stroke-width="16"/></g></svg>"""),
    # The farmhouse, before and after, side by side.
    "rebuilt": page(f"""<div style="position:absolute;left:0;top:0;width:640px;height:720px;overflow:hidden"><img class=bg src="{f('house-before')}" style="width:1400px;left:-400px;top:-60px"></div>
<div style="position:absolute;left:640px;top:0;width:640px;height:720px;overflow:hidden"><img class=bg src="{f('house-after')}" style="width:1500px;left:-240px;top:-110px"></div>
<div style="position:absolute;left:634px;top:0;width:12px;height:720px;background:{MUD}"></div>
<div class=lab style="left:30px">BEFORE</div><div class="lab o" style="right:30px;color:{ORANGE}">AFTER</div>
<div class=t style="left:0;right:0;bottom:36px;text-align:center;font-size:112px">WE BUILT IT <span class=o>TWICE</span></div>"""),
    # The cow that was taller than the farmer.
    "cow": page(f"""<img class=bg src="{f('cow')}" style="width:1600px;left:-160px;top:-200px">
<div class=tag>DEVLOG 0.5</div>
<div class=t style="left:40px;bottom:40px;font-size:96px">THE COW WAS<br><span class=o style="font-size:140px">TALLER</span></div>"""),
}

if __name__ == "__main__":
    os.makedirs(FR, exist_ok=True)
    for name, (c, t) in FRAMES.items():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", cut.path(c, "wide"), "-frames:v", "1", f"{FR}/{name}.png"], check=True)
    tmp = tempfile.mkdtemp()
    for name, html in THUMBS.items():
        hp = f"{tmp}/{name}.html"; open(hp, "w", encoding="utf-8").write(html)
        png = f"{OUT}/thumb-{name}.png"
        subprocess.run([render.CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        "--force-device-scale-factor=1", f"--user-data-dir={tmp}/profile", "--window-size=1280,720",
                        "--virtual-time-budget=2000", f"--screenshot={png}", pathlib.Path(hp).resolve().as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        print(png)
