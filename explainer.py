#!/usr/bin/env python3
"""Explainer videos: narrated, fast-paced, 25 to 40 seconds, drawn from templates. Scenes marked + make a second, longer cut.

    python explainer.py art/<Brand>/<name>.svg      # eight moments of a drawing in one picture, to check it

render.py calls build() for a video draft that has a "Scenes:" list. Everything comes from the draft: each scene names a
template (a count-up, a myth crossed out, steps, stock footage, a picture from art/...) and the line that is said over it.
The captions are the spoken words, a few at a time, so the video also works with the sound off. docs/explainer.md has the format.

How it is made: the voice (voice.py) sets each scene's length. Chrome draws each scene's page; its animations are stopped
and moved to the time of each frame, and a frame is captured only when something on the page changes. reel.py's ffmpeg
command puts those over the footage or the brand's drifting background. The sound is voice, effects and quiet music.
"""
import array
import html
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import wave
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cdp
import media
import music
import reel
import render
import scenes as script
import voice
import voiceover

W, H, FPS = reel.W, reel.H, reel.FPS
PAUSE = 0.16                # seconds between two sentences of a line
GAP = 0.22                  # seconds after a line before the cut
MIN_SCENE = 1.8
END_HOLD = 1.2              # the question stays up this long after it is said
TOTAL = (25.0, 40.0)        # outside this is a warning
LONG = (61.0, 75.0)         # the same for the TikTok cut (TikTok's creator rewards need over a minute)
SILENT_WORD = 0.36          # seconds a word gets when there is no voice
MUSIC_UNDER = -17           # dB the music sits below its normal level, under the voice
CHROMES = 3                 # pages are captured by this many at once
LAST_WORDS = 'What would you add?'      # the close when the draft has none

# Per brand: the drifting background, the accent, and the cards the graphics sit on (strong: coloured text on a card).
LOOK = {
    'AdoptDontShop': dict(bg='linear-gradient(160deg,#4c0519 0%,#881337 60%,#be123c 100%)', accent='#fda4af', card='#fff1f2',
                          ink='#4c0519', strong='#be123c', lock=lambda: render.ads_lock(84, 50, '#ffffff', True)),
    'ideaSquared': dict(bg='linear-gradient(160deg,#04121f 0%,#08182a 55%,#12385c 100%)', accent='#f5a524', card='#f7f6f2',
                        ink='#08182a', strong='#b45309', lock=lambda: render.isq_lock(84, 50, '#f7f6f2', True)),
    'CreatrGrid': dict(bg='linear-gradient(160deg,#2e1065 0%,#5b21b6 60%,#9d2b7d 100%)', accent='#f9a8d4', card='#ffffff',
                       ink='#2e1065', strong='#7c3aed',
                       lock=lambda: f'<div style="background:#fff;border-radius:28px;padding:20px 36px">{render.cg_lock(72, 46, "e")}</div>'),
    'Wellyboot Games': dict(bg='linear-gradient(160deg,#13261b 0%,#1d3a29 60%,#2f5a3c 100%)', accent='#f2b632', card='#f6f1e4',
                            ink='#13261b', strong='#8a4b12', lock=lambda: render.wb_lock(90, 42)),
}
ART = Path(__file__).resolve().parent / 'art'
ICON = {                    # the pictures for send (scenes.ICONS), on a 24 x 24 grid, drawn as lines
    'phone': '<rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18.5h2"/>',
    'laptop': '<rect x="4" y="4" width="16" height="11" rx="2"/><path d="M2 19h20"/>',
    'server': '<rect x="4" y="3" width="16" height="7.5" rx="2"/><rect x="4" y="13.5" width="16" height="7.5" rx="2"/><path d="M8 6.75h.01M8 17.25h.01"/>',
    'person': '<circle cx="12" cy="7.5" r="4.5"/><path d="M3.5 21.5a8.5 8.5 0 0 1 17 0"/>',
    'key': '<circle cx="7.5" cy="12" r="4.5"/><path d="M12 12h10v4M18 12v3"/>',
    'lock': '<rect x="4.5" y="11" width="15" height="10.5" rx="2.5"/><path d="M8 11V7.5a4 4 0 0 1 8 0V11"/>',
    'unlock': '<rect x="4.5" y="11" width="15" height="10.5" rx="2.5"/><path d="M8 11V6.5a4 4 0 0 1 7.6-1.7"/>',
    'eye': '<path d="M1.5 12S5.5 5 12 5s10.5 7 10.5 7S18.5 19 12 19 1.5 12 1.5 12Z"/><circle cx="12" cy="12" r="3.2"/>',
    'file': '<path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7ZM9 12h6M9 16h6"/>',
}


# ---------------------------------------------------------------- words and their times
def chunks(text, most=5, chars=24):
    """The line as captions of a few words, broken at punctuation where there is some."""
    out, now = [], []

    def close():
        if len(now) == 1 and out and out[-1][-1][-1] not in '.!?':
            out[-1].extend(now)                     # no word left on its own at the end of a sentence
        elif now:
            out.append(list(now))
        now.clear()
    for w in text.split():
        if now and (len(now) >= most or len(' '.join(now + [w])) > chars):
            close()
        now.append(w)
        if w[-1] in '.!?' or (w[-1] in ',:;' and len(now) > 1):
            close()                                 # a caption never runs on into the next sentence
    close()
    return out


