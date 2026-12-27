"""The subtitles: capitals in the person's colour, thick black edge, a little tilted. Swears and words marked loud are bigger and shake."""
import random
from functools import lru_cache
from types import SimpleNamespace as NS
from PIL import Image, ImageDraw, ImageFont
from censor import mask, swears
from common import COLOURS, FONTS, WHITE

BLACK, GROUND, GOLD, INK, LINE = (8, 10, 9), (15, 21, 18), (201, 162, 74), (236, 227, 207), (95, 116, 102)
# tall: one file for TikTok, Shorts and Reels. wide: 1440p, which YouTube gives a better picture than 1080p. rate, gop: megabits a second at most, and frames between keyframes:
# Instagram takes 25 at most, Facebook wants a keyframe every 2 to 5 seconds and YouTube every half second
# me, others: how far down their subtitles are. top, bottom: the part of the picture that subtitles can reach
SHAPES = dict(tall=NS(w=1080, h=1920, me=1330, others=1080, width=900, size=1, top=730, bottom=1680, label=(60, 250), rate=20, gop=120),
              wide=NS(w=2560, h=1440, me=1220, others=1220, width=2000, size=1.07, top=80, bottom=1440, label=(80, 333), rate=40, gop=30))
ROW = 149                   # wide: how far above the bottom one a second subtitle goes, when two people talk at once
IN, SHAKE = .18, .32        # seconds: to pop in, and to shake
H = 700                     # of the layer that one card is drawn on

@lru_cache(None)
def font(name, size): return ImageFont.truetype(str(FONTS / f'{name}.ttf'), size)
def shown(w): return mask(w.upper().strip('.,!?'))
def is_loud(w, loud): return swears(w) or shown(w) in loud

