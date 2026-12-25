# YouTube thumbnails, 1280 x 720, drawn as HTML and photographed by Chrome. Copy this file into the video's folder and change THUMBS.
#   python thumbs.py      thumbs/thumb-<name>.png, and thumbs/preview.png with each one at phone and sidebar size
# Pictures go in thumbs/frames/. The three here are the 0.6 devlog's, as an example.
import os, pathlib, subprocess, sys, tempfile
from PIL import Image
HERE = pathlib.Path(__file__).resolve().parent; OUT = HERE / "thumbs"; FR = OUT / "frames"
REPO = next(p for p in HERE.parents if (p / "render.py").exists()); sys.path.insert(0, str(REPO))
from render import CHROME

INK = "#1c1009"
CSS = f"""*{{margin:0;padding:0;box-sizing:border-box}} body{{width:1280px;height:720px;overflow:hidden;position:relative;background:#f0f;font-family:'Arial Black',sans-serif}}
img{{position:absolute}} .cut{{filter:drop-shadow(5px 0 0 #fff) drop-shadow(-5px 0 0 #fff) drop-shadow(0 -5px 0 #fff) drop-shadow(0 10px 18px rgba(20,10,0,.45))}}
.big{{position:absolute;color:#fff;-webkit-text-stroke:26px {INK};paint-order:stroke fill;line-height:.9;letter-spacing:-4px;z-index:5;white-space:nowrap;filter:drop-shadow(0 9px 0 {INK})}}
.y{{color:#ffd91f}}
.box{{position:absolute;background:#fff;color:{INK};border:9px solid {INK};border-radius:30px;text-align:center;box-shadow:0 14px 0 rgba(28,16,9,.55);z-index:4}}
.btn{{position:absolute;background:#ee2b22;color:#fff;border:8px solid {INK};border-radius:24px;box-shadow:inset 0 -14px 0 rgba(0,0,0,.2)}}"""
CURSOR = f'<svg viewBox="0 0 24 24" style="position:absolute;left:800px;top:300px;width:260px;z-index:6;filter:drop-shadow(0 8px 6px rgba(0,0,0,.4))"><path d="M4 2 L4 19 L8.6 15 L11.6 22 L14.8 20.6 L11.8 13.9 L18 13.5 Z" fill="#fff" stroke="{INK}" stroke-width="1.3" stroke-linejoin="round"/></svg>'

def src(name):
    p = FR / f"{name}.png"; assert p.exists(), f"missing {p}"; return p.as_uri()
def bg(name, zoom=1.0, x=0, y=0):
    """The scene behind. The page is bright pink underneath, so a gap at an edge shows."""
    return f'<img src="{src(name)}" style="width:{1280 * zoom:.0f}px;left:{x}px;top:{y}px;filter:saturate(1.3) contrast(1.06)">'
def cutout(name, left, top, width, z=2):
    """A character on a clear background (pose-characters), with a white edge so it stands off the scene."""
    return f'<img class=cut src="{src(name)}" style="left:{left}px;top:{top}px;width:{width}px;z-index:{z}">'

THUMBS = {
    "1-oops": lambda: bg("bg-A", 1.12, -20, -70) + cutout("f-A", -170, -20, 940) + '<div class="big y" style="right:40px;top:44px;font-size:196px;transform:rotate(-4deg)">OOPS</div>',
    "2-delete": lambda: bg("bg-B", 1.25, -130, -178) + '<div class=box style="left:250px;top:44px;width:780px;height:370px"><div style="font-size:82px;line-height:1;margin-top:34px;letter-spacing:-3px">ARE YOU SURE?</div>'
                '<div class=btn style="left:95px;top:150px;width:572px;height:172px;font-size:116px;line-height:146px;letter-spacing:-3px">DELETE</div></div>' + CURSOR,
    "3-who": lambda: bg("bg-C", 1.45, -190, -322) + cutout("f-C1", -100, 200, 640) + cutout("f-C3", 745, 200, 640) + cutout("f-C4", 325, 185, 700, z=3)
             + '<div class=big style="left:0;right:0;top:26px;text-align:center;font-size:138px">WHO DID <span class=y>THIS?</span></div>',
}

def main():
    made = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for name, body in THUMBS.items():
            page = pathlib.Path(tmp, name + ".html"); png = OUT / f"thumb-{name}.png"
            page.write_text(f"<!doctype html><meta charset=utf-8><style>{CSS}</style><body>{body()}</body>", encoding="utf-8")
            subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--force-device-scale-factor=1", f"--user-data-dir={tmp}/profile",
                            "--window-size=1280,720", "--virtual-time-budget=2000", f"--screenshot={png}", page.as_uri()], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            im = Image.open(png).convert("RGB"); made.append(im); size = png.stat().st_size / 1e6
            pink = any(im.getpixel((x, y)) == (255, 0, 255) for x in range(0, 1280, 8) for y in (0, 719)) or any(im.getpixel((x, y)) == (255, 0, 255) for y in range(0, 720, 8) for x in (0, 1279))
            print(f"{png.name}  {size:.2f} MB" + ("  TOO BIG: YouTube's limit is 2 MB" if size > 2 else "") + ("  GAP: the background does not reach an edge" if pink else ""))
    sheet = Image.new("RGB", (656 * len(made) + 16, 640), "#0f0f0f")
    for i, im in enumerate(made):
        x = 16 + 656 * i; sheet.paste(im.resize((640, 360), 1), (x, 16)); sheet.paste(im.resize((320, 180), 1), (x, 400)); sheet.paste(im.resize((168, 94), 1), (x + 340, 400))
        sheet.paste("#000", (x + 262, 550, x + 314, 574))      # where YouTube puts the length
    sheet.save(OUT / "preview.png")

if __name__ == "__main__": main()
