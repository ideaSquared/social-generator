"""python face.py RENDER FACE OUT SIZE X [eyes] [legs]   SIZE: photo height as a share of the picture. X: where the middle of the photo goes, as a share of the width.
eyes: keep small bright orange things, such as glowing lenses, orange.
legs: the people are whole, so the floor stays light enough to see their legs.   Photo behind the words, blue edge light on it, glow on everything bright and orange."""
import sys
import numpy as np
from PIL import Image, ImageFilter
render, face, out, size, x = sys.argv[1:6]; bg = Image.open(render).convert("RGB"); W, H = bg.size; words = Image.open(render.replace(".png", "-words.png")).convert("RGBA").getchannel("A").resize((W, H))
f = Image.open(face); h = round(H * float(size)); f = f.resize((round(f.width * h / f.height), h), Image.LANCZOS)
fade = np.clip((f.width - np.arange(f.width)) / (f.width * .3), 0, 1); f = f.convert("RGBA"); f.putalpha(Image.fromarray((np.asarray(f.getchannel("A")) * np.where(np.arange(h)[:, None] > h * .8, fade, 1)).astype("uint8")))          # a shoulder that the webcam cut off fades out
lay = Image.new("RGBA", (W, H)); lay.paste(f, (round(W * float(x) - f.width / 2), H - h)); A = np.asarray(lay.getchannel("A")).astype(float) / 255
blur = lambda a, r: np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(r * H / 1080))).astype(float) / 255
p = np.asarray(lay.convert("RGB").filter(ImageFilter.UnsharpMask(3 * H / 1080, 70, 2))).astype(float) / 255 * np.array([1, 1.04, .95])          # webcam: sharper, less purple
q = np.asarray(f.convert("RGBA")).astype(float) / 255; q = q[int(h * .2):int(h * .8)].reshape(-1, 4); box = q[(q[:, 3] > .9) & (q[:, 0] > q[:, 2] * 1.2) & (q[:, 0] > .3), 0]          # skin only
p = np.clip(p * .80 / np.percentile(box, 92), 0, 1)          # the face as bright in every picture
p = p ** np.clip(np.log(.58) / np.log(np.clip(np.median(box) * .80 / np.percentile(box, 92), .2, .9)), .65, 1.1)          # and its shadows as light
grey = p.mean(2, keepdims=True); p = np.clip(grey + (p - grey) * 1.15, 0, 1); p = p * .75 + p * p * (3 - 2 * p) * .25          # a little more colour and contrast
b = np.asarray(bg).astype(float) / 255; k = np.asarray(words).astype(float) / 255
yy = np.arange(H)[:, None] / H; b = b * (1 - (.35 if "legs" in sys.argv else .85) * np.clip((yy - .5) / .28, 0, 1) * (1 - k))[..., None]          # dark floor: the words and face stand out, and nobody sees where his coat ends
warm = np.clip((b[..., 0] - b[..., 2]) * 4 - .5, 0, 1) * (1 - k) * (yy < .42) * np.clip((b.max(2) - .75) * 6, 0, 1) * ("eyes" in sys.argv); back = np.clip(b * 1.12, 0, 1) ** 1.55 * np.array([.92, 1.02, 1.2]) * 1.15          # backdrop: more contrast, a little colder
back = back * (1 - warm[..., None]) + np.array([1, .56, .2]) * warm[..., None]; b = np.clip(back * (1 - k[..., None]) + b * k[..., None], 0, 1)                                                      # the lenses stay orange
b = b * (1 - .55 * blur(A, 40) * (1 - A))[..., None]; edge = A * (1 - blur(A, 9)) * 1.1; p = 1 - (1 - p) * (1 - edge[..., None] * np.array([.15, .45, 1]))
a = (A * (1 - k))[..., None]; b = b * (1 - a) + p * a
K = k[..., None]; deep = np.clip(b, 0, 1) ** np.array([1.0, 1.35, 1.6]); orange = np.clip((b[..., 0] - b[..., 2]) * 4 - .6, 0, 1)[..., None]; b = b * (1 - K * orange) + deep * K * orange      # deeper orange
rim = k * (1 - blur(k, 5)); b = np.clip(b + (rim * .75)[..., None] * (orange * np.array([1, .6, .2]) + (1 - orange) * .5), 0, 1)                                                        # bright edges on the letters
O = k * orange[..., 0]; halo = np.clip(blur(O, 16) * .55 + blur(O, 60) * .75, 0, 1) * (1 - k); eyes = warm * (1 - A); halo = halo + (blur(eyes, 10) * .35 + blur(eyes, 34) * .8) * (1 - k)
Image.fromarray((np.clip(1 - (1 - b) * (1 - np.clip(halo[..., None] * np.array([1, .36, .05]), 0, 1)), 0, 1) * 255).astype("uint8")).save(out)
