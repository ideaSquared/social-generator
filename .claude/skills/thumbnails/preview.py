"""python preview.py FOLDER PICTURE ...    shrinks finished pictures to JPGs under YouTube's 2 MB in FOLDER, and makes preview.png there: each at half, phone and sidebar size"""
import pathlib, sys
from PIL import Image
to = pathlib.Path(sys.argv[1]); to.mkdir(parents=True, exist_ok=True); pics = [pathlib.Path(p) for p in sys.argv[2:]]; sheet = Image.new("RGB", (656 * len(pics) + 16, 596), "#0f0f0f")
for i, p in enumerate(pics):
    im = Image.open(p).convert("RGB"); jpg = to / (p.stem + ".jpg"); im.save(jpg, quality=93, subsampling=0); size = jpg.stat().st_size / 1e6; print(jpg.name, im.size, f"{size:.2f} MB", "TOO BIG: YouTube's limit is 2 MB" if size > 2 else "")
    x = 16 + 656 * i; sheet.paste(im.resize((640, 360), 1), (x, 16)); sheet.paste(im.resize((320, 180), 1), (x, 400)); sheet.paste(im.resize((168, 94), 1), (x + 340, 400)); sheet.paste("#000", (x + 262, 550, x + 314, 574))      # where YouTube puts the length
sheet.save(to / "preview.png")
