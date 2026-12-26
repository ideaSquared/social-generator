"""python split.py P OUT.png    P-before.png on the left, P-after.png on the right, a leaning white line between, P-words.png on top"""
import sys
from PIL import Image, ImageDraw
pre, out = sys.argv[1:]; a, b, w = (Image.open(f"{pre}-{n}.png") for n in ("before", "after", "words")); W, H = a.size; k = 3; lean = .055
t, u = (W * k * (.5 + s * lean) for s in (1, -1)); half, line = (Image.new("L", (W * k, H * k), 0) for _ in range(2))
ImageDraw.Draw(half).polygon([(0, 0), (t, 0), (u, H * k), (0, H * k)], fill=255); ImageDraw.Draw(line).line([(t + 3, -9), (u - 3, H * k + 9)], fill=255, width=int(W * k * .009))
im = Image.composite(a.convert("RGB"), b.convert("RGB"), half.resize((W, H), 1)); im.paste("#fff", (0, 0), line.resize((W, H), 1)); im.paste(w.convert("RGB"), (0, 0), w.getchannel("A")); im.save(out)
