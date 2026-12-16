#!/usr/bin/env python3
"""Build the game trend videos that need footage from the owner's PC, and send them to the app's Trends page.

    python trend_build.py --game                           # the game records each shot (MUCKIN_EXE, MUCKIN_CAPTURE_SCRIPT)
    python trend_build.py                                  # footage from footage/<draft key>/ (recorded by hand)
    python trend_build.py --clips D:\\Recordings           # footage from another folder
    python trend_build.py --capture "MuckIn.exe -muckin-capture {shot} -muckin-capture-seconds {seconds} -muckin-capture-out {out}"
    python trend_build.py --dry-run                        # list the waiting game drafts and the footage each needs; claims nothing
    python trend_build.py --only WB-T01 --limit 3 --clean  # as in pull.py

A draft whose "buildOn" is "local" needs game footage (Wellyboot Games: the Unity game Muck In), which only the owner's PC can
make. pull.py, on the home server, never claims those. This script does, on the PC. Its content lists the shots:

    Shots:
    - 0-3 s: paddocks \u2014 the pig wallows while the farmer watches
    - 3-5 s: yard \u2014 the farmer gives up

Each line is the start and end in the video (seconds), the game's shot name (overview, fields, orchard, yard, paddocks, shop,
or any other the game knows), then what happens. For each draft it:

  1. prints the trend: title, the trending sound and use-by date, the on-screen text and the shot list;
  2. gets one clip per shot from the footage source:
       --game: runs the game's capture mode once per shot. On Windows, with MUCKIN_CAPTURE_SCRIPT set:
         powershell -ExecutionPolicy Bypass -File <MUCKIN_CAPTURE_SCRIPT> -Exe <MUCKIN_EXE> -Shot <name> -Seconds <n> -Out <file>
         Otherwise: <MUCKIN_EXE> -muckin-capture <name> -muckin-capture-seconds <n> -muckin-capture-out <file>.
         The seconds are the shot's length rounded up to whole seconds (at least 1).
       --capture "<command>": any command, run once per shot; it must write a clip to {out}. Placeholders: {shot} the shot
         name, {n} its number (1, 2, ...), {seconds} its whole seconds, {description} what happens, {key} the draft key,
         {out} the file to write. Each placeholder is one argument (spaces and quotes in it are safe); no shell is used.
       --clips DIR (the default, "footage"): DIR/<draft key>/shot-01.mp4, shot-02.mp4, ... (.mp4, .mov, .mkv, .webm or .avi),
         recorded by the owner with OBS or Unity Recorder. With no shot-NN files, the first video files there, in name order;
  3. trims each clip to its shot's length (a clip that is too short holds its last frame, with a warning), joins them, puts
     the draft's on-screen text on top in the Wellyboot Games style, as a vertical 1080x1920 H.264 video with fast start and
     no music (the trending sound is added in TikTok);
  4. sends it exactly as pull.py does (the video and its cover, then the post with kind "trend"), and reports the result, so it
     lands on the app's Trends page.

Missing footage is not a failure: the script says which files to record and where, and leaves the draft. In the --clips mode a
draft is only claimed once its clips are all there, so it stays waiting in the app. With --game or --capture a capture that
fails (its "Capture failed: <reason>" line is shown) or writes no clip leaves the draft claimed until its 30 minutes end; then
it is offered again.

The on-screen text: the hook, each beat, then the close, each shown for an equal share of the video. "Shots:" lines are never
shown.

Settings and exit codes as in pull.py: PUBLISHER_URL, PUBLISHER_IMPORT_KEY (scope "build" or "full"). Exit 0 if every claimed
draft was built or is waiting for footage (or nothing was waiting), 1 if a draft failed or the app refused something, 2 for
missing settings or bad options. Work folder: out-trends/ (--out to change it).
"""
import argparse, collections, json, math, os, re, shlex, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path

import motion
import publisher_push as pp
import pull
import render
from lib import slug, typo
from package import SAFE_ID
import package

HERE = Path(__file__).resolve().parent
WORK = 'out-trends'
CLIPS = 'footage'
W, H, FPS = 1080, 1920, 30
STYLE_BRAND = 'Wellyboot Games'
VIDEO_EXT = ('.mp4', '.mov', '.mkv', '.webm', '.avi')
CAPTURE_TIMEOUT = 600               # seconds one capture command may take
MAX_SHOT = 60                       # seconds: the app's limit for one shot
PLACEHOLDERS = ('{key}', '{shot}', '{n}', '{seconds}', '{description}', '{out}')
SHOT_LINE = re.compile(r'^\s*(?:[-*\u2022]\s*)?(\d+(?:\.\d+)?)\s*(?:s\s*)?[\u2013\u2014-]\s*(\d+(?:\.\d+)?)\s*s?\s*:\s*'
                       r'([A-Za-z0-9_-]+)(?:\s*(?:[\u2013\u2014]|\s-)\s*(.*?))?\s*$')
