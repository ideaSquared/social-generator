#!/usr/bin/env python3
"""Text videos made to be watched: a picture or clip behind every line, the words landing one at a time, cuts on the beat.

render.py calls build() for each text video draft (Hook:, Beats:, Close:). The video is:

  hook   the draft's Hook in big type on a brand-coloured label, readable from the very first frame, over the first
         picture. No logo and no "1 of 3": the first second has to stop the scroll, not announce an ad.
  beats  one scene per beat. Its words appear one at a time, the newest in the brand's accent colour, over its own
         picture or clip.
  end    the brand's end card (the Close line and the logo). The only place the logo is shown.

Behind the hook and the beats: a clip plays, or a photo pans slowly, or, with neither, the brand's background drifts.
media.py chooses them (the draft's Visuals: lines, the brand's media library, Pixabay stock). Scenes change with a hard
cut, and every cut lands on a beat of the music (music/tempo.json). Lengths follow the words: about 1.5 to 3 seconds a
scene, 7 to 15 seconds a video.

frames/frame_NN.png are stills of each scene with all its words showing (for the image check, the gallery and alt text)
and cover.png is the hook's. Everything is made with Chrome and ffmpeg: the same draft and the same media give the same
video. See docs/video.md.
"""
import hashlib, html, json, os, shutil, subprocess, tempfile
from pathlib import Path

import cdp
import media
import music
import render

W, H, FPS = 1080, 1920, 30
END_SECONDS = 2.4
MIN_TOTAL = 6.5             # visual_check wants at least 6 seconds
WORD_STEP = 0.16            # seconds between words appearing
PAN = 1.16                  # a photo or background is scaled this much bigger than the frame, and moves across the rest
CLIP_SKIP = 1.0             # seconds skipped at the start of a long clip (fade-ins, titles)

# Per brand: caption font, the newest word's colour, the hook label's colours, the outline, and the background used when
# a scene has no picture.
STYLE = {
    'AdoptDontShop': dict(font='"Fredoka","Inter",sans-serif', weight=700, accent='#ff6b88', box='#F43F5E', box_text='#ffffff',
                          stroke='rgba(15,23,42,.55)', bg=lambda: render.ads_bg('rose', W, H)),
    'ideaSquared': dict(font='"Inter Tight","Inter",sans-serif', weight=700, accent='#f5a524', box='#e8911a', box_text='#08182a',
                        stroke='rgba(4,18,31,.6)', bg=lambda: render.isq_bg(True, W, H)),
    'CreatrGrid': dict(font='"Inter",sans-serif', weight=700, accent='#f9a8d4', box='#ffffff', box_text='#4c1d95',
                       stroke='rgba(30,16,60,.6)',
                       bg=lambda: '<div style="position:absolute;inset:0;background:linear-gradient(160deg,#4c1d95 0%,#7c3aed 55%,#ec4899 100%)"></div>'),
    'Wellyboot Games': dict(font='"Fredoka",sans-serif', weight=600, accent='#f2b632', box='#f2b632', box_text='#13261b',
                            stroke='#5a3a1e', bg=lambda: render.wb_bg(W, H)),
}


# ---------------------------------------------------------------- timing
def words(text):
    return (text or '').split()


MIN_SCENE = 1.2


def hook_length(text):
    """Long enough to read the whole hook at a glance (it is all there from the first frame)."""
    return min(2.8, max(1.5, 0.5 + 0.22 * len(words(text))))


def beat_length(text):
    """The words land one at a time, then stay long enough to read the line once."""
    n = len(words(text))
    return min(3.4, max(1.3, WORD_STEP * n + max(0.6, 0.12 * n)))


def frames_of(seconds):
    """Seconds rounded to whole video frames, so the pictures and the words cut on exactly the same frame."""
    return round(round(seconds * FPS) / FPS, 4)


def lengths(hook, beats, beat=None):
    """Seconds for [hook, beat 1, ..., end card]. With beat (seconds between beats) every cut lands on one."""
    grid = beat / 2 if beat and beat > 0.55 else beat         # slow tracks: cut on the half beat, or scenes drag
    body = music.snap([hook_length(hook)] + [beat_length(b) for b in beats], grid, MIN_SCENE)
    at, out = 0.0, []
    for d in body:                                            # whole frames, rounding where each cut falls (no drift)
        nxt = frames_of(at + d)
        out.append(round(nxt - at, 4))
        at = nxt
    end = END_SECONDS
    if at + end < MIN_TOTAL:
        end = MIN_TOTAL - at
    return out + [frames_of(end)]


