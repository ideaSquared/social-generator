"""What every parody short shares: sounds, the narrator, text on the picture, and the mp4. A video's own build.py says only what is its own.

    from parody import *                     (out/archive/sent/parodies-1/made/only-one-bert/build.py is a whole example)
    v = Video(__file__, 21, farm=19)         length in seconds, and when the joke's music stops dead and the farm begins
    v.put(boom(), 0, .5)                     its music and effects
    v.make(CUTS, LINES, TEXT)                writes <folder>-tall.mp4 and cover-tall.jpg (cover=seconds). Shorts are tall only (Alex, 25 Dec 2026)

CUTS  (clip, from, to, how loud its own sound is, ffmpeg filter or ''). A clip is a path without -tall.mp4: from Builds/promo in the game repo, or out/ here.
LINES (from, to in voice/take-N.mp3, when it is said, words). It prints OVERLAPS.
TEXT  (start, end, style, small line, big line). What comes after a | is not shown yet, but has its place already: the same caption follows without the |, from when the word is said. Never a full stop: taken out here.
Styles: ad, farm, whisper, news, live, profile (a card from a dating app: small is the name). Needs numpy, scipy, Pillow, ffmpeg."""
import subprocess, sys, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.signal import butter, sosfilt

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'voice.py').is_file())
sys.path.insert(0, str(ROOT))
from voiceover import no_stops  # noqa: E402
from pauses import never_shown  # noqa: E402
FONTS, GAME, SR = ROOT / 'fonts', Path('B:/GameDev/game-muck-in'), 48000
SND, PROMO = GAME / 'Assets/MuckIn/Audio', GAME / 'Builds/promo'
rng = np.random.default_rng(7)

# ---- sound
def load(p, start=0, length=None, channels=1, extra=()):
    cmd = ['ffmpeg', '-v', 'error', '-ss', str(start), *(['-t', str(length)] if length else []), '-i', str(p), '-vn', *extra, '-ac', str(channels), '-ar', str(SR), '-f', 'f32le', '-']
    x = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).astype(float)
    return x.reshape(-1, 2).T if channels == 2 else x
def filt(x, kind, f): return sosfilt(butter(2, f, kind, fs=SR, output='sos'), x)
def t_(s): return np.arange(int(s * SR)) / SR
def norm(x): return x / (np.abs(x).max() + 1e-9)
def ends(x, a=.004, b=.03):
    x = x.copy(); n, m = int(a * SR), int(b * SR); x[:n] *= np.linspace(0, 1, n); x[-m:] *= np.linspace(1, 0, m); return x
def game(name): return norm(load(SND / name))           # a sound of the game: 'FelixBlumeCow/cow.ogg'

def kick():
    t = t_(.4); return np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 28)) / 1.4)) * np.exp(-t * 9)
def boom():
    t = t_(1.6); return np.tanh(2.2 * np.sin(2 * np.pi * (34 * t + 3 * (1 - np.exp(-t * 14)))) * np.exp(-t * 2.6)) + .5 * filt(rng.normal(size=len(t)), 'low', 900) * np.exp(-t * 9)
def hat(d=.05):
    t = t_(d * 2); return filt(rng.normal(size=len(t)), 'high', 7500) * np.exp(-t / d * 3)
def saw(f, s, cutoff):
    t = t_(s); return filt(sum(2 * ((f * d * t + p) % 1) - 1 for d, p in ((1, 0), (1.006, .3), (.994, .6))) / 3, 'low', cutoff)
