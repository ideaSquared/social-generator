"""check.py <edit.json>: looks at and listens to the finished video. Prints OK, or WRONG and what to look at: finding something is not a failure of the check. Run it with .venv.
Subtitles are compared with the planned picture, three times each; the sound is heard again, for lines lost and swears left in."""
import difflib, re, subprocess, sys, wave
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
import build, mix, subs
from censor import spans, swears
from common import bare, load, run

def frame(video, i, w, h):
    return Image.frombytes('RGB', (w, h), subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', f'{max(0, i - .4) / 60:.4f}', '-i', str(video), '-frames:v', '1', '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout)

def subtitles(video, T, shape, people, loud):
    def one(x):
        b, c = x; worst = 0; first = round(b.at * 60)
        for t in (c.start + .05, (c.start + c.until) / 2, c.until - .05):
            i = min(b.frames - 1, max(0, round(t * 60))); q = (i + .5) / 60; im = Image.new('RGBA', (shape.w, shape.bottom - shape.top), (0, 0, 0, 0))
            for d in b.cards:
                if d.start <= q < d.until: s = subs.state(d, q - d.start, loud); P = b.follow.get(d.who); subs.draw(im, d, 99 if s < 0 else s / 60, shape, people, loud, P and P[min(i, len(P) - 1)])
            p = np.array(im); m = p[..., 3] > 250; f = np.array(frame(video, first + i, shape.w, shape.h)).astype(int)[shape.top:shape.bottom]
            if m.any(): worst = max(worst, np.abs(f[m] - p[m][:, :3]).mean())
        return worst, c
    with ThreadPoolExecutor(6) as x: return [f'subtitle not as planned: {" ".join(w for _, w in c.words)}' for e, c in x.map(one, [(b, c) for b in T for c in b.cards]) if e > 14]

def found(want, got):
    """How much of the words was heard, in order"""
    return sum(m.size for m in difflib.SequenceMatcher(None, want, got, False).get_matching_blocks()) / len(want)

def judge(T, W, again):
    """What is wrong with the sound. W: the words heard in the whole video. again(from, until): the words heard when that piece is played on its own.
    Over a whole video the model misses short lines and ends of swears, and not the same ones each time. So a line that was missed gets a second chance, and every bleep is heard on its own"""
    plain = lambda w: swears(w) and '*' not in w; out = [f'swear heard, listen at {w[0]:.1f} s: {w[2]}' for w in W if plain(w[2])]
    for b in T:
        for t, track, s, e, words in b.talk:
            at = b.at + t - s
            for x, z in spans(words):
                if any(plain(w) for w in again(x + at - .9, z + at + .8) + again(z + at + .03, z + at + .53)): out.append(f'the bleep at {x + at:.1f} s does not cover the whole word')
            want = [bare(w[2]) for w in words if not swears(w[2])]; least = .3 if b.live else .7      # people talk over each other when it is live
            if not want: continue
            fine = lambda r: r >= least or 0 < r and len(want) - round(r * len(want)) == 1
            got = [bare(w[2]) for w in W if b.at + t - .6 < w[0] < b.at + t + e - s + .4]
            x, z = (words[0][0], words[-1][1]) if b.live else (s, e)          # a cut line has its own ends: the transcript's can be seconds out
            for k in (0, .3, 1):
                if k: got = [bare(w) for w in again(x + at - k, z + at + k)]
                if fine(r := found(want, got)): break
            else: out.append(f'heard {r:.0%} of "{" ".join(w[2] for w in words)}": {" ".join(got)}')
    return out

def heard(video, T, parts):
    """Every line that was cut in must be heard again, and no swear"""
    import prepare
    run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', video, '-vn', '-ac', 1, '-ar', 16000, parts / 'mic.16k.wav')
    m = prepare.ear(); prepare.hear(parts, ('mic',), careful=m)
    with wave.open(str(parts / 'mic.16k.wav')) as w: a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    def again(x, z): return ' '.join(s.text for s in m.transcribe(np.pad(a[max(0, int(x * 16000)):int(z * 16000)], (4000, 8000)), language='en', beam_size=5, condition_on_previous_text=False)[0]).split()
    return judge(T, [w for s in load(parts / 'mic.words.json') for w in s['words']], again)

if __name__ == '__main__':
    f, E, work, people, T, shape, loud = build.read(sys.argv[1]); video, parts = f.parent / 'video.mp4', f.parent / 'parts'; parts.mkdir(exist_ok=True); total = T[-1].at + T[-1].frames / 60
    n = int(run('ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=nb_frames', '-of', 'csv=p=0', video, capture_output=True, text=True).stdout)
    if n != sum(b.frames for b in T): print(f'WRONG\nthe video has {n} frames and the edit {sum(b.frames for b in T)}: the edit changed since, build it again'); sys.exit()
    with ThreadPoolExecutor(3) as x:
        a, b = x.submit(subtitles, video, T, shape, people, loud), x.submit(heard, video, T, parts)
        r = run('ffmpeg', '-nostdin', '-hide_banner', '-i', video, '-af', 'ebur128=peak=true', '-vn', '-f', 'null', '-', capture_output=True, text=True).stderr; lufs, peak = float(re.findall(r'I: +([-\d.]+) LUFS', r)[-1]), float(re.findall(r'Peak: +([-\d.]+)', r)[-1])
        bad = a.result() + b.result()
    wrong, listen = mix.judge(T, r, lufs, peak, E.get('lufs', mix.TARGET)); bad += wrong
    at = [round((b.at + (k + .5) * b.frames / 60 / len(b.cuts)) * 60) for b in T for k in range(len(b.cuts))]; at = at[::-(-len(at) // 60)]; w, h = (180, 320) if shape.h > shape.w else (320, 180); per = 1800 // w
    with ThreadPoolExecutor(6) as x: ims = list(x.map(lambda i: frame(video, i, w, h), at))
    sheet = Image.new('RGB', (w * per, h * -(-len(ims) // per))); [sheet.paste(im, (i % per * w, i // per * h)) for i, im in enumerate(ims)]; sheet.save(f.parent / 'look.jpg', quality=88)
    print('\n'.join(['WRONG', *bad]) if bad else f'OK: {sum(len(b.cards) for b in T)} subtitles, {total:.1f} s, {lufs} LUFS. Now look at look.jpg')
    for n in build.notes(T, people, shape.h > shape.w) + listen: print('note:', n)