def reveal(n, length):
    """When each word appears, in seconds from the start of its scene. The first is there from the first frame, and every
    word is showing by 60% of the scene, so the last one can still be read."""
    if n <= 1:
        return [0.0]
    step = min(WORD_STEP, 0.6 * length / n)
    return [round(k * step, 3) for k in range(n)]


# ---------------------------------------------------------------- the text layers (Chrome)
def caption_css(style):
    return (f'.rl-cap{{position:absolute;left:84px;right:150px;top:430px;bottom:690px;display:flex;align-items:center;'
            f'justify-content:center;text-align:center}}'
            f'.rl-cap p{{font-family:{style["font"]};font-weight:{style["weight"]};color:#fff;letter-spacing:-.01em;'
            f'text-wrap:balance;margin:0}}'
            f'.rl-beat{{line-height:1.12;-webkit-text-stroke:{12 if style["stroke"].startswith("#") else 10}px {style["stroke"]};'
            f'paint-order:stroke fill;text-shadow:0 6px 22px rgba(0,0,0,.45)}}'
            f'.rl-beat .rl-new{{color:{style["accent"]}}}'
            f'.rl-hook{{line-height:1.36}}'
            f'.rl-hook span{{background:{style["box"]};color:{style["box_text"]};padding:.04em .26em;border-radius:.16em;'
            f'-webkit-box-decoration-break:clone;box-decoration-break:clone;box-shadow:0 10px 30px rgba(0,0,0,.28)}}'
            f'.rl-scrim{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.18) 0%,rgba(0,0,0,.42) 35%,'
            f'rgba(0,0,0,.42) 62%,rgba(0,0,0,.25) 100%)}}')


SHOW_JS = ("function show(k){document.querySelectorAll('.rl-w').forEach(function(e,i){"
           "e.style.visibility=i<k?'visible':'hidden';e.classList.toggle('rl-new',i===k-1)})}")


def hook_body(text, size, scrim):
    return (('<div class="rl-scrim"></div>' if scrim else '')
            + f'<div class="rl-cap"><p class="rl-hook" style="font-size:{size}px"><span>{html.escape(text)}</span></p></div>')


def beat_body(text, size, scrim):
    spans = ' '.join(f'<span class="rl-w">{html.escape(w)}</span>' for w in words(text))
    return (('<div class="rl-scrim"></div>' if scrim else '')
            + f'<div class="rl-cap"><p class="rl-beat" style="font-size:{size}px">{spans}</p></div><script>{SHOW_JS}</script>')


def hook_size(text):
    return render.pick(text, [(18, 116), (32, 104), (55, 92), (90, 80), (999, 68)])


def beat_size(text):
    return render.pick(text, [(18, 112), (32, 100), (55, 88), (90, 76), (999, 64)])


def svg_body(path):
    """An svg drawn whole, centred, as large as fits with a margin."""
    return ('<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center">'
            f'<img src="{Path(path).resolve().as_uri()}" style="width:{W * 3 // 4}px;height:{H * 3 // 4}px;object-fit:contain"></div>')


def page(css, body, path):
    Path(path).write_text(render.page_html(css, body, W, H), encoding='utf-8')
    return Path(path).resolve().as_uri()


# ---------------------------------------------------------------- the plan
class Scene:
    def __init__(self, kind, text, length, visual=None):
        self.kind, self.text, self.length, self.visual = kind, text, length, visual or media.Picked()
        self.layers = []            # [(png, seconds)] for the text track
        self.background = None      # the png for a scene with no picture (or the end card)
        self.clip_start = 0.0