# One shot: start and end (seconds in the video), the game's shot name (overview, paddocks, ...) and what happens.
Shot = collections.namedtuple('Shot', 'start end name what')
GAME_SETTINGS = ('MUCKIN_EXE', 'MUCKIN_CAPTURE_SCRIPT')
CAPTURE_FAILED = re.compile(r'^\s*Capture failed:.*$', re.M)
HEADING = re.compile(r'^\s*(Hook|Beats|Close|Shots|Sub|Slides|End|Stat|Label|Quote|By|Footnote on asset|Caption)\s*:', re.I)


# ---------------------------------------------------------------- the draft's script
def shots_of(content):
    """-> ([Shot], [problems]). The "Shots:" list: one "start-end s: shot name — what happens" line per shot."""
    shots, problems, inside = [], [], False
    for line in (content or '').replace('\r\n', '\n').split('\n'):
        if HEADING.match(line):
            inside = bool(re.match(r'^\s*Shots\s*:', line, re.I))
            if inside and line.split(':', 1)[1].strip():
                problems.append(f'put each shot on its own line under "Shots:", not after it: {line.strip()!r}')
            continue
        if not inside or not line.strip():
            continue
        m = SHOT_LINE.match(line)
        if not m:
            problems.append(f'a shot must read "0-3 s: paddocks \u2014 what happens", not {line.strip()!r}')
            continue
        start, end, name, what = float(m.group(1)), float(m.group(2)), m.group(3), (m.group(4) or '').strip()
        if not 0 < end - start <= MAX_SHOT:
            problems.append(f'the shot {line.strip()!r} must end after it starts, and last at most {MAX_SHOT} s')
            continue
        shots.append(Shot(start, end, name, what))
    return shots, problems


def without_shots(content):
    """The content with the "Shots:" list taken out, so render.parse sees only the on-screen text."""
    out, inside = [], False
    for line in (content or '').replace('\r\n', '\n').split('\n'):
        if HEADING.match(line):
            inside = bool(re.match(r'^\s*Shots\s*:', line, re.I))
            if inside:
                continue
        if inside and line.strip():
            continue
        out.append(line)
    return '\n'.join(out)


def on_screen(draft):
    """-> [the text shown on top, in order]: the hook (or the title), each beat, then the close."""
    d = render.parse(without_shots(draft.get('content') or ''), 'Text-on-screen video')
    items = [d.get('hook') or str(draft.get('title') or '').strip()] + d['beats'] + ([d['close']] if d.get('close') else [])
    return [typo(t) for t in items if t and t.strip()]


def seconds(value):
    return f'{value:g}'


def length_of(shot):
    """How long the shot is in the video, in seconds."""
    return round(shot.end - shot.start, 3)


def capture_seconds(shot):
    """How long the game records for a shot: its length rounded up to whole seconds, at least 1."""
    return max(1, math.ceil(length_of(shot) - 1e-9))


def told(shot):
    """The shot as the owner reads it: "paddocks — the pig wallows"."""
    return f'{shot.name} \u2014 {shot.what}' if shot.what else shot.name


# ---------------------------------------------------------------- footage
def natural(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', name)]


def shot_file(folder, n):
    """The owner's recording for shot n (1-based), with any of the video extensions, or None."""
    for ext in VIDEO_EXT:
        for name in (f'shot-{n:02d}{ext}', f'shot-{n}{ext}'):
            if (folder / name).is_file():
                return folder / name
    return None


def clips_in(clips_dir, key, shots):
    """-> ([clip per shot], None) when the folder has them all, else (None, [what to record, one line each])."""
    folder = Path(clips_dir) / key
    named = [shot_file(folder, n) for n in range(1, len(shots) + 1)]
    if all(named):
        return named, None
    if not any(named) and folder.is_dir():
        found = sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXT), key=lambda f: natural(f.name))
        if len(found) >= len(shots):
            return found[:len(shots)], None
    todo = []
    for n, (shot, have) in enumerate(zip(shots, named), 1):
        if not have:
            todo.append(f'{folder / f"shot-{n:02d}.mp4"}  ({seconds(length_of(shot))} s: {told(shot)})')
    return None, todo