def riser(s):
    t = t_(s); n = filt(rng.normal(size=len(t)), 'high', 1500); f = 120 * (8 ** (t / s))
    return (n * .35 + .35 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * (t / s) ** 2.2
def whoosh(s=.45):
    t = t_(s); return filt(rng.normal(size=len(t)), 'band', [400, 3500]) * np.sin(np.pi * (t / s) ** .7) ** 4
def tone(f, s, a=.01, d=1.2):
    """A soft piano note."""
    t = t_(s); return ends(sum(np.sin(2 * np.pi * f * k * t) * g * np.exp(-t * d * k ** .7) for k, g in ((1, 1), (2, .35), (3, .14), (4, .06))), a, .2)
def pad(fs, s, cutoff=420, rise=1.0):
    x = sum(saw(f, s, cutoff) for f in fs); n = int(min(rise, s / 2) * SR); x[:n] *= np.linspace(0, 1, n); return ends(x, .004, .2)

# ---- text pictures
def font(name, s): return ImageFont.truetype(str(FONTS / f'{name}.woff2'), int(s))
def heavy(s): return font('inter-tight-latin-700-normal', s)
def medium(s): return font('inter-tight-latin-600-normal', s)
def italic(s):
    f = font('fraunces-latin-full-italic', s); f.set_variation_by_axes([300 if a['name'] in (b'Weight', 'Weight') else a['default'] for a in f.get_variation_axes()]); return f
WHITE, GOLD, RED = (255, 255, 255, 255), (242, 182, 50, 255), (200, 24, 32, 255)

def picture(kind, style, small, big):
    tall = kind == 'tall'; W, H = (1080, 1920) if tall else (1920, 1080)
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    if style == 'live':                                             # in the corner, as on a news channel
        f = heavy(44 if tall else 38); x, y = (60, 210) if tall else (60, 50); w = d.textlength(big, f)
        d.rectangle((x, y, x + w + 40, y + 70), fill=RED); d.text((x + 20, y + 8), big, font=f, fill=WHITE)
        d.rectangle((x + w + 40, y, x + w + 80 + d.textlength(small, f), y + 70), fill=(20, 22, 30, 255)); d.text((x + w + 60, y + 8), small, font=f, fill=WHITE); return img
    small = no_stops(small); shown = no_stops(big.split('|')[0]).split('\n'); rows = no_stops(big.replace('|', '')).split('\n')
    main = {'farm': heavy, 'whisper': italic, 'news': heavy}.get(style, medium); s = {'farm': 104, 'news': 84}.get(style, 96)
    if not tall: s = int(s * .85)
    while max(d.textlength(r, main(s)) for r in rows) > W * .82: s -= 2
    f = main(s); step = int(s * 1.15); y = (1500 if tall else 900 if style == 'farm' else 1000) - step * len(rows)
    if style == 'profile':
        s = 64 if tall else 54
        while max(d.textlength(r, medium(s)) for r in rows) > W - 240: s -= 2
        step = int(s * 1.25); top = (1500 if tall else 1000) - step * len(rows) - 150; d.rounded_rectangle((60, top, W - 60, top + step * len(rows) + 150), 44, fill=(255, 255, 255, 240)); d.text((110, top + 30), small, font=heavy(62), fill=(24, 24, 30, 255))
        x, r = W - 140, 15; d.ellipse((x - 2 * r, top + 46, x, top + 46 + 2 * r), fill=(240, 60, 90, 255)); d.ellipse((x, top + 46, x + 2 * r, top + 46 + 2 * r), fill=(240, 60, 90, 255)); d.polygon([(x - 2 * r + 2, top + 68), (x + 2 * r - 2, top + 68), (x, top + 102)], fill=(240, 60, 90, 255))
        for k, q in enumerate(shown): d.text((110, top + 114 + k * step), q, font=medium(s), fill=(70, 72, 84, 255))
        return img
    if style == 'news':                                             # a headline in the lower third
        d.rectangle((0, y - 24, W, y + step * len(rows) + 24), fill=(248, 248, 250, 245)); sf = heavy(46 if tall else 40)
        if small: d.rectangle((0, y - 100, d.textlength(small, sf) + 110, y - 24), fill=RED); d.text((60, y - 90), small, font=sf, fill=WHITE)
        for k, r in enumerate(shown): d.text((60, y + k * step), r, font=f, fill=(20, 22, 30, 255))
        return img
    draw = []
    if small:
        sf = heavy(46 if tall else 40); x = (W - sum(sf.getlength(c) + 8 for c in small) + 8) / 2
        for c in small: draw.append(((x, y - 68), c, sf, GOLD)); x += sf.getlength(c) + 8
    for k, r in enumerate(rows): draw.append((((W - d.textlength(r, f)) / 2, y + k * step), shown[k] if k < len(shown) else '', f, WHITE))
    for p, c, fo, _ in draw: d.text(p, c, font=fo, fill=(0, 0, 0, 255), stroke_width=10, stroke_fill=(0, 0, 0, 255))
    img = img.filter(ImageFilter.GaussianBlur(12)); img = Image.alpha_composite(img, img); d = ImageDraw.Draw(img)
    for p, c, fo, col in draw: d.text(p, c, font=fo, fill=col)
    return img

class Video:
    def __init__(self, file, length, farm, take=1):
        self.here = Path(file).resolve().parent; self.name = self.here.name; self.length, self.farm = length, farm
        self.take = self.here / f'voice/take-{take}.mp3'; self.n = int(SR * length); self.score, self.bed = np.zeros((2, self.n)), np.zeros((2, self.n))

    def put(self, x, at, gain=1.0, pan=0.0, on=None):
        """A sound in the joke's music, which stops at the farm. on=v.bed for one that does not."""
        on = self.score if on is None else on; i = int(round(at * SR)); x = x[:self.n - i]
        on[0, i:i + len(x)] += x * gain * np.sqrt(1 - pan); on[1, i:i + len(x)] += x * gain * np.sqrt(1 + pan)

    def track(self, name, start=0, at=0, to=None, level=-20, stop=None):
        """A real track in the joke's music: out/live/parodies/music/<name>/, or music/<name>.mp3. From `start` seconds into it, between `at` and `to` (the farm), at `level` dB. stop='wind' slows it down to nothing, like a tape."""
        own = [f for f in (ROOT / 'out/live/parodies/music' / name).glob('**/*') if f.suffix in ('.mp3', '.ogg', '.wav')]; f = own[0] if own else ROOT / f'music/{name}.mp3'
        long = (self.farm if to is None else to) - at; x = load(f, start, long + 1, 2); x = x[:, :int(long * SR)]
        if stop == 'wind':
            n = min(int(1.2 * SR), x.shape[1]); t = np.arange(n) / n; where = x.shape[1] - n + (t - t * t / 2) * n; x[:, -n:] = [np.interp(where, np.arange(x.shape[1]), c) * (1 - t) ** .5 for c in x]
        x *= 10 ** (level / 20) / np.sqrt((x ** 2).mean()); k = int(.02 * SR); x[:, :k] *= np.linspace(0, 1, k); x[:, -k:] *= np.linspace(1, 0, k); i = int(round(at * SR)); x = x[:, :self.n - i]; self.score[:, i:i + x.shape[1]] += x

    def clip(self, name, kind): return (ROOT if name.startswith('out/') else PROMO) / f'{name}-{kind}.mp4'

    def make(self, cuts, lines, text, cover):
        lost = never_shown(text); assert not lost, f'the rest of these captions never comes, add each one again without the |: {lost}'
        total = sum(b - a for _, a, b, *_ in cuts); assert abs(total - self.length) < .01, f'the cuts are {total} s, the video {self.length}'
        score = np.tanh(self.score * .9); score[:, int(self.farm * SR):] = 0; at = 0
        for name, a, b, gain, _ in cuts:
            if gain:
                x = load(self.clip(name, 'tall'), a, b - a, 2); i = int(round(at * SR)); x = x[:, :self.n - i]; self.bed[:, i:i + x.shape[1]] += x * gain
            at += b - a
        bed = score + self.bed; mix = np.zeros((2, self.n)); on = np.zeros(self.n)
        take = load(self.take, extra=('-af', 'highpass=70')); loudest = np.sqrt(np.sort(take ** 2)[-len(take) // 4:].mean())     # one level for the whole take, so quiet lines stay quiet
        for k, (a, b, at, words) in enumerate(lines, 1):
            x = ends(take[int(a * SR):int(b * SR)], .01, .03); end = at + len(x) / SR; own = np.sqrt(np.sort(x ** 2)[-len(x) // 2:].mean())
            self.put(x * .2 / loudest * min(1.8, (loudest / own) ** .5), at, on=mix); on[int((at - .05) * SR):int(end * SR)] = 1
            print(f'{at:6.2f} to {end:5.2f}  {words}' + ('   OVERLAPS' if end > (lines[k][2] if k < len(lines) else self.length) else ''))
        smooth = int(.08 * SR); mix += bed * 10 ** (-9 * np.convolve(on, np.ones(smooth) / smooth, 'same') / 20); mix[:, -int(.1 * SR):] *= np.linspace(1, 0, int(.1 * SR))
        wav = self.here / 'score.wav'
        with wave.open(str(wav), 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(mix * .9, -1, 1).T * 32767).astype('<i2').tobytes())
        out = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(wav), '-af', 'ebur128=framelog=quiet', '-f', 'null', '-'], capture_output=True, text=True).stderr
        up = -14 - float(out.split('I:')[-1].split('LUFS')[0]); (self.here / 'text').mkdir(exist_ok=True)
        def render(kind):
            cmd, g, m, size = ['ffmpeg', '-v', 'error', '-y'], '', len(cuts), '1080:1920' if kind == 'tall' else '1920:1080'
            for k, (name, a, b, _, vf) in enumerate(cuts):
                cmd += ['-ss', str(a), '-t', str(b - a), '-i', str(self.clip(name, kind))]
                g += f'[{k}:v]fps=60,{vf + "," if vf else ""}scale={size}:flags=lanczos,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[c{k}];'
            cmd += ['-i', str(wav)]; g += ''.join(f'[c{k}]' for k in range(m)) + f'concat=n={m}:v=1[v0]'
            for k, (a, b, style, small, big) in enumerate(text):
                p = self.here / f'text/{kind}-{k:02d}.png'; picture(kind, style, small, big).save(p); cmd += ['-i', str(p)]
                g += f";[v{k}][{k + m + 1}:v]overlay=enable='gte(t,{a})*lt(t,{b})'[v{k + 1}]"
            g += f';[{m}:a]volume={up}dB,alimiter=limit=0.8:level=false:attack=2:release=60[a]'
            subprocess.run(cmd + ['-filter_complex', g, '-map', f'[v{len(text)}]', '-map', '[a]', '-t', str(self.length), '-c:v', 'libx264', '-preset', 'fast', '-crf', '17', '-pix_fmt', 'yuv420p',
                                  '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', str(self.here / f'{self.name}-{kind}.mp4')], check=True)
        render('tall')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(cover), '-i', str(self.here / f'{self.name}-tall.mp4'), '-frames:v', '1', '-q:v', '2', str(self.here / 'cover-tall.jpg')], check=True)
