"""python badge.py AVATAR RENDER OUT   Puts the channel's icosahedron badge on a render, cut out of the avatar with the black letters turned white."""
import sys
import numpy as np
from PIL import Image, ImageFilter
avatar, render, out = sys.argv[1:]
a = np.asarray(Image.open(avatar).convert("RGB")).astype(float) / 255; hi, lo = a.max(2), a.min(2)
line, dark = np.clip(((hi - lo) - .22) / .25, 0, 1), np.clip((.45 - hi) / .3, 0, 1)                          # blue lines; black letters
rgb = a * (1 - dark[..., None]) + dark[..., None]; alpha = np.maximum(line, dark)
b = Image.fromarray((np.dstack([rgb, alpha]) * 255).astype("uint8"), "RGBA"); b = b.crop(b.getchannel("A").point(lambda v: 255 * (v > 60)).getbbox())
im = Image.open(render).convert("RGBA"); h = round(im.height * .2); b = b.resize((round(b.width * h / b.height), h), Image.LANCZOS)
at = (round(im.width * .03), round(im.height * .035)); shade = Image.new("RGBA", im.size); shade.paste((0, 0, 0, 255), at, b.getchannel("A"))
im.alpha_composite(shade.filter(ImageFilter.GaussianBlur(im.height / 110))); im.alpha_composite(shade.filter(ImageFilter.GaussianBlur(im.height / 270))); im.alpha_composite(b, at)
im.convert("RGB").save(out, quality=95)
