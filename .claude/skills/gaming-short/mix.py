"""The sound of a video: the voices are the anchor and everything else is set from them. Used by build.py and check.py.
YouTube, TikTok and Meta publish no loudness for creators. -14 LUFS is what is generally measured and advised. YouTube turns a louder video down and leaves a quieter one as it is. So the VOICES are at -14, not
the whole video: a quiet stretch used to pull the average down, and then the talking and the effects were turned up to make up for it.
W3C's technique G56 has what is not speech 20 dB under the speech, so that people who hear less well can follow it. Music does that. The game and the effects are part of the joke, so they may come closer."""
import glob, os, re
import numpy as np
from censor import bleep, spans
from common import SR, run, sound

TARGET, MOST = -14, .5          # LUFS: the voices, unless the edit has `lufs`. MOST: how far over that the whole video may be
VOICE = -18                     # dB, inside the mix: where every voice is put. The rest is counted from here
UNDER = dict(music=20, game=15, effects=12, others=4, laugh=8)        # dB under the voice at least, while somebody talks. others: friends, while the owner talks. laugh: the owner, without words, while friends talk
ALONE = 3                       # dB under the voice at least, when nobody talks: a gag must not jump out
MUSIC = -23                     # dB of the music when nobody talks
HOP = SR // 100

def loud(a, wide=.4):
    """dB every 10 ms, over the `wide` seconds around it"""
    n = len(a) // HOP
    if not n: return np.full(1, -120.)
    p = (a[:n * HOP] ** 2).reshape(n, -1).mean(1); k = int(wide * 50); c = np.concatenate([[0], np.cumsum(p, dtype=np.float64)]); i = np.arange(n); x, z = np.maximum(0, i - k), np.minimum(n, i + k + 1)
    return 10 * np.log10(np.maximum((c[z] - c[x]) / (z - x), 1e-12))
def turn(a, db):
    """Change the volume over time. db: one number for every 10 ms"""
    g = np.interp(np.arange(len(a)) / HOP - .5, np.arange(len(db)), db); a *= (10 ** (g / 20)).astype(np.float32)[:, None]; return a
def smooth(x, k): return np.convolve(np.pad(x, k, 'edge'), np.ones(2 * k + 1) / (2 * k + 1), 'valid')

def clear(a):
    """One voice, easy to follow: no rumble under 80 Hz, and the soft words come half of the way up to the loud ones. Nothing is done to the high end: that makes the S sounds harsh"""
    if not len(a): return a
    f = np.fft.rfftfreq(len(a), 1 / SR); a = np.fft.irfft(np.fft.rfft(a, axis=0) * np.interp(f, [55, 85], [0, 1])[:, None], len(a), axis=0).astype(np.float32)
    e = loud(a, .15); said = e > max(e.max() - 24, -70)
    return turn(a, smooth(np.where(said, np.clip((np.median(e[said]) - e) / 2, -5, 5), 0), 8)) if said.any() else a