@lru_cache(256)
def layer(words, colour, loud, width, size):
    """The words, on as many lines as they need"""
    rows, x, gap = [[]], 0, round(26 * size)
    for w in words:
        f = font('luckiest-guy', round((142 if is_loud(w, loud) else 100) * size)); w = shown(w); n = f.getlength(w)
        if rows[-1] and x + gap + n > width: rows.append([]); x = 0
        x += n + (gap if rows[-1] else 0); rows[-1].append((w, f, n))
    im = Image.new('RGBA', (width + 180, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); y = H / 2 - (len(rows) - 1) * 132 * size / 2; at = []; edge = round(13 * size)
    for r in rows:
        x = im.width / 2 - (sum(n for *_, n in r) + gap * (len(r) - 1)) / 2
        for w, f, n in r: at.append((x, y, w, f)); x += n + gap
        y += 132 * size
    for drop in (9 * size, 0):
        for x, y, w, f in at: d.text((x, y + drop), w, font=f, fill=BLACK, anchor='lm', stroke_width=edge, stroke_fill=BLACK)
    for x, y, w, f in at: d.text((x, y), w, font=f, fill=colour, anchor='lm')
    return im

def shaking(card, t, loud): return any(is_loud(w, loud) and s <= t < s + SHAKE for s, w in card.words)
def state(card, t, loud):
    """Two moments with the same state look the same"""
    return round(t * 60) if t < IN or shaking(card, t, loud) else -1

def draw(im, card, t, shape, people, loud=frozenset(), at=None):
    """Put a card on a picture of the subtitle part of the frame. card: who, words [(seconds after it came, word)]. at: where its middle goes, on a picture 1920 wide, when it follows somebody"""
    p = people.get(card.who); lean = 0 if card.who == 'me' or not p else -1 if list(people).index(card.who) % 2 else 1
    x, y = shape.w / 2 + lean * 40 * shape.size, (shape.me if card.who == 'me' else shape.others) - shape.top
    if shape.w > shape.h: x, y = (at[0] * shape.w / 1920, at[1] * shape.w / 1920 - shape.top) if at else (shape.w / 2, y - ROW * getattr(card, 'row', 0))
    l = layer(tuple(w for _, w in card.words), COLOURS[p['colour']] if p else WHITE, loud, shape.width, shape.size); turn = (-4 * lean or 1.5) * (.4 if shape.w > shape.h else 1); q = t / IN
    big = .4 + .75 * q / .6 if q < .6 else 1.15 - .15 * (q - .6) / .4 if q < 1 else 1
    if shaking(card, t, loud): r = random.Random(int(t * 30)); x += r.randint(-9, 9); y += r.randint(-9, 9); turn += r.uniform(-1.6, 1.6); big *= 1.05
    big = min(big, (shape.w - 70) / (l.getbbox()[2] - l.getbbox()[0]))
    if big != 1: l = l.resize((round(l.width * big), round(l.height * big)), Image.LANCZOS)
    l = l.rotate(turn, Image.BICUBIC, expand=True); box = l.getbbox(); left = min(max(x - l.width / 2, 8 - box[0]), shape.w - 8 - box[2])       # never over the edge
    full = Image.new('RGBA', im.size, (0, 0, 0, 0)); full.paste(l, (round(left), round(y - l.height / 2))); im.alpha_composite(full)

def label(text, shape):
    """The small tag at the top left, on a picture of the whole frame"""
    im = Image.new('RGBA', (shape.w, shape.h), (0, 0, 0, 0))
    if not text: return im
    d = ImageDraw.Draw(im); f = font('ibm-plex-mono-500', 38); x, y = shape.label; t = text.upper(); w = d.textlength(t, font=f) + 3 * len(t)
    d.rounded_rectangle([x, y, x + w + 44, y + 72], 4, fill=(*GROUND, 235), outline=LINE, width=2); x += 22
    for ch in t: d.text((x, y + 36), ch, font=f, fill=INK, anchor='lm'); x += d.textlength(ch, font=f) + 3
    return im

def end(lines, shape):
    """ParagonJenko's end card: the one duck, in gold, with the question"""
    k, out = 3, (shape.w, shape.h); shape = shape if shape.h > shape.w else NS(w=1920, h=1080); im = Image.new('RGB', (shape.w * k, shape.h * k), GROUND); d = ImageDraw.Draw(im); g = 9 * k; cx = shape.w / 2; up = 430 if shape.h > shape.w else 90
    at = lambda x, y: (k * (cx - 210 + x * 4.2), k * (up + y * 4.2)); steps = [i / 60 for i in range(61)]
    curve = lambda *p: [tuple((1 - t) ** 3 * p[0][i] + 3 * (1 - t) ** 2 * t * p[1][i] + 3 * (1 - t) * t * t * p[2][i] + t ** 3 * p[3][i] for i in (0, 1)) for t in steps]
    from math import cos, pi, sin
    for path in ([(62 + 18 * cos(2 * pi * t), 34 + 18 * sin(2 * pi * t)) for t in steps], [(79, 28), (95, 33), (80, 40)], curve((8, 52), (18, 60), (34, 58), (47, 45)), curve((34, 68), (42, 77), (56, 77), (62, 66)),
                 curve((8, 52), (8, 76), (24, 88), (48, 88)) + curve((48, 88), (70, 88), (88, 78), (88, 62)) + curve((88, 62), (88, 55), (83, 50), (75, 47))):
        q = [at(*p) for p in path]; d.line(q, fill=GOLD, width=g, joint='curve')
        for x, y in (q[0], q[-1]): d.ellipse([x - g / 2, y - g / 2, x + g / 2, y + g / 2], fill=GOLD)
    x, y = at(67, 30); r = 2.2 * 4.2 * k; d.ellipse([x - r, y - r, x + r, y + r], outline=GOLD, width=g // 2)
    for i, t in enumerate(lines): d.text((cx * k, (up + 570 + i * 100) * k), t, font=font('cormorant-garamond-600', 92 * k), fill=INK, anchor='mm')
    d.text((cx * k, (up + 610 + len(lines) * 100) * k), 'ParagonJenko', font=font('cormorant-garamond-600', 60 * k), fill=(154, 163, 146), anchor='mm')
    return im.resize(out, Image.LANCZOS)

def cover(im, lines):
    """Big words over a frame: the first line in my colour, the rest white"""
    im = im.convert('RGBA')
    for i, t in enumerate(lines):
        s = 190
        while font('luckiest-guy', s).getlength(t) > im.width * .87: s -= 4
        f = font('luckiest-guy', s); l = Image.new('RGBA', (im.width, 420), (0, 0, 0, 0)); d = ImageDraw.Draw(l); x = im.width / 2
        for drop in (10, 0): d.text((x, 210 + drop), t, font=f, fill=BLACK, anchor='mm', stroke_width=18, stroke_fill=BLACK)
        d.text((x, 210), t, font=f, fill=WHITE if i else COLOURS['yellow'], anchor='mm'); im.alpha_composite(l.rotate(3, Image.BICUBIC), (0, 260 + i * 200))
    return im.convert('RGB')