def word_times(text, length):
    """When each word starts, spread over the spoken length: longer words take longer, punctuation is a pause."""
    weights = [len(w) + 2 + (6 if w[-1] in '.!?' else 3 if w[-1] in ',:;' else 0) for w in text.split()]
    if not weights:
        return []
    if text.rstrip()[-1] in '.!?':
        weights[-1] -= 6                            # the last pause is trimmed off
    total, at, out = sum(weights), 0.0, []
    for w in weights:
        out.append(round(at / total * length, 3))
        at += w
    return out


def sentences(text):
    """The line split after each . ! or ?. One of a word or two joins the one before it: the voice reads those badly alone."""
    out = []
    for s in re.split(r'(?<=[.!?])\s+', text.strip()):
        if out and len(s.split()) < 3:
            out[-1] += ' ' + s
        else:
            out.append(s)
    return out


def speak_line(text, speak, name):
    """-> (samples, when each word starts). Spoken a sentence at a time. The voice says when each word starts; where it
    cannot (an older model, or words it spoke as others) the times are guessed from the word lengths, still exact at each sentence."""
    samples, starts = array.array('h'), []
    for s in sentences(text):
        if samples:
            samples.extend([0] * round(PAUSE * voice.RATE))
        at, (said, times) = len(samples) / voice.RATE, speak(s, name)
        starts += [round(at + t, 3) for t in times or word_times(s, len(said) / voice.RATE)]
        samples.extend(said)
    return samples, starts


# ---------------------------------------------------------------- one scene's page
class Page:
    """The html of one scene, and the moments something on it changes (so only those frames are captured)."""
    def __init__(self, say, voiced, length, starts=None):
        self.say, self.voiced, self.length = say, voiced, length
        self.starts = starts or word_times(say, voiced)
        self.html, self.busy, self.sounds = [], [], []

    def add(self, body):
        self.html.append(body)

    def box(self, body, at, how='pop', style='', cls='', seconds=0.32, sound=None):
        """-> html that animates in at `at` seconds, with an optional sound effect."""
        at = round(min(at, max(0.0, self.length - seconds - 0.1)), 3)
        self.busy.append((at, at + seconds))
        if sound:
            self.sounds.append((at, sound))
        return f'<div class="{cls}" style="animation:{how} {seconds}s cubic-bezier(.2,1.3,.4,1) {at}s both;{style}">{body}</div>'

    def moving(self):
        """Something moves all through this scene, so every frame is captured."""
        self.busy.append((0.0, self.length))

    def share(self, part):
        return self.voiced * part

    def captions(self, top, height, size=96):
        starts, k = self.starts, 0
        for words in chunks(self.say):
            words = [voiceover.no_stops(w) for w in words]
            spans = ''
            for w in words:
                spans += f'<span data-at="{starts[k]}">{html.escape(w)}</span> '
                self.busy.append((starts[k], starts[k]))
                k += 1
            self.add(f'<div class="say" style="top:{top}px;height:{height}px"><p style="font-size:{fit(" ".join(words), size)}px">{spans}</p></div>')

    def frames(self):
        """Frame numbers to capture: the first, and every one during or just after a change."""
        n = round(self.length * FPS)
        out = {0}
        for a, b in self.busy:
            out.update(range(max(0, math.floor(a * FPS)), min(n, math.ceil(b * FPS) + 2)))
        return sorted(out)


SEEK = """
let A=null;
function seek(t){
 if(!A){A=document.getAnimations();A.forEach(a=>a.pause())}
 A.forEach(a=>{a.currentTime=t*1000});
 document.querySelectorAll('[data-n]').forEach(e=>{
  const d=e.dataset,p=Math.min(1,Math.max(0,t/d.len)),v=d.n*(1-Math.pow(1-p,3)),dp=+d.dp;
  e.textContent=d.pre+v.toLocaleString('en-GB',{minimumFractionDigits:dp,maximumFractionDigits:dp})+d.post});
 const c=[...document.querySelectorAll('.say')];let on=0;
 c.forEach((e,i)=>{if(+e.querySelector('span').dataset.at<=t+.001)on=i});
 c.forEach((e,i)=>{e.style.visibility=i==on?'visible':'hidden';let last=null;
  e.querySelectorAll('span').forEach(s=>{s.className='';if(+s.dataset.at<=t+.001)last=s});if(last)last.className='now'});
}"""


def fit(text, size, width=800, least=40):
    """A font size no bigger than `size` at which the longest word fits the width."""
    longest = max((len(w) for w in text.split()), default=1)
    return max(least, min(size, int(width / (0.62 * longest))))