def level(a, db):
    """Speech at the same loudness, whoever talks: measured on its loud parts"""
    e = np.sqrt((a[:len(a) // 2400 * 2400].reshape(-1, 4800) ** 2).mean(1))
    if not len(e) or e.max() < 1e-4: return a
    return a * min(30, 10 ** (db / 20) / np.sqrt((e[e > e.max() * .15] ** 2).mean()))
def heard(a):
    """The sound about as an ear weighs it (the K curve of LUFS): a shrill voice is louder than a low one of the same volume. For measuring only"""
    f = np.fft.rfftfreq(len(a), 1 / SR); return np.fft.irfft(np.fft.rfft(a, axis=0) * (np.clip(f / 60, 0, 1) ** 2 * 10 ** (np.interp(f, [1000, 3000], [0, 4]) / 20))[:, None], len(a), axis=0)
def even(a, words, most=9, keep=(-3, 2)):
    """Phrases nearer to the same loudness, not at it: half of the difference stays, within `keep` dB, so that a shout is still a shout. All the same, a video of people shouting never lets up and sounds far too loud. In one stretch somebody shouts, somebody else mumbles, and all friends are on one track. words: [(start, end, word)] in seconds of `a`. A pause ends a phrase, and so does the end of a sentence"""
    if not len(a): return a
    e = loud(heard(a), .1); g = []
    for k, (x, z, _) in enumerate(words):
        if k and x - g[-1][1] < .25 and not words[k - 1][2].endswith(('.', '!', '?')): g[-1][1] = max(z, g[-1][1])
        else: g.append([x, z])
    at, db = [], []
    for x, z in g:
        p = e[max(0, int(x * 100) - 5):int(z * 100) + 10]
        if len(p) and p.max() > -60:
            over = 10 * np.log10((10 ** (p[p > p.max() - 12] / 10)).mean()) - VOICE
            at += [x, z]; db += [float(np.clip(np.clip(over / 2, *keep) - over, -most, most))] * 2
    return turn(a, smooth(np.interp(np.arange(len(e)) / 100, at, db), 5)) if at else a
def gap(a, x, z):
    """The quietest moment between x and z seconds: where a sound can be cut without cutting a word"""
    e = loud(a, .06)[max(0, int(x * 100)):max(1, int(z * 100))]; return max(0, x) + (int(e.argmin()) if len(e) else 0) / 100
def edge(a, t, unwanted, ends):
    """Where the silence at an end of a beat begins (`ends`) or stops: the quietest moment near `t`, as the times of words are a little out, but never past a word that must not be heard. A short one has a quiet moment on its other side too. unwanted: [(start, end)] in seconds of `a`"""
    if ends: return gap(a, t - .15, min([t + .4] + [max(x, t) for x, z in unwanted if z > t]))
    return gap(a, max([t - .3] + [min(z, t) for x, z in unwanted if x < t]), t + .05)
def fade(a, i=.03, o=.05):
    n, k = min(len(a), int(i * SR)), min(len(a), int(o * SR)); a[:n] *= np.linspace(0, 1, n)[:, None]; a[len(a) - k:] *= np.linspace(1, 0, k)[:, None]; return a

def talking(T, gap=.5, only=None):
    """[(start, end)] in the video when somebody talks. Pauses under `gap` seconds count as talking. only: 'me' for the owner, 'friends' for the rest"""
    out = []
    for a, z in sorted((b.at + t + w[0] - s - .1, b.at + t + w[1] - s + .15) for b in T for t, track, s, _, W in b.talk if not only or (track == 'comms') == (only == 'friends') for w in W):
        if out and a - out[-1][1] < gap: out[-1][1] = max(z, out[-1][1])
        else: out.append([a, z])
    return out
def during(times, n):
    m = np.zeros(n, bool)
    for a, z in times: m[max(0, int(a * 100)):max(0, int(z * 100))] = True
    return m
def duck(a, said, under, alone=ALONE):
    """Turn a sound down where it is too loud: `under` dB below the voice while somebody talks, `alone` when nobody does. It is never turned up. It is down before the word begins, and comes back slowly"""
    e = loud(a); g = np.minimum(0, VOICE - np.where(during(said, len(e)), under, alone) - e); k = 12
    return turn(a, smooth(np.lib.stride_tricks.sliding_window_view(np.pad(g, k, 'edge'), 2 * k + 1).min(1), k))

def mix(T, E, work):
    """(the voices, everything). Both are as long as the video"""
    N = int((T[-1].at + T[-1].frames / 60) * SR); said, mine, theirs = talking(T), talking(T, only='me'), talking(T, only='friends')
    def bus(sounds):
        M = np.zeros((N + SR, 2), np.float32)
        for t, a in sounds: i = max(0, int(t * SR)); a = a[:len(M) - i]; M[i:i + len(a)] += a
        return M[:N]
    def voices(friends):
        for B in T:
            for t, track, s, e, W in B.talk:
                if (track == 'comms') != friends: continue
                a0 = max(0, s - .04); f = track if os.path.isfile(track) else work / f'{track}.m4a'; a = sound(f, a0, e - s + .1); quiet = np.ones(len(a), np.float32); no = [(x + s - a0, z + s - a0) for tr, x, z in B.unwanted if tr == track]
                for tr, x, z in B.hush:                          # "clip that", and people who are not in this conversation
                    if tr == track and x <= 0 and z < e - s: z = edge(a, z + s - a0, no, False) + a0 - s
                    if tr == track and x > 0 and z >= e - s: x = edge(a, x + s - a0, no, True) + a0 - s
                    if tr == track: quiet[int((x + s - a0) * SR) if x > 0 else 0:int((z + s - a0) * SR) if z < e - s else len(a)] = 0
                if B.hush: a = a * np.convolve(quiet, np.ones(480, np.float32) / 480, 'same')[:, None]
                yield B.at + t - .04, fade(bleep(even(level(clear(a), VOICE), [(x - a0, z - a0, w) for x, z, w, *_ in W]), SR, [(x - a0, z - a0) for x, z in spans(W)]), .03, .06)
    def game():
        for B in T:
            t = B.at
            for src, s, n, _ in B.cuts:
                if src == E['recording'] and B.game: yield t, fade(np.clip(sound(work / 'general.m4a', s, n / 60), -1, 1) * B.game, .02, .04)
                t += n / 60
    V = bus(voices(True))
    if mine: V = turn(V, smooth(np.where(during(mine, len(V) // HOP), -UNDER['others'], 0).astype(float), 10))
    me = bus(voices(False)); n = len(me) // HOP
    if theirs: me = turn(me, smooth(np.where(during(theirs, n) & ~during(mine, n), -UNDER['laugh'], 0).astype(float), 10))
    V += me; M = V.copy(); M += duck(bus(game()), said, UNDER['game'])
    M += duck(bus((B.at + o, fade(level(sound(E['sfx'] / f), db), .003, .05)) for B in T for o, f, db in B.sfx), said, UNDER['effects'])
    if m := E.get('music'):
        a = T[m.get('beat', 0)].at + m.get('after', 0); g = sound(sorted(glob.glob(m['file']))[0]); n = N - int(a * SR)
        M += duck(bus([(a, fade(level(np.tile(g, (n // len(g) + 1, 1))[:n], m.get('db', MUSIC)), .2, .9))]), talking(T, 1.5), UNDER['music'])        # it does not come up in a short pause
    return V, M

def clarity(T, V, M):
    """How many dB the voices are above everything else while somebody talks: nine tenths of the time it is more. The soft ends of words do not count"""
    v = loud(V); r = loud(M - V); m = during(talking(T, .1), len(v)) & (v > VOICE - 8); return float(np.percentile((v - r)[m], 10)) if m.any() else None

def finish(files, V, M, out, parts, target=TARGET):
    """Join the beats, and bring the voices to `target`. Without a voice it is the whole video"""
    (parts / 'v.txt').write_text(''.join(f"file '{f.as_posix()}'\n" for f in files), encoding='utf-8'); raw = {}
    for n, a in (('voice', V), ('mix', M)): a.astype('<f4').tofile(parts / f'{n}.f32'); raw[n] = ['-f', 'f32le', '-ar', SR, '-ac', 2, '-i', parts / f'{n}.f32']
    def loudness(n, gain): return float(re.search(r'input_i" : "([-\d.inf]+)', run('ffmpeg', '-nostdin', '-hide_banner', *raw[n], '-af', chain(gain) + ',loudnorm=print_format=json', '-f', 'null', '-', capture_output=True, text=True).stderr)[1])
    def chain(gain): return f'volume={gain:.2f}dB,aresample=192000,alimiter=limit=.79:level=0,aresample=48000'
    by = 'voice' if np.abs(V).max() > 1e-3 else 'mix'; gain = 0
    for _ in range(3): gain += target - loudness(by, gain)                       # the limiter takes some off
    gain -= max(0, loudness('mix', gain) - target - MOST)
    run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'concat', '-safe', 0, '-i', parts / 'v.txt', *raw['mix'], '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', chain(gain), '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', out)
    (parts / 'voice.f32').unlink()

def judge(T, report, whole, peak, target=TARGET):
    """What is wrong with the loudness of a finished video, and what is worth a listen. report: ffmpeg's ebur128 lines, ten a second"""
    P = np.array([(float(t), float(m)) for t, m in re.findall(r't: *([\d.]+) .*?M: *([-\d.]+)', report)]); bad, note = [], []
    if whole > target + MOST + .5 or peak > -1: bad.append(f'loudness {whole} LUFS, peak {peak} dB')
    if not len(P): return bad, note
    said = during(talking(T), int(P[-1, 0] * 100) + 200)[(np.maximum(0, P[:, 0] - .2) * 100).astype(int)]; mean = lambda x: 10 * np.log10((10 ** (x / 10)).mean())
    if not said.any(): return bad, note
    talk = mean(P[said & (P[:, 1] > -30), 1]) if (said & (P[:, 1] > -30)).any() else -99
    if abs(talk - target) > 2: bad.append(f'the talking is at {talk:.1f} LUFS and should be at {target}')
    for i in range(0, len(P) - 9, 10):
        if not said[i:i + 10].any() and (m := mean(P[i:i + 10, 1])) > talk + 1: note.append(f'louder than the talking at {P[i, 0]:.0f} s, with nobody talking: {m:.0f} against {talk:.0f} LUFS')
    return bad, note