def plan(brand, key, d, track_name=None, tempos=None, stock=None, warn=print):
    """[Scene] for a parsed draft (render.parse): hook, beats, end card, with their lengths and pictures."""
    hook, beats = d.get('hook') or '', list(d.get('beats') or [])
    close = d.get('close') or 'Follow along.'
    beat = music.beat_seconds(track_name, tempos or {}) if track_name else None
    secs = lengths(hook, beats, beat)
    picks = media.choose(brand, key, d.get('visuals') or [], 1 + len(beats), stock=stock, warn=warn)
    scenes = [Scene('hook', hook, secs[0], picks[0])]
    scenes += [Scene('beat', b, s, p) for b, s, p in zip(beats, secs[1:-1], picks[1:])]
    scenes.append(Scene('end', close, secs[-1]))
    return scenes


def probe_length(path):
    try:
        p = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                           capture_output=True, text=True, timeout=60)
        return float(p.stdout.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0.0


# ---------------------------------------------------------------- ffmpeg
def motion(i, length, seed):
    """The crop that moves a picture PAN times the frame size across the frame: four directions, taken in turn."""
    d = f'{max(length, 0.1):.3f}'
    x, y = '(iw-ow)', '(ih-oh)'
    way = (seed + i) % 4
    if way == 0:
        return f"crop={W}:{H}:x='{x}/2':y='{y}*(1-t/{d})'"           # up
    if way == 1:
        return f"crop={W}:{H}:x='{x}*t/{d}':y='{y}/2'"               # left to right
    if way == 2:
        return f"crop={W}:{H}:x='{x}/2':y='{y}*t/{d}'"               # down
    return f"crop={W}:{H}:x='{x}*(1-t/{d})':y='{y}/2'"                # right to left


def cover(scale=1.0):
    w, h = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    return f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}'


def command(scenes, text_list, out, seed=0, track=None, start=0.0):
    """The ffmpeg command for the whole video (pure: nothing is run)."""
    total = round(sum(s.length for s in scenes), 3)
    cmd = ['ffmpeg', '-y', '-loglevel', 'error']
    parts = []
    for i, s in enumerate(scenes):
        L = f'{s.length:.4f}'
        tail = f',setsar=1,fps={FPS},format=yuv420p,trim=duration={L},setpts=PTS-STARTPTS[b{i}]'
        if s.kind == 'end':
            cmd += ['-loop', '1', '-framerate', str(FPS), '-t', L, '-i', str(s.background)]
            parts.append(f'[{i}:v]{cover(1.04)},{motion(2, s.length, 0)}{tail}')
        elif s.visual.kind == 'video':
            cmd += ['-ss', f'{s.clip_start:.3f}', '-t', L, '-i', str(s.visual.path)]
            parts.append(f'[{i}:v]{cover()},fps={FPS},tpad=stop_mode=clone:stop_duration={L}{tail}')
        else:
            src = s.background or s.visual.path
            cmd += ['-loop', '1', '-framerate', str(FPS), '-t', L, '-i', str(src)]
            parts.append(f'[{i}:v]{cover(PAN)},{motion(i, s.length, seed)}{tail}')
    n = len(scenes)
    cmd += ['-f', 'concat', '-safe', '0', '-i', str(text_list)]
    parts.append(''.join(f'[b{i}]' for i in range(n)) + f'concat=n={n}:v=1:a=0[bg]')
    parts.append(f'[{n}:v]fps={FPS},format=rgba[tx]')
    parts.append('[bg][tx]overlay=0:0:format=auto:eof_action=repeat,format=yuv420p[v]')
    audio = []
    if track:
        cmd += music.input_args(track)
        parts.append(music.audio_filter(n + 1, total, start))
        audio = music.output_args(total)
    cmd += ['-filter_complex', ';'.join(parts), '-map', '[v]', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19',
            '-pix_fmt', 'yuv420p', '-r', str(FPS)] + audio + ['-t', f'{total:.3f}', '-movflags', '+faststart', str(out)]
    return cmd


def concat_list(layers, path):
    """An ffmpeg concat list showing each png for its seconds (the last is listed twice, as the format needs)."""
    def quoted(png):                # forward slashes on Windows too; a ' in a path (C:/Users/O'Brien) closes and reopens
        return "file '" + Path(png).resolve().as_posix().replace("'", "'\\''") + "'"
    lines = ['ffconcat version 1.0']
    for png, secs in layers:
        lines += [quoted(png), f'duration {secs:.3f}']
    if layers:
        lines.append(quoted(layers[-1][0]))
    Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    if p.returncode:
        raise RuntimeError('ffmpeg failed: ' + ' | '.join(p.stdout.strip().splitlines()[-4:]))