def css(brand):
    k, s = LOOK[brand], reel.STYLE[brand]
    return render.T[brand]['css'] + f'''
@keyframes pop{{from{{opacity:0;transform:scale(.6)}}to{{opacity:1;transform:none}}}}
@keyframes left{{from{{opacity:0;transform:translateX(-500px)}}to{{opacity:1;transform:none}}}}
@keyframes right{{from{{opacity:0;transform:translateX(500px)}}to{{opacity:1;transform:none}}}}
@keyframes slam{{from{{transform:scale(1.2)}}to{{transform:none}}}}
@keyframes drop{{from{{opacity:0;transform:translateY(-560px)}}to{{opacity:1;transform:none}}}}
@keyframes grow{{from{{transform:scaleY(0)}}to{{transform:none}}}}
@keyframes flow{{to{{background-position-y:48px}}}}
@keyframes travel{{to{{top:var(--to)}}}}
@keyframes orbit{{to{{offset-distance:100%}}}}
@keyframes lit{{0%,18%{{background:{k["accent"]}}}30%,90%{{background:{k["card"]}}}100%{{background:{k["accent"]}}}}}
@keyframes strike{{from{{background-size:0% 12px}}to{{background-size:100% 12px}}}}
body,p,h1{{font-family:{s["font"]}}}
.zone{{position:absolute;left:84px;right:150px;top:190px;height:880px;display:flex;flex-direction:column;justify-content:center;gap:28px}}
.card{{background:{k["card"]};color:{k["ink"]};border-radius:40px;padding:30px 44px;box-shadow:0 18px 50px rgba(0,0,0,.35);font-weight:600;line-height:1.16;position:relative}}
.stage{{position:absolute;left:84px;top:190px;width:846px;height:880px}}
.stage>div{{position:absolute}}
.node{{display:flex;align-items:center;justify-content:center;gap:26px;text-align:center;box-sizing:border-box}}
.node svg{{flex:none;fill:none;stroke:{k["strong"]};stroke-width:2;stroke-linecap:round;stroke-linejoin:round}}
.tag{{display:inline-block;border-radius:999px;padding:8px 28px;font-size:40px;font-weight:700;letter-spacing:.06em;color:#fff;margin-bottom:18px}}
.say{{position:absolute;left:84px;right:150px;display:flex;align-items:center;justify-content:center;text-align:center;visibility:hidden}}
.say p{{margin:0;font-weight:700;color:#fff;line-height:1.14;text-wrap:balance;-webkit-text-stroke:10px rgba(0,0,0,.55);paint-order:stroke fill;text-shadow:0 6px 22px rgba(0,0,0,.45)}}
.say .now{{color:{k["accent"]}}}
.mid{{position:absolute;left:84px;right:150px;display:flex;align-items:center;justify-content:center;text-align:center;font-weight:700;text-wrap:balance}}
.hook{{font-weight:700;line-height:1.34;text-wrap:balance}}
.hook span{{background:{s["box"]};color:{s["box_text"]};padding:.04em .26em;border-radius:.16em;box-decoration-break:clone;-webkit-box-decoration-break:clone}}
.scrim{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.15) 0%,rgba(0,0,0,.2) 45%,rgba(0,0,0,.6) 68%,rgba(0,0,0,.35) 100%)}}
.light{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.08) 0%,rgba(0,0,0,0) 40%,rgba(0,0,0,.34) 66%,rgba(0,0,0,.1) 88%)}}
.art svg{{display:block;width:100%;height:100%;overflow:visible}}
.art svg>g{{transform-box:fill-box;transform-origin:center}}'''


def art_file(brand, name):
    path = ART / brand / f'{name}.svg'
    if not script.SAFE_ART.match(name) or not path.is_file():
        raise ValueError(f'no picture called "{name}" in art/{brand}/')
    return path


def draw_art(page, brand, name, box, times):
    """An svg from art/, its top-level groups appearing one after another at `times` (0 is there from the first frame)."""
    text = art_file(brand, name).read_text(encoding='utf-8')
    text = text[text.index('<svg'):]
    groups = sum(1 for e in ET.fromstring(text) if e.tag.split('}')[-1] == 'g')
    rules = ''
    if '@keyframes' in text:                        # it moves by itself, timed with --len
        page.moving()
        groups = 0
    for i in range(1, groups):
        at = round(min(times[min(i, len(times)) - 1], max(0.0, page.length - 0.5)), 3)
        page.busy.append((at, at + 0.35))
        page.sounds.append((at, 'pop'))
        rules += f'.art svg>g:nth-of-type({i + 1}){{animation:pop .35s cubic-bezier(.2,1.3,.4,1) {at}s both}}'
    page.add(f'<style>{rules}</style><div class="art" style="position:absolute;--len:{page.length:.3f}s;{box}">{text}</div>')


INK_AT = re.compile(r'data-(at|out)="(?:w(\d+))?([+-]?[\d.]+)?"')
INK_CSS = f"""
@font-face{{font-family:Pen;src:url({(Path(__file__).resolve().parent / 'live/fonts/gochi-hand-latin-400-normal.woff2').as_uri()})}}
@keyframes ink{{from{{stroke-dashoffset:1;opacity:0}}1%{{opacity:1}}to{{stroke-dashoffset:0;opacity:1}}}}
@keyframes write{{from{{clip-path:inset(-20% 100% -20% -5%)}}to{{clip-path:inset(-20% -5% -20% -5%)}}}}
@keyframes gone{{to{{opacity:0;visibility:hidden}}}}
@keyframes boil{{0%{{filter:url(#boil0)}}33.4%{{filter:url(#boil1)}}66.7%,to{{filter:url(#boil2)}}}}
.ink{{position:absolute;inset:0;animation:boil .5s step-end infinite}}
.ink path{{fill:none;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:1 2;animation:ink var(--for,.3s) ease-in-out var(--at,0s) both}}
.ink .pop{{transform-box:fill-box;transform-origin:center;animation:pop .3s cubic-bezier(.2,1.3,.4,1) var(--at) both}}
.ink .pop path{{animation:none;stroke-dasharray:none}}
.ink .part{{animation:gone .01s linear var(--out,99s) both}}
.ink text{{font-family:Pen;text-anchor:middle;paint-order:stroke;stroke-linejoin:round;animation:write var(--for,.3s) linear var(--at,0s) both}}
.ink .pop text{{animation:none}}"""