def fill(template_args, values):
    """Put the values into each argument of the template. Each placeholder stays inside its own argument: no shell, no splitting."""
    out = []
    for arg in template_args:
        for name, value in values.items():
            arg = arg.replace('{' + name + '}', str(value))
        out.append(arg)
    return out


def split_command(template):
    """The --capture template as arguments. On Windows, quotes around an argument are removed (shlex keeps them there)."""
    if os.name == 'nt':
        return [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in shlex.split(template, posix=False)]
    return shlex.split(template)


def run_capture(args, timeout):
    """Run one capture command. -> (exit code, output). A command that cannot start or takes too long gives a code of -1."""
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                           timeout=timeout, cwd=str(HERE))
        return p.returncode, p.stdout
    except FileNotFoundError:
        return -1, f'the command {args[0]!r} was not found'
    except subprocess.TimeoutExpired:
        return -1, f'the command took longer than {timeout} seconds and was stopped'
    except OSError as e:
        return -1, f'the command could not start ({type(e).__name__})'


def game_command(env, windows=None):
    """The --game command as template arguments, from MUCKIN_EXE and (on Windows) MUCKIN_CAPTURE_SCRIPT.
    -> (args, None) or (None, the problem). On Windows with the script: the game repo's tools/capture-shot.ps1, which
    prints "Capture failed: <reason>" when it fails. Elsewhere, or without the script: the game's own options."""
    windows = os.name == 'nt' if windows is None else windows
    exe, script = (env.get('MUCKIN_EXE') or '').strip(), (env.get('MUCKIN_CAPTURE_SCRIPT') or '').strip()
    if not exe:
        return None, ('--game needs MUCKIN_EXE, the full path of MuckIn.exe (and on Windows MUCKIN_CAPTURE_SCRIPT, the full '
                      'path of tools\\capture-shot.ps1 in the game repo). See README, "Game trend videos (on your PC)".')
    if windows and script:
        return ['powershell', '-ExecutionPolicy', 'Bypass', '-File', script, '-Exe', exe, '-Shot', '{shot}',
                '-Seconds', '{seconds}', '-Out', '{out}'], None
    return [exe, '-muckin-capture', '{shot}', '-muckin-capture-seconds', '{seconds}', '-muckin-capture-out', '{out}'], None


def values_for(key, n, shot, out):
    """The placeholders for one shot. {shot} is the game's shot name; {n} its number; {seconds} whole seconds."""
    return {'key': key, 'shot': shot.name, 'n': n, 'seconds': capture_seconds(shot), 'description': shot.what, 'out': str(out)}


def capture(args, key, shots, folder, timeout=CAPTURE_TIMEOUT, runner=run_capture):
    """Run the capture command (template arguments) for each shot into folder/capture/.
    -> ([clip per shot], None) or (None, [problems])."""
    out_dir = Path(folder) / 'capture'
    out_dir.mkdir(parents=True, exist_ok=True)
    clips = []
    for n, shot in enumerate(shots, 1):
        out = (out_dir / f'shot-{n:02d}.mp4').resolve()
        if out.exists():
            out.unlink()
        code, text = runner(fill(args, values_for(key, n, shot, out)), timeout)
        if code != 0 or not out.is_file() or not out.stat().st_size:
            failed = CAPTURE_FAILED.findall(text or '')
            why = f'it exited with code {code}' if code else 'it wrote no clip'
            said = failed[-1].strip() if failed else pull.tail(text, 4)
            return None, [f'shot {n} ({told(shot)}): the capture command failed, {why}: {said}']
        clips.append(out)
    return clips, None


def probe(path, run=subprocess.run):
    """The clip's length in seconds, or None if ffprobe cannot read it as a video."""
    try:
        p = run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'format=duration:stream=codec_type',
                 '-of', 'json', str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=60)
        data = json.loads(p.stdout or '{}')
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    if p.returncode or not data.get('streams'):
        return None
    try:
        return float(data.get('format', {}).get('duration'))
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- the text on top (Wellyboot Games style)
OVERLAY_CSS = render.WB_CSS + 'html,body{background:transparent}'
CAPTION_LINE = 24                                    # characters a caption line may hold, as in the game's promo videos


