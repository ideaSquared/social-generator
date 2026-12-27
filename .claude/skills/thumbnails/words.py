"""python words.py thumbs.json [name ...]   Gaming thumbnails: a picture, cropped, with words in the lettering of the video's subtitles and the channel's badge.
thumbs.json: {"perfectly-fine": {"picture": "src/crash.png", "crop": [150, 95, 2100], "words": [["PERFECTLY FINE", 206, "yellow", 70, 945, 2]]}}
crop: left, top and width in the picture. A word: text, size, colour (a name from the subtitles, or white), left, middle, tilt in degrees; places are in 1920 x 1080.
Pictures are found beside thumbs.json, and NAME.png is written there. It says when words are cut off, or are where YouTube puts the length."""
import json, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

HERE = Path(__file__).resolve().parent; REPO = HERE.parents[2]; W, H = 1920, 1080; BLACK = (8, 10, 9)
LENGTH = (1560, 890)          # YouTube writes the length to the right of and below this
AVATAR = REPO / 'media/ParagonJenko/thumbnails/avatar.jpg'          # private: without it there is no badge


def colour(name):
    sys.path.insert(0, str(HERE.parent / 'gaming-short'))
    try: from common import COLOURS, WHITE
    finally: sys.path.pop(0)
    return WHITE if name == 'white' else COLOURS[name]


def word(im, text, size, fill, x, y, tilt):
    """Draws it, and gives back what is wrong with where it is"""
    f = ImageFont.truetype(str(REPO / 'fonts/luckiest-guy.ttf'), size); edge = round(size * .1); layer = Image.new('RGBA', (round(f.getlength(text)) + 6 * edge, round(size * 1.7))); d = ImageDraw.Draw(layer); m = layer.height / 2
    for drop in (size * .07, 0): d.text((3 * edge, m + drop), text, font=f, fill=BLACK, anchor='lm', stroke_width=edge, stroke_fill=BLACK)
    d.text((3 * edge, m), text, font=f, fill=fill, anchor='lm'); layer = layer.rotate(tilt, Image.BICUBIC, expand=True)
    at = round(x - 3 * edge), round(y - layer.height / 2); full = Image.new('RGBA', im.size); full.paste(layer, at); im.alpha_composite(full); a, b, c, e = layer.getbbox(); a, b, c, e = a + at[0], b + at[1], c + at[0], e + at[1]
    return [f'CUT OFF: {text}'] * (a < 0 or b < 0 or c > W or e > H) + [f'UNDER THE LENGTH: {text}'] * (c > LENGTH[0] and e > LENGTH[1])


def make(spec, folder):
    im = Image.open(folder / spec['picture']).convert('RGB'); x, y, w = spec.get('crop', (0, 0, im.width)); h = round(w * H / W)
    if x + w > im.width or y + h > im.height: raise SystemExit(f'the crop is outside {spec["picture"]}, which is {im.width} x {im.height}')
    im = ImageEnhance.Color(im.crop((x, y, x + w, y + h)).resize((W, H), Image.LANCZOS)).enhance(1.15).convert('RGBA')
    return im, [p for t, s, c, *place in spec['words'] for p in word(im, t, s, colour(c), *place)]


if __name__ == '__main__':
    file = Path(sys.argv[1]).resolve(); specs = json.loads(file.read_text(encoding='utf-8'))
    for name in sys.argv[2:] or specs:
        im, wrong = make(specs[name], file.parent); out = file.parent / f'{name}.png'; im.convert('RGB').save(out)
        if AVATAR.exists(): subprocess.run([sys.executable, HERE / 'badge.py', AVATAR, out, out], check=True)
        print(name, '  '.join(wrong) or 'fine')