def draw_ink(page, path):
    """Marks drawn by hand over a clip: the svg beside it, 1080 x 1920. data-at="w3" draws a mark when word 3 is said (from 0), data-at="w3+.2"
    a little later; data-out takes a <g class="part"> away again. The lines wobble a little all the time, as if drawn again for each frame."""
    def when(m):
        name, word, more = m.groups()
        at = round(max(0.0, (page.starts[int(word)] if word else 0.0) + float(more or 0)), 3)
        page.busy.append((at, at + (.45 if name == 'at' else 0)))
        if name == 'at' and all(abs(at - t) > .12 for t, n in page.sounds if n == 'pen'):
            page.sounds.append((at, 'pen'))
        return f'style="--{name}:{at}s"'
    text = INK_AT.sub(when, path.read_text(encoding='utf-8'))
    page.busy += [(i / 6, i / 6) for i in range(math.ceil(page.length * 6))]
    boil = ''.join(f'<filter id="boil{i}" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency=".014" numOctaves="2" seed="{i + 3}"/>'
                   '<feDisplacementMap in="SourceGraphic" scale="11" xChannelSelector="R" yChannelSelector="G"/></filter>' for i in range(3))
    page.add(f'<style>{INK_CSS}</style><svg width="0" height="0" style="position:absolute">{boil}</svg><div class="ink">{text}</div>')


def label(part):
    """'3 days = Hiding' -> ('3 days', 'Hiding'); without ' = ' there is no label."""
    a, eq, b = part.partition(' = ')
    return (a.strip(), b.strip()) if eq else ('', part)


def node(part, size, width):
    """'phone = You' -> an icon and its words; without an icon, only the words."""
    icon, text = label(part)
    picture = f'<svg viewBox="0 0 24 24" width="{size * 1.7:.0f}" height="{size * 1.7:.0f}">{ICON[icon]}</svg>' if icon else ''
    room = width - 90 - (size * 1.7 + 26 if icon else 0)
    size = max(34, min(size, int(room * 2.8 / len(text))))       # two rows at most
    return f'{picture}<span style="font-size:{fit(text, size, room, 34)}px;line-height:1.1">{html.escape(text)}</span>'


