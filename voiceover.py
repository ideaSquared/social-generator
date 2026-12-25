"""Your voice, matched to your script: what was said and when, which goes to cut, and the subtitles. Used by live.py.

    pip install faster-whisper

The words are heard by Whisper, run on this computer. It downloads its model once (about 500 MB). The recording goes nowhere.
A recording is read once: what was heard is kept next to the video in heard.json, where a word it got wrong can be put right.
"""
import array
import difflib
import re
import subprocess

RATE = 48000
QUIET = 0.9                     # a silence longer than this is cut down...
KEEP = 0.45                     # ...to this
LEAD = 0.15                     # a line starts drawing this long before it is said


class VoiceError(Exception):
    pass


def hear(path):
    """Every word said in a recording: [[start, end, word]]."""
    try:
        import numpy
        from faster_whisper import WhisperModel
    except ImportError:
        raise VoiceError('faster-whisper is not installed (run: pip install faster-whisper)') from None
    # Decoded here and not by faster-whisper: its own reader breaks with some versions of PyAV.
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-vn', '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    model = WhisperModel('small.en', device='cpu', compute_type='int8')
    found, _ = model.transcribe(numpy.frombuffer(raw, numpy.float32), language='en', word_timestamps=True, condition_on_previous_text=False, beam_size=5)
    return [[round(w.start, 2), round(w.end, 2), w.word.strip()] for s in found for w in s.words if plain(w.word)]


def plain(word):
    return re.sub(r'[^a-z0-9]', '', word.lower().replace('&', 'and'))