# ---------------------------------------------------------------- one video
def build(brand, key, d, folder, track=None, track_name=None, start=0.0, tempos=None, stock=None, warn=print,
          footnote_html=''):
    """Make folder/video.mp4, folder/frames/frame_NN.png and folder/cover.png. -> manifest fields."""
    folder = Path(folder)
    style = STYLE[brand]
    t = render.T[brand]
    scenes = plan(brand, key, d, track_name, tempos, stock, warn)
    seed = media.stable(key) % 4
    work = Path(tempfile.mkdtemp(prefix='reel-'))
    try:
        css = t['css'] + caption_css(style)
        blank = work / 'blank.png'
        from PIL import Image
        Image.new('RGBA', (W, H), (0, 0, 0, 0)).save(blank)
        pages = []
        bg_png = None
        for i, s in enumerate(scenes):
            if s.kind == 'end':
                s.background = work / 'end.png'
                pages.append((page(t['css'], t['vend'](s.text, W, H) + footnote_html, work / 'end.html'), [(None, s.background)]))
                s.layers = [(blank, s.length)]
                continue
            if s.visual.kind is None:
                if bg_png is None:
                    bg_png = work / 'bg.png'
                    pages.append((page(t['css'], style['bg'](), work / 'bg.html'), [(None, bg_png)]))
                s.background = bg_png
            elif s.visual.kind == 'image' and s.visual.path.suffix.lower() == '.svg':
                s.background = work / f'svg_{i:02d}.png'      # ffmpeg cannot read an svg: Chrome draws it on the brand's background
                pages.append((page(t['css'], style['bg']() + svg_body(s.visual.path), work / f'svg_{i:02d}.html'),
                              [(None, s.background)]))
            elif s.visual.kind == 'video':
                have = probe_length(s.visual.path)
                s.clip_start = CLIP_SKIP if have >= s.length + CLIP_SKIP + 0.5 else 0.0
            scrim = s.visual.kind is not None
            if s.kind == 'hook':
                png = work / f'text_{i:02d}.png'
                pages.append((page(css, hook_body(s.text, hook_size(s.text), scrim) + footnote_html, work / f'text_{i:02d}.html'),
                              [(None, png)]))
                s.layers = [(png, s.length)]
            else:
                n = len(words(s.text))
                times = reveal(n, s.length) + [s.length]
                steps, s.layers = [], []
                for k in range(1, n + 1):
                    png = work / f'text_{i:02d}_{k:02d}.png'
                    steps.append((f'show({k})', png))
                    s.layers.append((png, round(times[k] - times[k - 1], 3)))
                pages.append((page(css, beat_body(s.text, beat_size(s.text), scrim) + footnote_html, work / f'text_{i:02d}.html'), steps))
        profile = tempfile.mkdtemp(prefix='reel-chrome-')
        try:
            cdp.screenshots(render.CHROME, profile, pages, W, H)
        finally:
            shutil.rmtree(profile, ignore_errors=True)
        text_list = work / 'text.txt'
        concat_list([layer for s in scenes for layer in s.layers], text_list)
        mp4 = folder / 'video.mp4'
        run(command(scenes, text_list, mp4, seed, track, start))
        # Stills of each scene with all its words showing, then the cover (the hook).
        frames = folder / 'frames'
        frames.mkdir(parents=True, exist_ok=True)
        at = 0.0
        for i, s in enumerate(scenes, 1):
            at += s.length
            run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', f'{max(0.0, at - 0.2):.3f}', '-i', str(mp4), '-frames:v', '1',
                 str(frames / f'frame_{i:02d}.png')])
        shutil.copyfile(frames / 'frame_01.png', folder / 'cover.png')
        now = max(p.stat().st_mtime for p in frames.iterdir()) + 1
        os.utime(mp4, (now, now))           # the stills come from the video, so it is not "older than its frames"
        return {'frames': len(scenes), 'scenes': [round(s.length, 3) for s in scenes],
                'visuals': [s.visual.record(media.media_dir()) for s in scenes if s.kind != 'end']}
    finally:
        shutil.rmtree(work, ignore_errors=True)