def draw_diagram(page, brand, kind, parts):
    """The scenes that move all the way through: send, loop, timeline, stack. They are placed on a stage of 846 x 880."""
    k, out, n, e = LOOK[brand], '', len(parts), html.escape
    if kind == 'send':                              # the thing goes down a line from one card to the other, past a watcher
        page.moving()
        mid, wide = (300, 600) if n == 4 else (423, 700)
        at = f'left:{mid - wide // 2}px;width:{wide}px;height:190px;'
        line = f'left:{mid - 5}px;top:190px;width:10px;height:500px;background:repeating-linear-gradient({k["accent"]} 0 24px,transparent 24px 48px) 0 0/10px 48px;opacity:.6;animation:flow .8s linear infinite'
        go, trip = round(page.share(.35), 3), round(max(.6, page.share(.4)), 3)
        thing = page.box(node(parts[2], 56, wide), page.share(.15), 'pop', 'padding:22px 36px;border-radius:999px', 'card node', sound='pop')
        page.sounds.append((min(go + trip, page.length - .1), 'ding'))
        out = (f'<div style="{line}"></div>' + page.box(node(parts[0], 72, wide), 0.0, 'left', at + 'top:0', 'card node')
               + page.box(node(parts[1], 72, wide), 0.1, 'right', at + 'top:690px', 'card node', sound='pop')
               + f'<div style="left:{mid - wide // 2}px;width:{wide}px;top:215px;--to:540px;display:flex;justify-content:center;'
                 f'animation:travel {trip}s cubic-bezier(.5,0,.4,1) {go}s both">{thing}</div>')
        if n == 4:
            out += page.box(node(parts[3], 46, 400), go + trip / 3, 'right',
                            'left:616px;top:330px;width:230px;height:230px;flex-direction:column;gap:10px;padding:16px', 'card node', sound='thud')
    elif kind == 'loop':                            # a dot runs round a ring and each card lights up as it passes
        page.moving()
        lap = 3.2
        ring = 'M423 110A250 330 0 0 1 423 770A250 330 0 0 1 423 110'
        out = (f'<div style="inset:0"><svg width="846" height="880" fill="none" stroke="{k["accent"]}" stroke-width="10" opacity=".55"><path d="{ring}"/></svg></div>'
               f'<div style="left:0;top:0;width:52px;height:52px;border-radius:50%;background:#fff;offset-path:path(\'{ring}\');animation:orbit {lap}s linear infinite"></div>')
        for i, part in enumerate(parts):
            a = 2 * math.pi * i / n
            x, y = 423 + 250 * math.sin(a), 440 - 330 * math.cos(a)
            out += page.box(f'<div class="card node" style="width:380px;height:150px;animation:lit {lap}s linear {lap * i / n - lap:.3f}s infinite">{node(part, 60, 380)}</div>',
                            page.share(.7) * i / n, 'pop', f'left:{x - 190:.0f}px;top:{y - 75:.0f}px', sound='pop')
    elif kind == 'timeline':                        # a line is drawn down the page and the stops appear as it gets there
        long, row = round(max(.8, page.share(.8)), 3), 880 / n
        page.busy.append((0.0, long))
        out = f'<div style="left:36px;top:{row / 2:.0f}px;width:12px;height:{row * (n - 1):.0f}px;border-radius:6px;background:{k["accent"]};transform-origin:top;animation:grow {long}s linear both"></div>'
        for i, part in enumerate(parts):
            head, text = label(part)
            at = long * i / (n - 1)
            out += page.box('', at, 'pop', f'left:8px;top:{row * (i + .5) - 34:.0f}px;width:68px;height:68px;box-sizing:border-box;border-radius:50%;background:{k["accent"]};border:12px solid #fff', sound='pop')
            words = (f'<div style="color:{k["accent"]};font-size:46px">{e(head)}</div>' if head else '') + f'<div style="font-size:{fit(text, 66, 700)}px">{e(text)}</div>'
            out += page.box(words, at, 'right', f'left:130px;width:716px;top:{row * i:.0f}px;height:{row:.0f}px;display:flex;flex-direction:column;justify-content:center;color:#fff;font-weight:700;line-height:1.1')
    else:                                           # stack: blocks fall into place, the first at the bottom, then a frame closes round them
        high = min(200, 800 // n - 24)
        foot = 440 + (high + 24) * n / 2
        for i, part in enumerate(parts):
            head, text = label(part)
            inner = (f'<span style="color:{k["strong"]};font-size:46px">{e(head)}</span>' if head else '') + f'<span style="font-size:{fit(text, 64, 560 - 200 * bool(head))}px">{e(text)}</span>'
            out += page.box(inner, page.share(.75) * i / n, 'drop', f'left:103px;width:640px;height:{high}px;top:{foot - (high + 24) * (i + 1) + 12:.0f}px', 'card node', .45, 'thud')
        out += page.box('', page.share(.82), 'pop', f'left:63px;width:720px;top:{foot - (high + 24) * n - 24:.0f}px;height:{(high + 24) * n + 48}px;box-sizing:border-box;'
                        f'border:10px solid {k["accent"]};border-radius:60px', sound='ding')
    page.add(f'<div class="stage">{out}</div>')


def ink_marks(pick, name, where, warn):
    """The svg of marks beside the clip an `ink:` line names, or None with a warning. The marks belong to that one clip: when it is
    missing, the clip that plays in its place gets none, and when it has no svg there is nothing to draw."""
    named = pick.path is not None and pick.path.as_posix().endswith(Path(name).as_posix()) if name else False
    svg = pick.path.with_suffix('.svg') if named else None
    if svg and svg.is_file():
        return svg
    warn(f'video warning: {where}: no marks drawn: ' + (f'{svg.name} is not beside the clip' if svg else f'the ink clip "{name}" is not in the media folder'))
    return None


def draw(page, brand, scene, footage, ink=None):
    """Fill the page for one scene of the draft. ink: the marks to draw over an `ink` scene's clip (ink_marks)."""
    k, kind, parts, e = LOOK[brand], scene['type'], scene['parts'], html.escape
    page.sounds.append((0.0, 'whoosh'))
    if kind in ('stock', 'file', 'ink'):
        if footage:                                 # else the search found nothing: captions on the brand's background
            page.add(f'<div class="{"light" if ink else "scrim"}"></div>')
        if ink:
            draw_ink(page, ink)
    elif kind == 'art':
        draw_art(page, brand, parts[0], 'left:140px;top:190px;width:800px;height:880px', [page.share(x) for x in (.25, .5, .72, .86)])
    elif kind == 'count':
        pre, number, post, what = script.COUNT.match(parts[0]).groups()
        value = number.replace(',', '')
        length = round(min(1.1, page.voiced * 0.6), 2)
        page.busy.append((0.0, length))
        page.sounds.append((length, 'ding'))
        size = min(380, int(840 / (0.62 * len(pre + number + post))))
        page.add('<div class="zone" style="align-items:center;text-align:center">'
                 f'<div data-n="{value}" data-dp="{len(value.partition(".")[2])}" data-len="{length}" data-pre="{e(pre)}" data-post="{e(post)}" '
                 f'style="font-size:{size}px;font-weight:700;line-height:1;color:{k["accent"]};font-variant-numeric:tabular-nums"></div>'
                 + page.box(e(what), page.share(.4), 'pop', f'font-size:{fit(what, 72)}px;font-weight:600;color:#fff;line-height:1.15;text-wrap:balance')
                 + '</div>')
    elif kind == 'myth':
        claim = page.box(e(parts[0]), page.share(.38), 'strike', 'display:inline;background:linear-gradient(#b91c1c,#b91c1c) no-repeat 0 58%',
                         sound='thud')              # inline, so the line crosses out every row of a long claim
        myth = f'<span class="tag" style="background:#b91c1c">MYTH</span><div style="font-size:{fit(parts[0], 70)}px">{claim}</div>'
        fact = f'<span class="tag" style="background:#15803d">FACT</span><div style="font-size:{fit(parts[1], 70)}px">{e(parts[1])}</div>'
        page.add('<div class="zone">' + page.box(myth, 0.0, 'left', cls='card') + page.box(fact, page.share(.55), 'right', cls='card', sound='ding') + '</div>')
    elif kind in ('send', 'loop', 'timeline', 'stack'):
        draw_diagram(page, brand, kind, parts)
    else:                                           # compare, steps, takeaway: cards arriving one at a time
        out, rows = '', parts
        if kind == 'takeaway':
            rows = parts[1:]
            out = page.box(e(parts[0]), 0.0, 'slam', f'font-size:{fit(parts[0], 84)}px;font-weight:700;color:{k["accent"]};line-height:1.1;'
                           'text-align:center;text-wrap:balance', sound='ding')
        size = 64 if len(rows) <= 2 else 56 if len(rows) == 3 else 48
        for i, part in enumerate(rows):
            head, text = label(part)
            mark = head or ('' if kind == 'compare' else str(i + 1))
            inner = ((f'<div style="color:{k["strong"]};font-weight:700;font-size:{size}px">{e(mark)}</div>' if mark else '')
                     + f'<div style="font-size:{fit(text, size, 680)}px">{e(text)}</div>')
            out += page.box(inner, 0.1 + page.share(.78) * i / len(rows), 'right' if i % 2 else 'left',
                            '' if head or not mark else 'display:flex;align-items:center;gap:30px', 'card', sound='pop')
        page.add(f'<div class="zone">{out}</div>')
    page.captions(1110, 400)


def draw_hook(page, brand, art, footage, ink=None):
    if footage:
        page.add(f'<div class="{"light" if ink else "scrim"}"></div>')
    if ink:
        draw_ink(page, ink)
    page.add(page.box(f'<p class="hook" style="font-size:{reel.hook_size(page.say)}px"><span>{html.escape(page.say)}</span></p>', 0.0, 'slam',
                      'top:200px;height:540px' if art or ink else 'top:430px;height:800px', 'mid', 0.22, 'thud'))
    if art:
        draw_art(page, brand, art, 'left:150px;top:760px;width:740px;height:740px', [page.share(x) for x in (.35, .6, .8)])


def draw_end(page, brand, footage=False):
    k = LOOK[brand]
    if footage:
        page.add('<div class="light"></div>')
    size = render.pick(page.say, [(30, 120), (60, 100), (90, 84), (999, 68)])
    page.sounds.append((0.0, 'whoosh'))
    page.add(page.box(html.escape(page.say), 0.0, 'slam', f'top:330px;height:560px;line-height:1.14;color:#fff;font-size:{size}px', 'mid', sound='ding')
             + page.box('Tell us in the comments', page.share(.5), 'pop', f'top:920px;height:90px;font-size:56px;color:{k["accent"]}', 'mid', sound='pop')
             + page.box(k['lock'](), page.share(.8), 'pop', 'top:1150px;height:200px', 'mid'))


# ---------------------------------------------------------------- sound
def effect(name):
    """One short sound effect, made here (16-bit samples at voice.RATE). The same every time."""
    length, peak = {'whoosh': (0.3, .16), 'pop': (0.09, .2), 'ding': (0.45, .16), 'thud': (0.2, .33), 'pen': (0.22, .1)}[name]
    rnd, out, low = random.Random(name), array.array('h'), 0.0
    for i in range(int(length * voice.RATE)):
        t = i / voice.RATE
        p = t / length
        if name == 'whoosh':
            low += (0.05 + 0.4 * p) * (rnd.uniform(-1, 1) - low)
            x = low * math.sin(math.pi * p) * 1.6
        elif name == 'pen':                         # a felt tip on paper, there and back
            x = (rnd.uniform(-1, 1) - low) * math.sin(math.pi * p) * (.35 + .65 * abs(math.sin(2 * math.pi * p * 1.5))) * .5
            low += .5 * (rnd.uniform(-1, 1) - low)
        elif name == 'pop':
            x = math.sin(2 * math.pi * (700 * t - 2600 * t * t)) * (1 - p) ** 2
        elif name == 'ding':
            x = (math.sin(2 * math.pi * 1318 * t) + .4 * math.sin(2 * math.pi * 2637 * t)) / 1.4 * math.exp(-9 * t)
        else:
            x = math.sin(2 * math.pi * (110 * t - 150 * t * t)) * (1 - p) ** 2
        out.append(int(max(-1.0, min(1.0, x)) * peak * 32767))
    return out


def write_track(path, placed, total):
    """A mono wav `total` seconds long with each (start, samples) added in."""
    track = [0] * round(total * voice.RATE)
    for start, samples in placed:
        at = round(start * voice.RATE)
        for i, x in enumerate(samples[:max(0, len(track) - at)], at):
            track[i] += x
    with wave.open(str(path), 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(voice.RATE)
        f.writeframes(array.array('h', (max(-32768, min(32767, x)) for x in track)).tobytes())


def sound_command(silent_mp4, effects, speech, out, total, track=None, start=0.0, gain=0.0):
    """The ffmpeg command that adds the sound (pure). speech and track may be None; gain (dB) is for the whole mix. The picture is
    not encoded again."""
    cmd, graph, mix = ['ffmpeg', '-y', '-loglevel', 'error', '-i', str(silent_mp4), '-i', str(effects)], [], ['[fx]']
    stereo = 'aformat=channel_layouts=stereo'       # before the mix: a mono mix would flatten the music, and lose 3 dB when widened after the limiter
    graph.append(f'[1:a]{stereo}[fx]')
    if speech:
        cmd += ['-i', str(speech)]
        graph.append(f'[2:a]loudnorm=I=-15:TP=-2:LRA=11,aresample={music.SAMPLE_RATE},{stereo}[say]')
        mix.append('[say]')
    if track:
        cmd += music.input_args(track)
        graph.append(music.audio_filter(3 if speech else 2, total, start))
        graph.append(f'[a]volume={MUSIC_UNDER if speech else 0}dB[bed]')
        mix.append('[bed]')
    graph.append(f'{"".join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,volume={gain:.2f}dB,alimiter=limit=0.84:level=0,aresample={music.SAMPLE_RATE}[out]')
    return cmd + ['-filter_complex', ';'.join(graph), '-map', '0:v', '-map', '[out]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', music.BITRATE,
                  '-ac', '2', '-t', f'{total:.3f}', '-movflags', '+faststart', str(out)]


def loudness(path):
    """The file's loudness in LUFS."""
    p = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'ebur128', '-f', 'null', '-'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    found = re.findall(r'^\s+I:\s+(-?[\d.]+) LUFS', p.stdout + p.stderr, re.M)
    if not found:
        raise RuntimeError('ffmpeg could not measure the loudness')
    return float(found[-1])


# ---------------------------------------------------------------- one video
def capture(jobs):
    """Screenshot every page's frames, with a few Chromes at once."""
    def one(some):
        profile = tempfile.mkdtemp(prefix='explainer-chrome-')
        try:
            cdp.screenshots(render.CHROME, profile, some, W, H)
        finally:
            shutil.rmtree(profile, ignore_errors=True)
    piles = [[] for _ in range(min(CHROMES, len(jobs)))]
    for job in sorted(jobs, key=lambda j: -len(j[1])):          # longest first, each to the emptiest pile
        min(piles, key=lambda p: sum(len(j[1]) for j in p)).append(job)
    with ThreadPoolExecutor(len(piles)) as ex:
        list(ex.map(one, piles))


def write_list(layers, path):
    """An ffmpeg concat list of (png, seconds). Unlike reel.concat_list it keeps microseconds: hundreds of single frames add up."""
    lines = ['ffconcat version 1.0']
    for png, secs in layers + [(layers[-1][0], None)]:
        lines.append("file '" + Path(png).resolve().as_posix().replace("'", "'\\''") + "'")
        if secs is not None:
            lines.append(f'duration {secs:.6f}')
    Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def build(brand, key, d, folder, track=None, track_name=None, start=0.0, tempos=None, stock=None, warn=print, footnote_html='',
          speak=voice.speak):
    """Make folder/video.mp4, folder/frames/ and folder/cover.png, like reel.build. -> manifest fields. A draft with + scenes also
    gets folder/video_long.mp4 and folder/frames_long/, with every scene in."""
    folder, kept = Path(folder), {}
    plan = [script.parse_line(x) for x in d['scenes']]

    def speak_once(text, name):                                 # most lines are in both cuts
        if text not in kept:
            kept[text] = speak(text, name)
        return kept[text]

    def make(some, name, length):
        return cut(brand, key, d, some, folder / f'video{name}.mp4', folder / f'frames{name}', length, track, start, stock, warn, footnote_html, speak_once)
    short = [s for s in plan if not s['long']]
    fields = make(short, '', TOTAL)
    shutil.copyfile(folder / 'frames' / 'frame_01.png', folder / 'cover.png')
    (folder / 'video_long.mp4').unlink(missing_ok=True)         # from an earlier draft that had one
    if len(short) < len(plan):
        fields['long'] = make(plan, '_long', LONG)['scenes']
    return fields


def cut(brand, key, d, plan, mp4, stills, limits, track, start, stock, warn, footnote_html, speak):
    """Make one video and its stills from these scenes. -> manifest fields."""
    given = [x.lstrip('-• ') for x in d.get('visuals') or []]
    first, last = (given or ['brand'])[0], next((x for x in given[1:] if x.lower().startswith('end:')), 'brand')
    hook_ink = first.lower().startswith('ink:')
    lines = ([first] + [f'{s["type"]}: {s["parts"][0]}' if s['type'] in ('stock', 'file', 'ink') else 'brand' for s in plan] + [last])
    lines = [re.sub('(?i)^(ink|end):', 'file:', x) for x in lines]
    hook_art = None
    if lines[0].lower().startswith('art:'):
        hook_art, lines[0] = lines[0][4:].strip(), 'brand'
    for name in ([hook_art] if hook_art else []) + [s['parts'][0] for s in plan if s['type'] == 'art']:
        art_file(brand, name)                                   # a missing picture stops the build before any work
    said = [d['hook']] + [s['say'] for s in plan] + [d.get('close') or LAST_WORDS]
    try:
        spoken = [speak_line(x, speak, voice.VOICES[brand]) for x in said]
    except voice.VoiceError as e:
        warn(f'video warning: {key}: no narration: {e}')
        spoken = None
    voiced = [len(s) / voice.RATE for s, _ in spoken] if spoken else [SILENT_WORD * len(x.split()) + 0.4 for x in said]
    secs = [reel.frames_of(max(MIN_SCENE, v + (END_HOLD if i == len(said) - 1 else GAP))) for i, v in enumerate(voiced)]
    total = round(sum(secs), 4)
    if not limits[0] <= total <= limits[1]:
        warn(f'video warning: {key}: {mp4.name} is {total:.1f} seconds long (aim for {limits[0]:.0f} to {limits[1]:.0f})')
    picks = media.choose(brand, key, lines, len(lines), stock=stock, warn=warn)
    work = Path(tempfile.mkdtemp(prefix='explainer-'))
    try:
        style, bg = css(brand), work / 'bg.png'
        jobs = [(reel.page(style, f'<div style="position:absolute;inset:0;background:{LOOK[brand]["bg"]}"></div>', work / 'bg.html'), [(None, bg)])]
        shots, sounds, speech, at = [], [], [], 0.0
        for i, (text, v, length) in enumerate(zip(said, voiced, secs)):
            pick = picks[i] if i < len(picks) else media.Picked()
            page, footage = Page(text, v, length, spoken[i][1] if spoken else None), pick.kind is not None
            if i == 0:
                draw_hook(page, brand, hook_art, footage, ink_marks(pick, first[4:].strip(), f'{key}: hook', warn) if hook_ink else None)
            elif i == len(said) - 1:
                draw_end(page, brand, footage)
            else:
                scene = plan[i - 1]
                draw(page, brand, scene, footage, ink_marks(pick, scene['parts'][0], f'{key}: scene {i}', warn) if scene['type'] == 'ink' else None)
            shot = reel.Scene('beat', text, length, pick)       # 'beat': reel.command drifts the background or plays the clip
            if not footage:
                shot.background = bg
            elif pick.kind == 'video' and reel.probe_length(pick.path) >= length + reel.CLIP_SKIP + 0.5:
                shot.clip_start = reel.CLIP_SKIP
            numbers = page.frames()
            pngs = [work / f's{i:02d}_{f:04d}.png' for f in numbers]
            ends = numbers[1:] + [round(length * FPS)]
            shot.layers = [(p, (b - a) / FPS) for p, a, b in zip(pngs, numbers, ends)]
            body = ''.join(page.html) + footnote_html + f'<script>{SEEK}</script>'
            jobs.append((reel.page(style, body, work / f's{i:02d}.html'), [(f'seek({f / FPS:.4f})', p) for f, p in zip(numbers, pngs)]))
            sounds += [(at + t, effect(name)) for t, name in page.sounds]
            if spoken:
                speech.append((at, spoken[i][0]))
            shots.append(shot)
            at += length
        capture(jobs)
        text_list, silent = work / 'text.txt', work / 'silent.mp4'
        write_list([x for s in shots for x in s.layers], text_list)
        reel.run(reel.command(shots, text_list, silent, media.stable(key) % 4))
        write_track(work / 'effects.wav', sounds, total)
        if speech:
            write_track(work / 'speech.wav', speech, total)
        sound = (silent, work / 'effects.wav', work / 'speech.wav' if speech else None, mp4, total, track, start)
        reel.run(sound_command(*sound))
        if speech:                                              # voices and scripts differ: measure this mix, then bring it to the target
            reel.run(sound_command(*sound, gain=music.LUFS - loudness(mp4)))
        stills.mkdir(parents=True, exist_ok=True)
        at = 0.0
        for i, s in enumerate(shots, 1):
            at += s.length
            reel.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', f'{max(0.0, at - 0.2):.3f}', '-i', str(mp4), '-frames:v', '1',
                      str(stills / f'frame_{i:02d}.png')])
        now = max(p.stat().st_mtime for p in stills.iterdir()) + 1
        os.utime(mp4, (now, now))                               # the stills come from the video, so it is not "older than its frames"
        return {'frames': len(shots), 'scenes': [round(s.length, 3) for s in shots], 'voice': voice.VOICES[brand] if speech else None,
                'visuals': [p.record(media.media_dir()) for p in picks]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def preview(svg):
    """Draw one picture as it looks at eight moments of a five second scene, side by side. -> the png."""
    svg = Path(svg).resolve()
    brand, work, out = svg.parent.name, Path(tempfile.mkdtemp(prefix='explainer-')), svg.with_suffix('.preview.png')
    try:
        page = Page('The words said over it go here.', 4.5, 5.0)
        draw(page, brand, dict(type='art', parts=[svg.stem], say=page.say), False)
        body = f'<div style="position:absolute;inset:0;background:{LOOK[brand]["bg"]}"></div>' + ''.join(page.html) + f'<script>{SEEK}</script>'
        pngs = [work / f'{i}.png' for i in range(8)]
        capture([(reel.page(css(brand), body, work / 'p.html'), [(f'seek({i * 0.7:.2f})', p) for i, p in enumerate(pngs)])])
        reel.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(work / '%d.png'), '-vf', 'scale=360:-1,tile=4x2', '-frames:v', '1', str(out)])
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


if __name__ == '__main__':
    print(preview(sys.argv[1]))