def caption_lines(text):
    """Break the text into as few lines of at most CAPTION_LINE characters as it needs, as even in length as possible
    (a word longer than a line keeps a line of its own)."""
    words = text.split() or ['']
    best = {0: (0, [])}                              # words used -> (longest line, lines), fewest lines first
    for _ in range(len(words)):
        nxt = {}
        for used, (longest, lines) in best.items():
            for end in range(used + 1, len(words) + 1):
                line = ' '.join(words[used:end])
                if len(line) > CAPTION_LINE and end > used + 1:
                    break
                cand = (max(longest, len(line)), lines + [line])
                if end not in nxt or cand[0] < nxt[end][0]:
                    nxt[end] = cand
        if len(words) in nxt:
            return nxt[len(words)][1]
        best = nxt
    return words


def overlay_body(text, last):
    """The caption in the style of the game's own promo videos: white Fredoka with a thick mud-brown outline and a soft
    drop shadow, centred near the top, clear of TikTok's own buttons. No panel and no lock-up."""
    lines = caption_lines(text)
    sz = min(98, int(2050 / max(len(l) for l in lines)))
    rows = ''.join(f'<div style="height:118px;line-height:118px;white-space:nowrap">{render.esc(l)}</div>' for l in lines)
    return (f'<div style="position:absolute;left:0;right:0;top:300px;text-align:center;font-family:Fredoka,sans-serif;'
            f'font-weight:600;font-size:{sz}px;color:#fff;-webkit-text-stroke:18px #5a3a1e;paint-order:stroke fill;'
            f'text-shadow:0 8px 0 rgba(0,0,0,.35)">{rows}</div>')