def alike(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def align(script, heard):
    """Match two lists of plain words in order -> {place in heard: place in script}. Words that follow on from each other
    count for more, and of two takes that are as good the later one wins."""
    n, m = len(script), len(heard)
    best = [array.array('i', [0]) * (m + 1) for _ in range(n + 1)]          # the most up to here
    on = [array.array('i', [-9]) * (m + 1) for _ in range(n + 1)]           # the most that ends in this match
    for i in range(1, n + 1):
        word, up, row, was, now = script[i - 1], best[i - 1], best[i], on[i - 1], on[i]
        for j in range(1, m + 1):
            top = up[j] if up[j] > row[j - 1] else row[j - 1]
            if word == heard[j - 1]:
                now[j] = 2 + max(was[j - 1] + 1, up[j - 1])
                top = max(top, now[j])
            row[j] = top
    out, i, j, must = {}, n, m, False
    while i and j:
        if must or on[i][j] == best[i][j]:
            out[j - 1] = i - 1
            must = on[i - 1][j - 1] + 1 >= best[i - 1][j - 1] and on[i - 1][j - 1] > 0
            i, j = i - 1, j - 1
        elif best[i - 1][j] == best[i][j]:
            i -= 1
        else:
            j -= 1
    return out


def runs(heard, matched):
    """The stretches of heard words that match nothing, a sentence or a breath at a time: [(first, one past the last)]."""
    out, start = [], None
    for j in range(len(heard) + 1):
        free = j < len(heard) and j not in matched
        if free and start is None:
            start = j
        elif start is not None and (not free or heard[j - 1][2][-1] in '.!?' or heard[j][0] - heard[j - 1][1] > .35):
            out.append((start, j))
            start = j if free else None
    return out


def match(lines, heard):
    """Your script against what you said. lines: the words of each line. heard: [[start, end, word]].
    -> (words kept: [[start, end, word, which line]], stretches that were said again and go: [(first, one past the last)])."""
    script = [(plain(w), w, k) for k, line in enumerate(lines) for w in line.split() if plain(w)]
    said = [plain(w[2]) for w in heard]
    matched = align([s[0] for s in script], said)
    # One stray "the" is not a line being said: let go of a line that is hardly there.
    for k in range(len(lines)):
        mine = [j for j, i in matched.items() if script[i][2] == k]
        if len(mine) < .25 * sum(s[2] == k for s in script) and not any(j + 1 in mine for j in mine):
            for j in mine:
                del matched[j]
    kept, gone = {j: [*heard[j][:2], script[i][1], script[i][2]] for j, i in matched.items()}, []
    for a, b in runs(heard, matched):
        before = max((i for j, i in matched.items() if j < a), default=-1)
        after = min((i for j, i in matched.items() if j >= b), default=len(script))
        mine, spare = said[a:b], script[before + 1:after]
        sounds, meant = ''.join(mine), ''.join(s[0] for s in spare)
        if spare and len(spare) <= 4 and b - a <= 4 and (alike(sounds, meant) >= .7 or sounds.isdigit() or meant.isdigit()):
            first, last = heard[a][0], heard[b - 1][1]                         # the same words, spelt the script's way
            for k, s in enumerate(spare):
                kept[a + k / 9] = [first + (last - first) * k / len(spare), first + (last - first) * (k + 1) / len(spare), s[1], s[2]]
            continue
        # A try at a line: most of its words are in the script right beside it, or a run of them is a little further off.
        again = 0
        for size, count in ((b - a + 2, sum), (b - a + 12, max if b - a > 1 else min)):
            for near in (script[after:after + size], script[max(0, before + 1 - size):before + 1]):
                blocks = difflib.SequenceMatcher(None, mine, [s[0] for s in near], autojunk=False).get_matching_blocks()
                again = max(again, count(m.size for m in blocks))
        if again >= .7 * (b - a):
            gone.append((a, b))
            continue
        # Said another way, or added. It is the lines that are missing here, if there are any, or else part of the line before.
        said_lines = {script[i][2] for i in matched.values()}
        low, high = script[before][2] if before >= 0 else -1, script[after][2] if after < len(script) else len(lines)
        missing = [k for k in range(low + 1, high) if k not in said_lines]
        for j in range(a, b):
            k = missing[(j - a) * len(missing) // (b - a)] if missing else low if low >= 0 else min(high, len(lines) - 1)
            kept[j] = [*heard[j], k]
    return [kept[j] for j in sorted(kept)], gone


def cuts(heard, gone, quiet, length):
    """What to keep of the recording: [(start, end)]. quiet: its silences, [(start, end)]. The ends, long silences and first tries go."""
    if not heard:
        return []
    out = [(0, max(0, heard[0][0] - .3)), (min(length, heard[-1][1] + .5), length)]
    out += [(a + KEEP / 2, b - KEEP / 2) for a, b in quiet if b - a > QUIET]
    for a, b in gone:
        if heard[b - 1][1] - heard[a][0] < .3:
            continue                                            # too short to have been said: it was heard twice
        out.append(((heard[a - 1][1] + heard[a][0]) / 2 if a else 0, (heard[b - 1][1] + heard[b][0]) / 2 if b < len(heard) else length))
    keep, at = [], 0
    for a, b in sorted(out):
        if a > at + .02:
            keep.append((at, a))
        at = max(at, b)
    if at < length:
        keep.append((at, length))
    return keep


def moved(t, keep):
    """Where a moment of the recording ends up once it has been cut."""
    done = 0
    for a, b in keep:
        if t < a:
            break
        done += min(t, b) - a
    return done


def splice(samples, keep, rate=RATE):
    """The kept parts of 16-bit samples end to end, each with a 10 ms fade so no cut clicks."""
    out, fade = array.array('h'), rate // 100
    for a, b in keep:
        part = samples[round(a * rate):round(b * rate)]
        for i in range(min(fade, len(part) // 2)):
            part[i] = part[i] * i // fade
            part[-1 - i] = part[-1 - i] * i // fade
        out += part
    return out


def no_stops(text):
    """Subtitles never have a full stop (Alex's rule). "..." and the point in 0.7 stay."""
    return re.sub(r'(?<!\.)\.(?=[\'"\u2019\u201d)|]*(?:\s|$))', '', text)


def subtitles(words, wide):
    """[[start, end, word, ...]] -> [[start, end, text]]. A new one starts after a sentence and at a pause, and a sentence too long
    for one is split into even parts, after a comma where there is one."""
    full, said = 58 if wide else 40, []
    for w in words:
        if not said or w[0] - said[-1][-1][1] >= .7 or re.search(r'[.!?][\'"\u2019\u201d]?$', said[-1][-1][2]):
            said.append([])
        said[-1].append(w)
    out = []
    while said:
        one = said.pop(0)
        size = [len(' '.join(w[2] for w in one[:k])) for k in range(len(one) + 1)]
        if size[-1] > full and len(one) > 1:
            fair = size[-1] / -(-size[-1] // full)
            k = min((k for k in range(1, len(one)) if size[k] <= full or k == 1),
                    key=lambda k: abs(size[k] - fair) - (8 if one[k - 1][2][-1] in ',;:' else 0))
            said.insert(0, one[k:])
            one = one[:k]
        out.append([one[0][0], one[-1][1], no_stops(' '.join(w[2] for w in one))])
    for a, b in zip(out, out[1:]):                              # stay up until the next one, unless there is a real gap
        a[1] = b[0] if b[0] - a[1] < 1 else a[1] + .5
    if out:
        out[-1][1] += .5
    return out


def spread(text, start, end):
    """Words at an even pace: [[start, end, word]]."""
    words, at, out = text.split(), 0, []
    size = sum(len(w) + 2 for w in words) or 1
    for w in words:
        a, at = at, at + len(w) + 2
        out.append([start + (end - start) * a / size, start + (end - start) * at / size, w])
    return out


def srt(subs):
    def clock(t):
        ms = round(t * 1000)
        return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'
    return ''.join(f'{i}\n{clock(a)} --> {clock(b)}\n{text}\n\n' for i, (a, b, text) in enumerate(subs, 1))
