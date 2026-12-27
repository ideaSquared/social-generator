"""build.py <edit.json> [--plan]: makes video.mp4, cover.png and, for a long video, chapters.txt beside the edit. SKILL.md explains edit.json.
Each beat is rendered on its own and kept, so a change only renders the beats it touches. A turn stops after about 2.5 minutes with
"run it again", so that nobody waits long in the render queue. --plan prints the subtitles and renders nothing."""
import glob, hashlib, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
from PIL import Image
import subs
from censor import bleep, spans, swears
from common import SR, asides, bare, cast, game, load, person, run, sound
from lines import line

FPS, TURN, LONGEST = 60, 150, 90
frames = lambda t: round(t * FPS)

def even(words, longest):
    """The last word of each card. A sentence, or what is said between two pauses, is cut into as few parts as fit, of about the same length, and rather at a comma"""
    ends, a = set(), 0
    for i, w in enumerate(words):
        if i + 1 < len(words) and w[2][-1] not in '.?!' and words[i + 1][0] - w[1] <= .7: continue
        while (left := -(-sum(L := [len(x[2]) + 1 for x in words[a:i + 1]]) // (longest + 1))) > 1:
            aim = sum(L) / left; fits = [k for k in range(1, len(L)) if sum(L[:k]) <= longest + 1] or [1]
            a += min(fits, key=lambda k: abs(sum(L[:k]) - aim) - (6 if words[a + k - 1][2][-1] == ',' else 0)); ends.add(a - 1)
        ends.add(i); a = i + 1
    return ends

def cards(words, text=None, longest=22, whole=False):
    """Words [[start, end, word]] as subtitle cards [(start, until, [(seconds after the card came, word)])].
    text is what to show, with | between cards. Without it, a card ends at punctuation, at a pause or when it is full.
    whole: sentences are kept together and a long one is cut into even parts, so that no word is left over, and a card stays long enough to read."""
    shown = text.replace('|', ' ').split() if text else [w[2] for w in words]; assert len(shown) == len(words); out, cur = [], []
    ends, n = set(), 0
    if text:
        for c in text.split('|'): n += len(c.split()); ends.add(n - 1)
    elif whole: ends = even(words, longest)
    for i, w in enumerate(words):
        cur.append((w[0], w[1], shown[i])); after = words[i + 1] if i + 1 < len(words) else None
        full = after and len(' '.join(x[2] for x in cur)) + 1 + len(after[2]) > longest
        if after is None or i in ends or (not text and not whole and (w[2][-1] in '.,?!' or after[0] - w[1] > .35 or full)): out.append(cur); cur = []
    out = [[c[0][0], c[-1][1] + .12, [(round(a - c[0][0], 3), re.sub(r'\.$', '', w) if not w.endswith('...') else w) for a, _, w in c]] for c in out]
    if whole:
        for c in out: c[1] = max(c[1], c[0] + .8)
    for a, b in zip(out, out[1:]):
        if b[0] - a[1] < .3: a[1] = b[0]
    return [tuple(c) for c in out]

def find(words, start, end, text):
    """The transcript's words for a line somebody said"""
    if end is None:                                             # only about when: the nearest place where these words are said
        want = [bare(w) for w in text.replace('|', ' ').split()]; got = [bare(w[2]) for w in words]
        at = [i for i in range(len(got) - len(want) + 1) if abs(words[i][0] - start) < 15 and got[i:i + len(want)] == want]
        if at: i = min(at, key=lambda i: abs(words[i][0] - start)); return words[i:i + len(want)]
        raise SystemExit(f'"{text}" is not in the transcript near {start}: ' + ' '.join(w[2] for w in words if abs(w[0] - start) < 8))
    near = [w for w in words if start - .35 <= w[0] < end + .05]
    if not text: return [w for w in near if w[0] >= start - .05 and w[1] <= end + .1]
    want = [bare(w) for w in text.replace('|', ' ').split()]; got = [bare(w[2]) for w in near]
    for i in range(len(got) - len(want) + 1):
        if got[i:i + len(want)] == want: return near[i:i + len(want)]
    if len(got) == len(want): return near                       # the same number of words: the edit corrects the transcript
    raise SystemExit(f'"{text}" is not what was heard at {start}: {" ".join(w[2] for w in near)}')

def correct(line, fix):
    """Words or phrases that were heard wrong. The right words share the time of the wrong ones"""
    for wrong, right in fix.items():
        k, new = [bare(w) for w in wrong.split()], right.split(); i = 0
        while i + len(k) <= len(line):
            if [bare(w[2]) for w in line[i:i + len(k)]] != k: i += 1; continue
            a, z = line[i][0], line[i + len(k) - 1][1]; d = (z - a) / max(1, len(new))
            line[i:i + len(k)] = [[a + d * j, a + d * (j + 1), w] for j, w in enumerate(new)]; i += len(new)
    return line

def others(L, only, s, e):
    """Where a track must be silent, so that only these people are heard: [(from, until)]. L = everybody's [start, end, person]"""
    out, at = [], s
    for a, z, who in sorted(o[:3] for o in L if o[1] > s and o[0] < e):
        if who not in only: continue
        near = [o for o in L if o[2] not in only]            # a little room around their words, but none of somebody else's
        a, z = max([a - .12] + [o[1] for o in near if o[1] <= a + .01]), min([z + .2] + [o[0] for o in near if o[0] >= z - .01])
        if a > at: out.append((at, a))
        at = max(at, z)
    return out + [(at, e)] if at < e else out

def spoken(B, b, E, heard, people, s, e):
    """A play beat whose words were written out in `lines` and timed by align.py. Talk on Discord that has no subtitle is silent before the first
    line and after the last one, where it would be cut off in the middle, and everywhere if the beat has `only`."""
    got = E.get('_lines', {}).get(str(B.n), {})
    if got.get('lines') != b['lines']: raise SystemExit(f'Beat {B.n}: its lines are new. Run align.py on the edit')
    L = [(person(line(l)[0], people), W) for l, W in zip(b['lines'], got['words'])]
    for track in ('mic', 'comms'):
        mine = [(who, W) for who, W in L if (who == 'me') == (track == 'mic')]; W = sorted(w for _, x in mine for w in x); hush = []
        if track == 'mic': hush = [(a - .08, z + .08) for a, z in asides([w for w in heard['mic'] if s <= w[0] and w[1] <= e])]
        elif not W: hush = [(s, e)]
        elif 'only' in b: hush = others([(x[0][0], x[-1][1], '?') for _, x in mine], {'?'}, s, e)
        else: hush = [(s, W[0][0] - .15), (W[-1][1] + .35, e)]
        B.talk.append((0, track, s, e, W)); B.hush += [(track, a - s, z - s) for a, z in hush if z > a]
        for who, x in mine: B.cards += [NS(start=max(0, c[0] - s), until=c[1] - s, who=who, words=c[2]) for c in cards(x, longest=34, whole=True)]

def rows(T, follow):
    """Wide: everybody's subtitles are at the bottom, the second of two at once above the first, and those of somebody who can be seen follow them"""
    for B in T:
        B.follow = {who: P for who, P in follow.get(str(B.n), {}).items() if any(c.who == who for c in B.cards)}; L = [c for c in B.cards if c.who not in B.follow]
        for i, c in enumerate(L): c.row = int(any(o.until > c.start + .01 and not o.row for o in L[:i]))

def timeline(E, voice, heard, people):
    """The edit as beats with times. voice = the narration's lines; heard = {'mic': words, 'comms': words, 'who': comms.people.json}"""
    at, out = 0, []
    for n, b in enumerate(E['beats']):
        t = b.get('before', 0); B = NS(n=n, at=at, cards=[], talk=[], label=b.get('label', '').split('|'), sfx=b.get('sfx', []), chapter=b.get('chapter'), game=b.get('game', .5), live='play' in b, hush=[], follow={}, ui=b.get('ui', []))
        if 'play' in b:                                          # a stretch of the recording as it was, everybody talking
            s, e = b['play'][:2]; fix = {**E.get('fix', {}), **b.get('fix', {})}; only = {person(p, people) for p in b['only']} if 'only' in b else None
            if e - s > LONGEST: raise SystemExit(f'Beat {n} plays {e - s:.0f} s: split it, {LONGEST} s at most')
            B.game = b.get('game', .7); B.cuts = [(E['recording'], s, frames(e - s), b['play'][2] if len(b['play']) > 2 else None)]
            if 'lines' in b: spoken(B, b, E, heard, people, s, e)
            for track, L in () if 'lines' in b else (('mic', [(s, e, 'me')]), ('comms', [(o[0], o[1], o[2] or '?') for o in heard['who'] if s <= o[0] and o[1] <= e])):
                W = [w for w in heard[track] if s <= w[0] and w[1] <= e]; out_of_it = [(a - .08, z + .08) for a, z in asides(W)] if track == 'mic' else []
                if only is not None: out_of_it += others(L if track == 'mic' else [(o[0], o[1], o[2] or '?') for o in heard['who']], only, s, e); L = [o for o in L if o[2] in only]
                W = [w for w in W if not any(a <= w[0] < z for a, z in out_of_it)]; B.talk.append((0, track, s, e, W)); B.hush += [(track, a - s, z - s) for a, z in out_of_it]
                for a, z, who in L:
                    line = correct([w[:3] for w in W if a - .01 <= w[0] < z], fix)
                    B.cards += [NS(start=c[0] - s, until=c[1] - s, who=who, words=c[2]) for c in cards(line)] if line else []
            t = e - s
        else:
            for line in b.get('say', []):                        # "me 816.5-818.0 Just three of them|camping a bridge" or "vo 3 This is|..."
                who, when, *text = line.split(' ', 2); text = text[0] if text else None
                if who == 'vo': l = voice[int(when) - 1]; s, e, W, track, who = l['start'], l['end'], l['words'], l['file'], person(l.get('who', 'me'), people); W = find(W, s, e, text)
                else: who = person(who, people); track = 'mic' if who == 'me' else 'comms'; s, _, e = when.partition('-'); W = find(heard[track], float(s), float(e) if e else None, text); s, e = (float(s), float(e)) if e else (W[0][0] - .08, W[-1][1] + .1)
                B.talk.append((t, track, s, e, W)); B.cards += [NS(start=t + max(s, c[0]) - s, until=t + min(e, c[1]) - s, who=who, words=c[2]) for c in cards(W, text)]; t += e - s + .06
            total, used, B.cuts = frames(t + b.get('after', 0)), 0, []
            for i, c in enumerate(b['cuts']):                    # [second, how long or null for the rest, crop from the left], or [folder of frames, ...]
                src, length, x = (c + [None, None])[:3]; k = min(total - used, frames(length)) if length else total - used
                if k > 0: B.cuts.append((src if isinstance(src, str) else E['recording'], 0 if isinstance(src, str) else src, k, x)); used += k
            t = used / FPS
        B.frames = sum(c[2] for c in B.cuts); B.cards.sort(key=lambda c: c.start); out.append(B); at += B.frames / FPS
        for lane in (True, False):                               # one card at a time for me, and one for everybody else
            L = [c for c in B.cards if (c.who == 'me') == lane]
            for a, z in zip(L, L[1:]): a.until = min(a.until, z.start)
        for c in B.cards: c.until = min(c.until, B.frames / FPS)
    return out

def chapters(T):
    """YouTube wants the first at 0:00, at least three, and 10 seconds or more each"""
    C = [(b.at, b.chapter) for b in T if b.chapter]
    if not C: return ''
    ends = [c[0] for c in C[1:]] + [T[-1].at + T[-1].frames / FPS]
    if C[0][0] > 0 or len(C) < 3 or any(z - a[0] < 10 for a, z in zip(C, ends)): raise SystemExit('Chapters: the first on the first beat, three or more, 10 seconds or longer each')
    return '\n'.join(f'{int(t // 60)}:{int(t % 60):02d} {n}' for t, n in C)

@lru_cache(None)
def size(f): return tuple(map(int, subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', f], capture_output=True, text=True, check=True).stdout.strip().split(',')[:2]))

def pieces(boxes, shape, i, vf):
    """Parts of the game's screen, side by side above the subtitles, over the picture that vf makes"""
    if not boxes: return vf
    gap, room = 20, shape.w - 120; k = min(300 / max(b[3] for b in boxes), (room - 20 * (len(boxes) - 1)) / sum(b[2] for b in boxes), 2.2); x = 60; out = f"split={len(boxes) + 1}[g{i}]" + ''.join(f'[h{i}_{j}]' for j in range(len(boxes)))
    for j, (X, Y, W, H) in enumerate(boxes): out += f';[h{i}_{j}]crop={W}:{H}:{X}:{Y},scale={round(W * k / 2) * 2}:{round(H * k / 2) * 2}:flags=lanczos,eq=gamma=1.06,drawbox=color=black:t=4[k{i}_{j}]'
    out += f';[g{i}]{vf}'
    for j, b in enumerate(boxes): out += f'[l{i}_{j}];[l{i}_{j}][k{i}_{j}]overlay={x}:380'; x += round(b[2] * k / 2) * 2 + gap
    return out

def hidden(blur, start, end):
    """The boxes to blur between two seconds of the recording"""
    return [b for b in blur or [] if b['from'] < end and b['until'] > start]

def render(B, E, shape, people, parts, loud):
    """One beat: pictures, label and subtitles, no sound. Kept under a name made from everything that is in it"""
    code = [Path(__file__).read_bytes(), Path(subs.__file__).read_bytes()]; colours = {c.who: people.get(c.who, {}).get('colour') for c in B.cards}; order = list(people)
    stamp = [os.path.getmtime(f'{c[0]}/{sorted(os.listdir(c[0]))[0]}') if os.path.isdir(c[0]) else 0 for c in B.cuts]
    key = repr((B.cuts, [vars(c) for c in B.cards], B.label, B.follow, B.ui, [E['_ui'][u] for u in B.ui], [hidden(E.get('blur'), c[1], c[1] + c[2] / FPS) for c in B.cuts if c[0] == E['recording']], E.get('end'), E.get('shape'), sorted(loud), colours, order, stamp)).encode(); out = parts / (hashlib.md5(b''.join(code) + key).hexdigest()[:16] + '.mp4')
    if out.exists(): return out, False
    cmd, graph, tags = ['ffmpeg', '-v', 'error', '-y'], '', []
    for i, (src, start, n, x) in enumerate(B.cuts):
        if src == 'end': f = parts / 'end.png'; subs.end(E['end'], shape).save(f); cmd += ['-loop', '1', '-framerate', str(FPS), '-i', f]; vf = 'null'
        elif os.path.isdir(src): cmd += ['-framerate', str(FPS), '-i', f'{src}/%04d.jpg']; vf = f'scale={shape.w}:{shape.h}:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709,eq=contrast=1.08:saturation=1.2'          # JPEGs have other colours than the recording
        else:
            cmd += ['-ss', str(start), '-t', str(n / FPS + .3), '-i', src]; w, h = size(src); cw = min(w, round(h * shape.w / shape.h / 2) * 2); x = (w - cw) // 2 if x is None else min(x, w - cw)
            vf = f'crop={cw}:{h}:{x}:0,scale={shape.w}:{shape.h}:flags=lanczos,eq=gamma=1.06'
            vf = pieces([E['_ui'][u] for u in B.ui], shape, i, vf)
            for z, b in enumerate(hidden(E.get('blur'), start, start + n / FPS)):            # a name that must not be seen: {"from": s, "until": s, "box": [x, y, w, h]} on the recording
                X, Y, BW, BH = b['box']; vf = f"split[p{i}{z}][q{i}{z}];[q{i}{z}]crop={BW}:{BH}:{X}:{Y},gblur=sigma=16[r{i}{z}];[p{i}{z}][r{i}{z}]overlay={X}:{Y}:enable='between(t,{b['from'] - start:.3f},{b['until'] - start:.3f})'," + vf
        graph += f'[{i}:v]{vf},fps={FPS},setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=2,trim=end_frame={n},setpts=PTS-STARTPTS[c{i}];'
    if shape.w > shape.h and not B.follow: shape = NS(**{**vars(shape), 'top': 870})          # nobody is followed: the subtitles stay low, and a smaller layer is much faster
    N = len(B.cuts)
    for i in range(N):
        f = parts / f'{out.stem}-{i}.png'; subs.label('' if B.cuts[i][0] == 'end' else B.label[min(i, len(B.label) - 1)], shape).save(f); tags.append(f); cmd += ['-i', f]; graph += f'[c{i}][{N + i}:v]overlay=format=auto[d{i}];'
    band = (shape.w, shape.bottom - shape.top); cmd += ['-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{band[0]}x{band[1]}', '-r', str(FPS), '-i', '-']
    graph += ''.join(f'[d{i}]' for i in range(N)) + f'concat=n={N}:v=1:a=0[v];[v][{2 * N}:v]overlay=0:{shape.top}:format=auto,format=yuv420p[o]'; tmp = out.with_suffix('.tmp.mp4')
    cmd += ['-filter_complex', graph, '-map', '[o]', '-frames:v', str(B.frames), '-r', str(FPS), '-c:v', 'h264_nvenc', '-preset', 'p6', '-rc', 'vbr', '-cq', '18', '-b:v', '0', '-maxrate', f'{shape.rate}M', '-bufsize', f'{shape.rate * 2}M', '-g', str(shape.gop), '-bf', '0', '-video_track_timescale', '15360', tmp]
    def picture(k):
        im = Image.new('RGBA', band, (0, 0, 0, 0))
        for j, s, at in k: subs.draw(im, B.cards[j], 99 if s < 0 else s / FPS, shape, people, loud, at)
        return im.tobytes()
    still = lru_cache(8)(picture)
    def key_at(i): t = (i + .5) / FPS; return tuple((j, subs.state(c, t - c.start, loud), tuple(B.follow[c.who][min(i, len(B.follow[c.who]) - 1)]) if c.who in B.follow else None) for j, c in enumerate(B.cards) if c.start <= t < c.until)
    p = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.PIPE)
    with ThreadPoolExecutor(8) as x:
        for a in range(0, B.frames, 48):
            K = [key_at(i) for i in range(a, min(B.frames, a + 48))]; U = list(dict.fromkeys(K)); P = dict(zip(U, x.map(lambda k: still(k) if all(s < 0 and not at for _, s, at in k) else picture(k), U)))
            for k in K: p.stdin.write(P[k])
    p.stdin.close()
    if p.wait(): raise SystemExit(f'ffmpeg could not make beat {B.n}')
    for f in tags: f.unlink()
    os.replace(tmp, out); return out, True

def level(a, db):
    """Speech at the same loudness, whoever talks: measured on its loud parts"""
    e = np.sqrt((a[:len(a) // 2400 * 2400].reshape(-1, 4800) ** 2).mean(1))
    if not len(e) or e.max() < 1e-4: return a
    return a * min(30, 10 ** (db / 20) / np.sqrt((e[e > e.max() * .15] ** 2).mean()))
def fade(a, i=.03, o=.05):
    n, k = min(len(a), int(i * SR)), min(len(a), int(o * SR)); a[:n] *= np.linspace(0, 1, n)[:, None]; a[len(a) - k:] *= np.linspace(1, 0, k)[:, None]; return a

def mix(T, E, work, bleeped=True):
    total = T[-1].at + T[-1].frames / FPS; N = int(total * SR); M = np.zeros((N + SR, 2), np.float32)
    def add(t, a): i = max(0, int(t * SR)); a = a[:len(M) - i]; M[i:i + len(a)] += a
    for B in T:
        for t, track, s, e, W in B.talk:
            a0 = max(0, s - .04); f = track if os.path.isfile(track) else work / f'{track}.m4a'; bad = [(x - a0, z - a0) for x, z in spans(W)] if bleeped else []
            a = sound(f, a0, e - s + .1); quiet = np.ones(len(a), np.float32)
            for tr, x, z in B.hush:                              # "clip that", and people who are not in this conversation
                if tr == track: quiet[int((x + s - a0) * SR) if x > 0 else 0:int((z + s - a0) * SR) if z < e - s else len(a)] = 0
            if B.hush: a = a * np.convolve(quiet, np.ones(480, np.float32) / 480, 'same')[:, None]
            a = bleep(level(a, -18), SR, bad)
            add(B.at + t - .04, fade(a, .03, .06))
        t = B.at
        for src, s, n, _ in B.cuts:
            if src == E['recording'] and B.game: add(t, fade(np.clip(sound(work / 'general.m4a', s, n / FPS), -1, 1) * B.game, .02, .04))
            t += n / FPS
        for o, f, db in B.sfx: add(B.at + o, fade(level(sound(E['sfx'] / f), db), .003, .05))
    if m := E.get('music'):
        a = T[m.get('beat', 0)].at + m.get('after', 0); g = sound(sorted(glob.glob(m['file']))[0]); n = int((total - a) * SR); add(a, fade(level(np.tile(g, (n // len(g) + 1, 1))[:n], m.get('db', -31)), .2, .9))
    return M[:N]

def finish(files, M, out, parts):
    """Join the beats, and bring the sound to -14 LUFS"""
    (parts / 'v.txt').write_text(''.join(f"file '{f.as_posix()}'\n" for f in files), encoding='utf-8'); M.astype('<f4').tofile(parts / 'mix.f32'); raw = ['-f', 'f32le', '-ar', SR, '-ac', 2, '-i', parts / 'mix.f32']
    def loudness(af): return float(re.search(r'input_i" : "([-\d.]+)', run('ffmpeg', '-nostdin', '-hide_banner', *raw, '-af', af + 'loudnorm=print_format=json', '-f', 'null', '-', capture_output=True, text=True).stderr)[1])
    gain = -14 - loudness('')
    for _ in range(3): af = f'volume={gain:.2f}dB,aresample=192000,alimiter=limit=.79:level=0,aresample=48000'; gain += -14 - loudness(af + ',')     # the limiter takes some off
    run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'concat', '-safe', 0, '-i', parts / 'v.txt', *raw, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', af, '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', out)

def notes(T, people, tall):
    """What a person would mention: nothing here is wrong"""
    out = []; total = T[-1].at + T[-1].frames / FPS; said = sorted((b.at + t + w[0] - s, b.at + t + w[1] - s) for b in T for t, _, s, _, W in b.talk for w in W)
    if tall and total > 50: out.append(f'{total:.0f} s long: 35 to 50 holds people better. What can go?')
    if said and said[0][0] > .4: out.append(f'nobody speaks for the first {said[0][0]:.1f} s')
    last = said[0][1] if said else 0
    for a, z in said:
        if a - last > .9: out.append(f'{a - last:.1f} s without a word at {last:.1f} s')
        last = max(last, z)
    for k in dict.fromkeys(c.who for b in T for c in b.cards):
        p = people.get(k)
        if not p: out.append('somebody in it is not known: people.py new'); continue
        if k != 'me' and not p.get('ok'): out.append(f'{p["name"] or k} has not said yes to being in videos: ask, then people.py ok {p["name"] or k}')
    return out

def read(f):
    """The edit, and everything it needs"""
    f = Path(f).resolve(); E = load(f); work = Path(E['work']); people = cast(); voice = []; E['end'] = E.get('end') or ['']; E['sfx'] = f.parent / E.get('sfx', 'sfx')
    for d in E.get('voice', []): voice += [{**l, 'file': str(f.parent / d / 'voice.wav')} for l in load(f.parent / d / 'voice.json')]
    words = lambda t: [w for s in load(work / f'{t}.words.json') for w in s['words']]
    if E.get('on'):
        G = game(E['on'], size(E['recording'])[0]); E['_ui'] = G['ui']
        E['blur'] = [dict(b, box=G['blur'][b['box']]) if isinstance(b['box'], str) else b for b in E.get('blur', [])] + [{'from': 0, 'until': 1e6, 'box': b} for b in G['always blur'].values()]
    kept = lambda n: load(f.parent / n) if (f.parent / n).exists() else {}
    E['_lines'] = kept('lines.json')
    T = timeline(E, voice, dict(mic=words('mic'), comms=words('comms'), who=load(work / 'comms.people.json')), people); wide = E.get('shape') == 'wide'; rows(T, {n: b['at'] for n, b in kept('follow.json').items() if int(n) < len(E['beats']) and b['play'] == E['beats'][int(n)].get('play')} if wide else {})
    return f, E, work, people, T, subs.SHAPES[E.get('shape', 'tall')], frozenset(w.upper() for w in E.get('loud', []))

if __name__ == '__main__':
    f, E, work, people, T, shape, loud = read(sys.argv[1]); total = T[-1].at + T[-1].frames / FPS; C = chapters(T); print(f'{total:.1f} s, {len(T)} beats, {sum(len(b.cards) for b in T)} subtitles')
    if '--plan' in sys.argv:
        for b in T:
            print(f'-- beat {b.n}, {b.at:.1f} s, {b.frames / FPS:.1f} s long')
            for c in b.cards: print(f'{b.at + c.start:7.2f} {(people.get(c.who) or {}).get("name") or c.who}: ' + ' '.join(subs.shown(w) for _, w in c.words))
        sys.exit()
    parts = f.parent / 'parts'; parts.mkdir(exist_ok=True); t0 = time.time(); files = []
    for i, b in enumerate(T):
        if p := os.environ.get('RENDER_PROGRESS'): Path(p).write_text(f'{i} {len(T)} beats')
        g, made = render(b, E, shape, people, parts, loud); files.append(g)
        if made and time.time() - t0 > TURN and i + 1 < len(T): print(f'{len(T) - i - 1} beats left: run it again'); sys.exit()
    finish(files, mix(T, E, work), f.parent / 'video.mp4', parts)
    for x in parts.glob('*.mp4'):
        if x not in files: x.unlink()                            # beats that are no longer in the video
    if c := E.get('cover'):
        w, h = size(E['recording']); cw = round(h * 1080 / 1920); run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', c['at'], '-i', E['recording'], '-frames:v', 1, '-vf', f'crop={cw}:{h}:{c["x"]}:0,scale=1080:1920:flags=lanczos,eq=gamma=1.06', parts / 'cover.png')
        subs.cover(Image.open(parts / 'cover.png'), c['words']).save(f.parent / 'cover.png')
    if C: (f.parent / 'chapters.txt').write_text(C, encoding='utf-8')
    print(f'made video.mp4 in {time.time() - t0:.0f} s')