def chrome_overlay(text, last, png, run=subprocess.run):
    """Render one transparent 1080x1920 PNG with Chrome (render.py's fonts and Wellyboot Games tokens)."""
    png = Path(png).resolve()                       # Chrome reads a relative --screenshot path from its own folder
    page = png.with_suffix('.html')
    page.write_text(render.page_html(OVERLAY_CSS, overlay_body(text, last), W, H), encoding='utf-8')
    profile = tempfile.mkdtemp(prefix='trend-chrome-')
    try:
        for _ in range(render.SHOT_TRIES):
            try:
                run([render.CHROME, '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
                     '--force-device-scale-factor=1', f'--user-data-dir={profile}', f'--window-size={W},{H}',
                     '--default-background-color=00000000', '--virtual-time-budget=3000', f'--screenshot={png}', page.resolve().as_uri()],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
                continue
            from PIL import Image
            try:
                with Image.open(png) as im:
                    if im.size == (W, H):
                        return
            except OSError:
                pass
        raise RuntimeError(f'Chrome could not make {Path(png).name} (is Chrome installed? see README set-up step 3)')
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def windows(n, total):
    """Equal shares of the video for n texts -> [(from, to)] in seconds."""
    step = total / n
    return [(round(i * step, 3), round(total if i == n - 1 else (i + 1) * step, 3)) for i in range(n)]


def video_command(clips, lengths, overlays, spans, out):
    """The ffmpeg command (pure: nothing is run). Each clip is cut to its length (held on its last frame if short), scaled to
    fill 1080x1920 and cropped in the middle; they are joined, each overlay is shown in its span, and motion.py's progress bar
    runs along the top. No audio: a trend's sound is added in the app."""
    total = round(sum(lengths), 3)
    cmd = ['ffmpeg', '-y', '-loglevel', 'error']
    for clip, length in zip(clips, lengths):
        cmd += ['-t', f'{length:.3f}', '-i', str(clip)]
    for png in overlays:
        cmd += ['-loop', '1', '-framerate', str(FPS), '-t', f'{total:.3f}', '-i', str(png)]
    parts = []
    for i, length in enumerate(lengths):
        parts.append(f'[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},format=yuv420p,'
                     f'tpad=stop_mode=clone:stop_duration={length:.3f},trim=duration={length:.3f},setpts=PTS-STARTPTS[c{i}]')
    parts.append(''.join(f'[c{i}]' for i in range(len(clips))) + f'concat=n={len(clips)}:v=1:a=0[j0]')
    prev = '[j0]'
    for k, (a, b) in enumerate(spans, 1):
        parts.append(f"{prev}[{len(clips) + k - 1}:v]overlay=0:0:enable='between(t,{a:.3f},{b - 0.001:.3f})'[j{k}]")
        prev = f'[j{k}]'
    parts.append(f'color=c={motion.accent_for(STYLE_BRAND)}:s={W}x{motion.BAR_H}:r={FPS}:d={total:.3f},format=yuv420p[bar]')
    parts.append(f'{prev}drawbox=x=0:y=0:w=iw:h={motion.BAR_H}:color=white@0.18:t=fill[tr]')
    parts.append(f"[tr][bar]overlay=x='-W+W*t/{total:.3f}':y=0:eval=frame:shortest=1,format=yuv420p[v]")
    cmd += ['-filter_complex', ';'.join(parts), '-map', '[v]', '-t', f'{total:.3f}', '-c:v', 'libx264', '-preset', 'veryfast',
            '-crf', '20', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-an', '-movflags', '+faststart', str(out)]
    return cmd


def cover_command(video, png, at):
    return ['ffmpeg', '-y', '-loglevel', 'error', '-ss', f'{at:.3f}', '-i', str(video), '-frames:v', '1', str(png)]


def run_ffmpeg(cmd):
    """-> None, or the last lines ffmpeg printed when it failed."""
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    except OSError:
        return 'ffmpeg was not found (README set-up step 1)'
    return pull.tail(p.stdout) if p.returncode else None


# ---------------------------------------------------------------- one draft
class Waiting(Exception):
    """The footage is not there yet: the draft is left for later, not failed."""
    def __init__(self, lines):
        super().__init__('\n'.join(lines))
        self.lines = lines


class Trends(pull.Build):
    def __init__(self, client, url, key, work, clips=CLIPS, command=None, timeout=CAPTURE_TIMEOUT, overlay=chrome_overlay,
                 capture_runner=run_capture, transport=pp.urllib_transport, sleep=time.sleep, say=None, clean=False):
        super().__init__(client, url, key, work, transport=transport, sleep=sleep, say=say, clean=clean)
        self.clips, self.command, self.timeout = clips, command, timeout
        self.overlay, self.capture_runner = overlay, capture_runner


def describe(b, draft, shots):
    """Print the trend, its sound, its on-screen text and its shot list."""
    key = draft.get('key')
    b.say(f'{key}  {str(draft.get("title") or "").strip()}  ({pull.name_of(draft.get("brand")) or "no brand"})')
    b.say(f'    sound: {str(draft.get("trendSound") or "").strip() or "none given"}'
          + (f'  (use by {draft["trendUseBy"]})' if draft.get('trendUseBy') else ''))
    for i, text in enumerate(on_screen(draft), 1):
        b.say(f'    text {i}: {text}')
    for n, shot in enumerate(shots, 1):
        b.say(f'    shot {n}: {seconds(shot.start)}-{seconds(shot.end)} s ({seconds(length_of(shot))} s): {told(shot)}')


def missing_text(key, todo):
    return [f'{key}  waiting for footage. Record these clips, then run trend_build.py again:'] + [f'    {t}' for t in todo]


def footage(b, draft, shots, folder):
    """-> [clip per shot]. Raises Waiting with what to record (or what the capture said)."""
    key = draft['key']
    if b.command:
        clips, problems = capture(b.command, key, shots, folder, b.timeout, b.capture_runner)
        if problems:
            raise Waiting([f'{key}  waiting for footage: the game capture did not make every clip.'] + [f'    {p}' for p in problems])
        return clips
    clips, todo = clips_in(b.clips, key, shots)
    if todo:
        raise Waiting(missing_text(key, todo))
    return clips


def build_trend(b, draft):
    """Make the video and send the post. -> (built?, [messages]). Raises Waiting, pull.Stale or pull.Stop."""
    key, token = draft['key'], draft['claimToken']
    if not (SAFE_ID.match(key) and len(key) <= 40):
        return False, [pull.message('error', 'draft-key', f'the key {key!r} is not usable (letters, numbers, - and _ only, up to 40)')]
    if str(draft.get('format') or '').lower() != 'video':
        return False, [pull.message('error', 'shots', 'a draft that needs game footage must be a video')]
    shots, problems = shots_of(draft.get('content'))
    if problems or not shots:
        return False, [pull.message('error', 'shots', p) for p in problems or ['the content has no "Shots:" list, so there is nothing to record']]
    describe(b, draft, shots)
    folder = b.work / key
    clips = footage(b, draft, shots, folder)          # before the folder is emptied: a capture writes into it
    for old in (folder.iterdir() if folder.is_dir() else []):
        if old.name == 'capture':
            continue                                    # this run's clips, when they come from the game's capture
        if old.is_dir() and not old.is_symlink():
            shutil.rmtree(old)
        else:
            old.unlink()
    folder.mkdir(parents=True, exist_ok=True)
    messages = []
    if pull.name_of(draft.get('brand')) != STYLE_BRAND:
        messages.append(pull.message('warning', 'style', f'the text is in the {STYLE_BRAND} style, the only one for game footage'))
    lengths = [length_of(s) for s in shots]
    bad = []
    for n, (clip, length) in enumerate(zip(clips, lengths), 1):
        have = probe(clip)
        if have is None:
            bad.append(f'    {clip}  is not a video ffmpeg can read: record shot {n} again ({told(shots[n - 1])})')
        elif have + 0.05 < length:
            messages.append(pull.message('warning', 'footage', f'shot {n} is {have:.1f} s but should be {seconds(length)} s, '
                                                              'so its last frame is held to fill it'))
    if bad:
        raise Waiting([f'{key}  waiting for footage:'] + bad)

    pull.extend_lease(b, key, token)                   # the video can take a while
    texts = on_screen(draft)
    total = round(sum(lengths), 3)
    spans = windows(len(texts), total)
    out = folder / STYLE_BRAND / f'{key}_{slug(str(draft.get("title") or key)) or "trend"}'
    (out / 'overlays').mkdir(parents=True)
    pngs = []
    try:
        for i, text in enumerate(texts):
            png = out / 'overlays' / f'text_{i + 1:02d}.png'
            b.overlay(text, i == len(texts) - 1, png)
            pngs.append(png)
    except (RuntimeError, OSError) as e:
        return False, messages + [pull.message('error', 'render', str(e))]
    video = out / 'video.mp4'
    why = run_ffmpeg(video_command(clips, lengths, pngs, spans, video))
    if why or not video.is_file():
        return False, messages + [pull.message('error', 'video', f'ffmpeg could not make the video: {why or "no file"}')]
    why = run_ffmpeg(cover_command(video, out / 'cover.png', min(0.5, total / 2)))
    if why:
        messages.append(pull.message('warning', 'cover', f'no cover image, the app picks its own: {why}'))

    sheet = folder / 'posts.csv'
    row, _ = pull.draft_row(dict(draft, music='off', kind='trend'))   # silent, and always a trend
    pull.write_sheet(sheet, row)
    entry = dict(asset=key, brand=row['Brand'], title=row['Title'], folder=str(out.relative_to(folder)).replace(os.sep, '/'),
                 frames=len(texts), video=True, text=texts, footnote='', cover=(out / 'cover.png').is_file(),
                 shots=[{'from': s.start, 'to': s.end, 'name': s.name, 'shows': s.what} for s in shots])
    (folder / 'manifest.json').write_text(json.dumps([entry], indent=1, ensure_ascii=False), encoding='utf-8')
    written, skipped, _ = package.run(folder, sheet, {key})
    if not written:
        return False, messages + [pull.message('error', 'package', 'nothing was packaged (is the platform or brand set?)')]
    pull.extend_lease(b, key, token)                   # also proves the draft was not edited meanwhile
    return pull.send_post(b, key, sheet, folder, messages)


def handle(b, draft):
    """-> 'built', 'failed', 'stale', 'problem' or 'waiting'. Raises pull.Stop."""
    key = draft['key']
    try:
        built, messages = build_trend(b, draft)
    except Waiting as e:
        for line in e.lines:
            b.say(line)
        b.say('    Nothing was sent. The draft stays claimed by this run until its 30 minutes end, then it is offered again.')
        return 'waiting'
    except pull.Stale:
        b.say(pull.STALE_TEXT.format(key=key))
        return 'stale'
    except OSError as e:
        built, messages = False, [pull.message('error', 'files', f'{type(e).__name__} while building: {e.filename or ""}')]
    outcome = pull.report(b, draft, built, messages)
    if b.clean and built and outcome in ('built', 'stale') and SAFE_ID.match(key):
        pull.remove_work_folder(b.work, b.work / key)
    errors = [m for m in messages if m['level'] == 'error']
    warns = [m for m in messages if m['level'] == 'warning']
    if outcome == 'stale':
        b.say(pull.STALE_TEXT.format(key=key) + (' (The post was already sent; the next build will replace it.)' if built else ''))
    elif outcome == 'built':
        b.say(f'{key}  built, sent to Trends, to post by hand with its sound' + (f' ({len(warns)} warning(s))' if warns else ''))
    elif outcome == 'failed':
        b.say(f'{key}  failed, not sent ({len(errors)} problem(s)); the app has the reasons')
    for m in errors + warns:
        b.say(f'    {m["level"]} {m["rule"]}: {m["detail"]}')
    return outcome


# ---------------------------------------------------------------- the run
def ready(b, draft):
    """For the --clips mode before claiming: -> (True, []) when every clip is there, else (False, [lines to print])."""
    shots, problems = shots_of(draft.get('content'))
    if problems or not shots:
        return True, []                                   # claimed, so the app is told what is wrong with it
    clips, todo = clips_in(b.clips, draft.get('key'), shots)
    return (True, []) if clips else (False, missing_text(draft.get('key'), todo))


def run(url, key, work=WORK, limit=pull.DEFAULT_LIMIT, only=None, dry_run=False, clips=CLIPS, command=None, timeout=CAPTURE_TIMEOUT,
        transport=pp.urllib_transport, sleep=time.sleep, say=None, overlay=chrome_overlay, capture_runner=run_capture, builder=None,
        clean=False):
    say = say or pp.Say(key)
    only = {k.lower() for k in only} if only else None
    client = pull.DraftClient(url, key, transport, sleep)
    b = Trends(client, url, key, Path(work), clips, command, timeout, overlay, capture_runner, transport, sleep, say, clean)
    if clean and not dry_run:
        pruned = pull.prune_old(work)
        if pruned:
            say(f'--clean: deleted {len(pruned)} draft folder(s) older than 24 hours: {", ".join(pruned)}')
    try:
        waiting = None
        if dry_run or not command:
            waiting = client.list_queued().get('drafts')
            if not isinstance(waiting, list):
                say('The app did not answer with a list of drafts. Is it the right version of the app?')
                return 1
            waiting = [d for d in waiting if isinstance(d, dict) and pull.needs_local(d) and pull.wanted_key(only, d.get('key'))]
        if dry_run:
            if not waiting:
                say('Dry run: no drafts need game footage. Nothing was claimed.')
                return 0
            say(f'Dry run: {len(waiting)} draft(s) need game footage. Nothing was claimed.')
            for d in waiting:
                shots, problems = shots_of(d.get('content'))
                describe(b, d, shots)
                for p in problems:
                    say(f'    problem: {p}')
                if command and shots:
                    say('    the game capture runs once per shot, the first: '
                        + ' '.join(fill(command, values_for(d.get('key'), 1, shots[0], 'shot-01.mp4'))))
                elif shots and not problems:
                    ok, lines = ready(b, d)
                    say(f'    footage ready in {Path(clips) / d.get("key")}' if ok else '\n'.join(['    footage missing, record:'] + lines[1:]))
            return 0
        keys = None
        if not command:
            fit = []
            for d in waiting:
                ok, lines = ready(b, d)
                if ok:
                    fit.append(d['key'])
                else:
                    for line in lines:
                        say(line)
            if waiting and len(fit) < len(waiting):
                say(f'{len(waiting) - len(fit)} draft(s) are waiting for footage; they stay waiting in the app. Nothing was sent for them.')
            if not fit:
                say('Nothing to build.' if not waiting else 'Nothing else to build.')
                return 0
            keys = sorted(fit)[:pull.MAX_LIMIT]
            limit = min(limit, len(keys))
        elif only:
            keys, limit = sorted(only), min(limit, len(only))
        claimed = client.claim(limit, builder or socket.gethostname()[:100], keys, 'local').get('drafts')
        if not isinstance(claimed, list):
            say('The app did not answer with a list of drafts. Is it the right version of the app?')
            return 1
    except pp.Unauthorized:
        say('The import key was refused (401): it is wrong or revoked. Make a new one in the app under System > Import keys.')
        return 1
    except pp.Unreachable as e:
        say(f'Could not reach {url} ({e}). Nothing was claimed.')
        return 1
    except pp.RateLimited as e:
        say(f'Stopped: {e}. Try again later.')
        return 1
    except pp.ApiError as e:
        say(('The app would not allow this: ' if e.status == 403 else 'The app said no: ') + '; '.join(pp.describe_error(e)))
        if e.status == 403:
            say('The import key needs the "build" scope (or "full"). Make one in the app under System > Import keys.')
        elif e.status in (400, 422):
            say('Is the app up to date? It needs to know "buildOn" in a claim.')
        return 1

    if not claimed:
        say('Nothing to build.')
        return 0
    counts = {'built': 0, 'failed': 0, 'stale': 0, 'problem': 0, 'waiting': 0}
    unbuilt, stopped = [], None
    Path(work).mkdir(parents=True, exist_ok=True)
    say(f'Claimed {len(claimed)} draft(s) that need game footage.')
    for i, draft in enumerate(claimed):
        if not (isinstance(draft, dict) and draft.get('key') and draft.get('claimToken') and isinstance(draft.get('revision'), int)):
            say('A claimed draft came without a key, claim token or revision, so it was left alone.')
            counts['problem'] += 1
            continue
        if (keys and draft['key'].lower() not in {k.lower() for k in keys}) or not pull.needs_local(draft):
            unbuilt.append(draft['key'])
            continue
        try:
            counts[handle(b, draft)] += 1
        except pull.Stop as e:
            stopped = str(e)
            unbuilt += [d.get('key') for d in claimed[i:] if isinstance(d, dict) and d.get('key')]
            break
    if stopped:
        say(stopped)
    if unbuilt:
        say(f'Not built: {", ".join(map(str, unbuilt))}. They stay claimed by this run until the 30 minute lease ends, then are offered again.')
    shown = [f'{counts[w]} {w if w != "waiting" else "waiting for footage"}' for w in ('built', 'failed', 'stale', 'problem', 'waiting') if counts[w]]
    say('\nGame trends: ' + (', '.join(shown) if shown else 'none built') + '.')
    if counts['built']:
        say(f'They are on the Trends page: {url}. Add the sound in TikTok and post them by hand.')
    return 1 if counts['failed'] or counts['problem'] or stopped else 0


def main(argv=None, env=None, transport=pp.urllib_transport, sleep=time.sleep, overlay=chrome_overlay, capture_runner=run_capture,
         windows=None):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--clips', default=CLIPS, help=f'folder with one subfolder of clips per draft key (default: {CLIPS})')
    ap.add_argument('--capture', default='', help='command run once per shot to record it; placeholders ' + ' '.join(PLACEHOLDERS))
    ap.add_argument('--game', action='store_true',
                    help='record each shot with the game\'s capture mode (settings MUCKIN_EXE and, on Windows, MUCKIN_CAPTURE_SCRIPT)')
    ap.add_argument('--capture-timeout', type=int, default=CAPTURE_TIMEOUT, help=f'seconds one capture may take (default {CAPTURE_TIMEOUT})')
    ap.add_argument('--limit', type=int, default=pull.DEFAULT_LIMIT, help=f'claim at most this many drafts, 1 to {pull.MAX_LIMIT}')
    ap.add_argument('--only', default='', help='comma-separated draft keys: build just these')
    ap.add_argument('--dry-run', action='store_true', help='list the drafts that need game footage and what each needs; claim nothing')
    ap.add_argument('--clean', action='store_true', help='as in pull.py: delete a built draft\'s folder, and folders older than 24 hours')
    ap.add_argument('--out', default=WORK, help=f'work folder, one subfolder per draft (default: {WORK})')
    a = ap.parse_args(argv)
    if not 1 <= a.limit <= pull.MAX_LIMIT:
        print(f'error: --limit must be from 1 to {pull.MAX_LIMIT}', file=sys.stderr); return 2
    command = None
    if a.game and a.capture.strip():
        print('error: use --game or --capture, not both', file=sys.stderr); return 2
    if a.game:
        command, problem = game_command(env, windows)
        if problem:
            print(f'error: {problem}', file=sys.stderr); return 2
    elif a.capture.strip():
        try:
            command = split_command(a.capture.strip())
        except ValueError as e:
            print(f'error: --capture is not a command I can read ({e})', file=sys.stderr); return 2
        if not command or not any('{out}' in part for part in command):
            print('error: --capture must write each clip to {out}, for example: --capture "MuckIn.exe -shot {shot} -out {out}"',
                  file=sys.stderr); return 2
    if a.capture_timeout < 1:
        print('error: --capture-timeout must be at least 1', file=sys.stderr); return 2
    only = [s.strip() for s in a.only.split(',') if s.strip()] or None
    url, key = (env.get('PUBLISHER_URL') or '').strip(), (env.get('PUBLISHER_IMPORT_KEY') or '').strip()
    problem = pp.settings_problem(url, key)
    if problem:
        print(f'error: {problem}', file=sys.stderr); return 2
    try:
        return run(url.rstrip('/'), key, a.out, a.limit, only, a.dry_run, a.clips, command, a.capture_timeout, transport, sleep,
                   pp.Say(key), overlay, capture_runner, clean=a.clean)
    except OSError as e:
        print(f'error: {type(e).__name__} while reading or writing files: {e.filename or ""}', file=sys.stderr); return 1


if __name__ == '__main__':
    sys.exit(main())
