# Fits the picture to the voiceover, and writes the subtitles.
# Order for a new recording: transcribe.py, vo.py --check, align.py, clean.py, vo.py, posts.py, check.py (see voiced.md).
#   python vo.py --check   which take of each line is used (vo/takes.md), nothing rendered
#   python vo.py           long/devlog-0.5-voiced-wide.mp4 (+ .srt) and shorts/NN-<slug>-voiced-tall.mp4 (+ .srt)
# Needs vo/VO-<n>.wav and vo/VO-<n>.words.json (Whisper's words with their times) for each recording. The recordings are
# treated as one, end to end with a gap: VO-1 is read in script order; lines marked R2 or R3 come from VO-2 or VO-3
# (pick-ups), any order. A line not recorded yet is shown at reading pace with no voice, tagged VOICE TO RECORD, and its
# video is called -preview- instead of -voiced-.
#   python vo.py long wheels ...   only these videos
# Each line uses the last complete take of it. The words on screen are the script's wherever the voice follows the
# script (Whisper mishears names), and the voice's own words where it adds some.
import os, sys, re, json, glob, subprocess, difflib
import numpy as np
import cut
HERE = cut.HERE
VOS = [v for v in (f"{HERE}/vo/VO-{n}" for n in (1, 2, 3)) if os.path.exists(v + ".words.json")]
GAIN = {"VO-3": 4.5}         # dB: recorded that much quieter than VO-1, measured over the takes used
GAP = 3.0                   # seconds of silence between recordings
_lens = {}
def rec_len(v):
    if v not in _lens: _lens[v] = float(cut.probe(v + ".wav", "format=duration"))
    return _lens[v]
def offset(k): return sum(rec_len(v) + GAP for v in VOS[:k])

def read(f, sr):
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                                        capture_output=True, check=True).stdout, np.float32)

def voice(sr, clean=False):
    """All the recordings as one mono track at sr, end to end, GAP apart. clean: as clean.py left them, for listening to."""
    parts = []
    for v in VOS:
        a = read(v + ".clean.wav", sr) if clean else read(v + ".wav", sr) * np.float32(10 ** (GAIN.get(os.path.basename(v), 0) / 20))
        a = a[:int(rec_len(v) * sr)]
        parts += [a, np.zeros(int(rec_len(v) * sr) - len(a) + int(GAP * sr), np.float32)]
    return np.concatenate(parts)
LEAD, TAIL, MAXGAP = 0.3, 0.45, 0.5          # seconds before and after each line, and the longest pause kept inside one
NUM = {"20": "twenty", "40": "forty", "6": "six", "4": "four", "2": "two", "3": "three", "11": "eleven", "10": "ten",
       "1000": "thousand", "200": "hundred", "60000": "sixty", "4000": "four", "plow": "plough", "tires": "tyres"}

def norm(t):
    t = t.lower().replace("£", "").replace(",", "")
    t = re.sub(r"[^a-z0-9.']", "", t).strip(".")
    return NUM.get(t, t.replace(".", ""))

MONEY = {"1000": "a thousand", "200": "two hundred", "60000": "sixty thousand"}

def load_words():
    """Whisper's words, with money ("£60" ",000") spelled out as said ("sixty thousand pounds"), so it lines up with the script."""
    out, ws = [], [dict(w, s=w["s"] + offset(k), e=w["e"] + offset(k), rec=k)
                   for k, v in enumerate(VOS) for w in json.load(open(v + ".words.json"))]
    for i, w in enumerate(ws):
        t = w["w"].strip()
        if t.startswith(","): continue
        if "£" in t or "\ufffd" in t:
            if i + 1 < len(ws) and ws[i + 1]["w"].startswith(","): t, w = t + ws[i + 1]["w"], dict(w, e=ws[i + 1]["e"])
            said = (MONEY[re.sub(r"[^0-9]", "", t)] + " pounds" + ("." if t.endswith(".") else "")).split()
            d = (w["e"] - w["s"]) / len(said)
            out += [dict(w=x, s=w["s"] + d * k, e=w["s"] + d * (k + 1), rec=w["rec"]) for k, x in enumerate(said)]
        else: out.append(w)
    return out

def blocks():
    out, chapter, slug = [], None, None
    for b in cut.BLOCKS:
        if isinstance(b, str): chapter, _, slug = b.partition(" | "); slug = slug or None; continue
        say, cuts, *flag = b
        out.append(dict(say=say, cuts=cuts, long_only=cut.L in flag or slug is None, short_only=cut.S in flag,
                        punch=cut.P in flag, pickup=1 if cut.R2 in flag else 2 if cut.R3 in flag else 0, chapter=chapter, slug=slug))
    return out

def match(S, T, p):
    """How much of the script line S is said from T[p] on: (share of S matched, last T index used, matcher)."""
    win = T[p:p + int(len(S) * 1.5) + 4]
    m = difflib.SequenceMatcher(None, S, win, autojunk=False)
    got = sum(b.size for b in m.get_matching_blocks())
    last = max((b.b + b.size for b in m.get_matching_blocks() if b.size), default=1) - 1
    return got / len(S), p + last, m

def starts(S, T, frm, upto):
    """Where a take of S may begin; of back-to-back candidates ("this", "one") only the first, so no take loses its first word."""
    ok = [p for p in range(frm, min(upto, len(T))) if T[p] in S[:3] and sum(x in T[p:p + 4] for x in S[:3]) >= min(2, len(S))
          and match(S, T, p)[0] >= .6]
    return [p for p in ok if p - 1 not in ok and not (p - 1 >= frm and T[p - 1] == S[0] and match(S, T, p - 1)[0] >= .6)]

def align(bl, words):
    T = [norm(w["w"]) for w in words]
    first_of = [next((j for j, w in enumerate(words) if w["rec"] >= k), len(T)) for k in range(4)]     # where each recording begins
    r2 = first_of[1]
    said = lambda b: [norm(x) for x in ((b["pickup"] == 2 and spoken(b)) or b["say"]).split()]     # VO-3 is matched by what was said
    picks = {id(b): starts(said(b), T, first_of[b["pickup"]], first_of[b["pickup"] + 1]) for b in bl if b["pickup"]}
    main = [b for b in bl if not b["pickup"]]
    at = 0
    for b in bl:
        S = said(b)
        if b["pickup"]:      # a pick-up: its last take in its recording, which ends where another pick-up's take begins
            mine, start, last = picks[id(b)], at, first_of[b["pickup"] + 1]; at = first_of[b["pickup"]]
            if not mine: b["take"] = None; print("NOT FOUND:", b["say"][:60]); at = start; continue
            p = mine[-1]
            stop = min([q for k, qs in picks.items() if k != id(b) for q in qs if p < q < last] or [last])
        else:
            mine = starts(S, T, at, min(at + 500, r2))
            if not mine: b["take"] = None; print("NOT FOUND:", b["say"][:60]); continue
            i = main.index(b); nxt = []
            for b2 in main[i + 1:i + 2]:
                nxt = starts([norm(x) for x in b2["say"].split()], T, mine[0] + 1, min(at + 600, r2))
            stop = nxt[0] if nxt else r2
            p = max([q for q in mine if match(S, T, q)[1] < stop] or mine[:1])
        score, end, m = match(S, T, p)
        lead = next(x for x in m.get_matching_blocks() if x.size)
        first = p + lead.b
        if lead.a:   # the script's first words went unmatched: start at the words said just before, without a pause
            k = 0
            while k < lead.a + 2 and first - 1 >= at and words[first]["s"] - words[first - 1]["e"] < .35: first -= 1; k += 1
            if first < p + lead.b: p = first; score, end, m = match(S, T, p)
        tail = [x for x in m.get_matching_blocks() if x.size][-1]
        miss, pad = len(S) - tail.a - tail.size, 0
        if miss:     # the script's last words went unmatched: carry on over words said straight after, or keep the time they took
            k = 0
            while k < miss + 2 and end + 1 < min(stop, len(words)) and words[end + 1]["s"] - words[end]["e"] < .35: end += 1; k += 1
            if not k: pad = min(.35 * miss, words[end + 1]["s"] - words[end]["e"] - .2 if end + 1 < len(words) else .35 * miss)
        b.update(take=(first, end), score=score, retakes=len(mine) - 1, S=S, m=m, p=p, pad=pad, miss=miss)
        at = start if b["pickup"] else end + 1

# What was really said, where it is not quite the script: line start -> the words as spoken. align.py places exactly these
# words, and pieces() keeps only what it placed, so a spoken word missing here is cut out of the voice.
SPOKEN = {
 "The first tractor in my": "The first tractor in my farming game is hovering.",
 "This one can't turn round": "This one can't turn around.",
 "I'm Alex, and": "I'm Alex, and I'm making Muck In. It's a co-op farming game for up to four players. You start with a patch of mud, you do everything by hand, and slowly build a farm that runs itself.",
 "The last version": "The last version was all about animals. This one is about the thing everybody wants in a farming game. Big machines.",
 "At the end of the lane": "At the end of the lane there is now a gate, and behind it is a whole second map, called Hollowmere. It's a wreck.",
 "You take the logs": "You take the logs to the Sawmill, and they come back as planks, and the planks help fix up old buildings. Starting with the barn.",
 "Fix up the barn": "You fix up the barn, and you get a tractor. Ours started out hovering. It sat half a metre up, and nothing in game actually pulled the vehicles down.",
 "And if you hopped out": "And if you hopped out, it froze on the spot, then shot off when you got back in. But I wanted a real vehicle. So now it keeps rolling, and you have to run after it.",
 "It was made to be looked": "It was made to be looked at from outside. We tested everything about it, except sitting in it.",
 "But once it worked": "But once it worked, it really worked. You load up the trailer, a friend jumps on the back, and you drive it all to the Sawmill.",
 "My tractor could plough": "My tractor could plough a field. It just couldn't turn around.",
 "Clear a whole field": "Clear a whole field, and you get to drive it. At home you work one little square at a time. Out here it's a whole twenty lanes.",
 "We ploughed one lane": "We ploughed one lane, the furrows came up behind, and we called it working. Then we got to the end, and it couldn't turn around.",
 "We'd only ever tested": "So we'd only ever tested one lane. Now it turns tighter in low gear, and it does fit inside the fence.",
 "The combine does two lanes": "The combine does two lanes at once. First pass, perfect. Then you turn it around, drive back down, and it cuts nothing at all.",
 "The front sticks out": "The front sticks out so far that once you turned, it was already in the wheat, and the game said you missed the start. Real combines steer from the back. So now ours does too.",
 "But bring a friend": "But bring a friend, and they drive the trailer alongside. You never have to stop. This is what the game is built for.",
 "It did miss": "It did miss, the first time. If you were parked it was fine. If you were moving, the wheat landed behind the trailer. And we only noticed because we were filming it for a video like this.",
 "I played our new farm": "But then I played our new farm, and it was super confusing.",
 "Every time something": "Every time something wasn't clear, we just added a sign. Now each sign made sense. But all of them together looked a bit like this.",
 "So now you get one gold": "So now you get one gold arrow. It points to the next thing, and when it's done, it points to the one after.",
 "The game's called Muck In": "The game's called Muck In, so obviously we had to do something with all the muck. The animals, after all, do make a load of it.",
 "At first it flew": "At first it flew as high as the cab, and hung in the sky like brown balloons. But we fixed that.",
 "This is the same field": "So this is the same field, sped up. The left half has had muck on it. The right half hasn't.",
 "It's so wide it folds": "It's so wide it folds up to fit through the gate. There's also a drill to match, a bowser, and a combine that takes four lanes at once.",
 "And you can have two": "And you can have two tractors. So one of you can plough, the other sows.",
 "That's not one of us": "That there is not one of us driving.",
 "We hired a tractor driver": "We hired a tractor driver. So they walk to the shed, and take your tractor, and they just get on with it.",
 "There are new goals": "There were new goals too, like hitching a ride on the trailer.",
 "And we made ear": "And we made ear defenders and a hi-vis vest. The first ones were, and I quote myself, gigantic and ridiculous.",
 "Now one watering": "Now one watering is enough, and a field gives four thousand wheat.",
 "To set the new prices": "To set the new prices, we had scripted players play for eleven hours. On the old prices, they never finished. Now there's something new to buy every few minutes, right up to the hour ten.",
 "Every machine you've": "Every machine you've seen in this game so far wasn't ours. The tractor came from a free pack, and everything it pulled was made of boxes.",
 "So we opened Blender": "So we opened Blender, and we built our own. Bonnet, cab, mudguards, big chunky tyres.",
 "And the muck spreader.": "And the muck spreader. And stand well back.",
 "So we built it again": "So we built it again in Blender, brick by brick, then we knocked half the roof in.",
 "Our old gate": "Our old gate led to nowhere. Now there's a whole valley behind it. A lane, a church, and hills all the way around.",
 "Then I watched": "Then I watched our tractor go round the corner, and something just looked wrong.",
 "Now they turn into": "Now they turn into the bend, and the steering wheel also turns with them.",
 "So we measured": "So we measured the shop, and the door was shorter than the farmer.",
 "The bakery's red": "The bakery's red brick, with bread in the windows. The dairy's whitewashed, and the woolshed's stuffed with fleeces.",
 "Even the pigs": "Even the pigs got a new house. And theirs is also now pig-sized.",
 "Every fence on": "Every fence on our farm was the same two rails.",
 "So we looked up": "So we looked up how British farms really do it. And it's mostly done with stone walls and hedges.",
 "So the home farm": "So the home farm gets dry stone walls. Down by the river, it's hedges. And the muckland gets just whatever was lying around.",
 "The hedge took": "The hedge did take five goes. One of them looked like a loaf of bread. One looked like a mossy log.",
 "We did the signs": "We did the signs again as well. So the words used to run straight across the gaps in the planks, which didn't look very good. Now every line gets its own board, and it's cut into the wood.",
 "We'd built a lovely ruin": "We'd built a lovely ruin of a farmhouse, and then we just dropped it in an empty field.",
 "But look after": "But look after the farm, and it all comes back. The wall, the gates, the flowers.",
 "So that was it.": "So that was it. Our second farm was finished, and it's ready to play.",
 "We'd built a lovely new gate": "So we'd built this lovely new gate, but we never told the game that that was the way through.",
 "We'd all looked": "We all looked at it, but nobody tried to use it.",
 "The tools were never": "The tools were never really in their hands. Now each one sits in their fist and swings the way it should.",
}

def spoken(b):
    got = [t for start, t in SPOKEN.items() if b["say"].startswith(start)]
    assert len(got) < 2, f"more than one SPOKEN line for: {b['say']}"
    return got[0] if got else None

def subtitle_words(b, words):
    """The words to show, each with its time in the recording: SPOKEN's, else the script's, or the voice's where it adds words."""
    if spoken(b):       # rough times only, spread over the take: align.py has the exact ones
        ws = spoken(b).split(); s, e = words[b["take"][0]]["s"], words[b["take"][1]]["e"]; d = (e - s) / len(ws)
        return [(w, s + d * k, s + d * (k + 1)) for k, w in enumerate(ws)]
    raw = b["say"].split(); first, end = b["take"]; T = words
    out = []
    for op, i1, i2, j1, j2 in b["m"].get_opcodes():
        j1, j2 = j1 + b["p"], j2 + b["p"]
        if op == "equal":
            out += [(raw[i], T[j]["s"], T[j]["e"]) for i, j in zip(range(i1, i2), range(j1, j2))]
        elif op == "replace" and j1 <= end:
            js = list(range(j1, min(j2, end + 1))) or [j1]
            for k, i in enumerate(range(i1, i2)):
                j = js[min(k * len(js) // (i2 - i1), len(js) - 1)]
                out.append((raw[i], T[j]["s"], T[j]["e"]))
        elif op == "insert" and j2 - j1 > 1 and first <= j1 and j2 - 1 <= end:   # one-word inserts are mostly mishearings
            out += [(T[j]["w"].strip(), T[j]["s"], T[j]["e"]) for j in range(j1, j2)]
    out = [w for w in out if first <= 0 or w[1] >= words[first]["s"] - .01]
    if b["pad"]:   # words Whisper did not catch at the end of the line, in the time kept for them
        n, t0 = b["miss"], T[end]["e"]
        out += [(raw[len(raw) - n + k], t0 + b["pad"] * k / n, t0 + b["pad"] * (k + 1) / n) for k in range(n)]
    return out

_db = None
def loud():
    """The voice's loudness in dB, 100 values a second."""
    global _db
    if _db is None:
        a = voice(16000)
        _db = 20 * np.log10(np.sqrt(np.convolve(a ** 2, np.ones(160) / 160, "same")[::160]) + 1e-9)
    return _db

ALIGNED = f"{HERE}/vo/aligned.json"     # exact word times from align.py (forced alignment), when it has been run

_aligned = None
def exact_times(b, words):
    """align.py's times for the line's subtitle words, or None."""
    global _aligned
    if _aligned is None: _aligned = json.load(open(ALIGNED, encoding="utf-8")) if os.path.exists(ALIGNED) else {}
    shown = " ".join(w for w, _, _ in subtitle_words(b, words))
    assert not spoken(b) or shown in _aligned or not _aligned, f"run align.py again for: {shown}"
    return _aligned.get(shown)

def shown_words(b, words):
    """The subtitle words with their times: align.py's exact ones where there are, else Whisper's."""
    got, exact = subtitle_words(b, words), exact_times(b, words)
    return [(w, s, e) for (w, _, _), (s, e) in zip(got, exact)] if exact else got

def pieces(b, words):
    """The stretches of the recording to keep for a line. With align.py's exact word times: only the script's words,
    so a stumble or a repeat ("boxes… boxes", "on the old prish, on the old prices") is cut out, since align.py lets
    any sound sit between words without matching it. Pauses between words are kept up to MAXGAP."""
    exact = exact_times(b, words)
    if not exact: return rough_pieces(b, words)
    on = loud() > -45
    voiced = lambda a, z: on[max(0, int(a * 100)):max(0, int(z * 100))].sum() / 100
    def back(t, most):          # how far before t is still the same word's onset or quiet, up to most
        k = 0
        while k < most * 100 and (k < 5 or not on[int(t * 100) - 1 - k]): k += 1
        return k / 100
    def ahead(t, most):         # the word's release, then quiet, up to most
        k = 0
        while k < most * 100 and (k < 6 or not on[int(t * 100) + k]): k += 1
        return k / 100
    segs = []
    for s, e in sorted(exact):
        if segs and s - segs[-1][1] <= MAXGAP and voiced(segs[-1][1] + .06, s - .05) < .12: segs[-1][1] = max(segs[-1][1], e); continue
        segs.append([s, e])
    return [(a - back(a, .1), z + ahead(z, .2)) for a, z in segs]

def rough_pieces(b, words):
    """The stretches of the recording to keep for a line, without align.py's times: where the voice is, from just before its first word to just
    before the next line's, with pauses longer than MAXGAP shortened. Whisper's word times are only a guide: they can be
    seconds out ("and" lasting 3 s), so the voice's own loudness decides."""
    first, end = b["take"]; db = loud(); on = db > -45
    lo = words[first]["s"] - .3
    hi = words[end + 1]["s"] - .1 if end + 1 < len(words) else len(db) / 100
    hi = min(hi, words[end]["e"] + 1.5 + b["pad"] * 3)
    runs, i, n = [], int(lo * 100), int(hi * 100)
    while i < n:                                     # runs of voice, ignoring clicks under 60 ms
        if on[i]:
            j = i
            while j < n and on[j:j + 8].any(): j += 1
            if j - i >= 6: runs.append([i / 100, j / 100])
            i = j
        else: i += 1
    if len(runs) > 1 and runs[1][0] - runs[0][1] > 1 and runs[0][1] - runs[0][0] < .6: runs.pop(0)   # a click, or the end of the line before
    cut_at = next((k for k in range(1, len(runs)) if runs[k][0] > words[end]["e"] + .1 and runs[k][0] - runs[k - 1][1] > .35), len(runs))
    runs = runs[:cut_at]                                                     # after a pause past the last word: the next take
    segs = []
    for a, z in runs:
        if segs and a - segs[-1][1] <= MAXGAP: segs[-1][1] = z
        else: segs.append([a, z])
    return [(a - .08, z + .2) for a, z in segs] or [(words[first]["s"] - .08, words[end]["e"] + .15)]

def remap(t, segs):
    """Where a time in the recording lands once the pauses are shortened, counted from the start of the line."""
    acc = 0
    for a, z in segs:
        if t <= z: return acc + max(0, t - a)
        acc += z - a
    return acc

def fit(cuts, target):
    """The same shots, made to last `target` seconds: more of each take where there is more, slowed where there is not."""
    total = sum(l / s for _, _, l, s in cuts); f = target / total; out = []
    for c, start, length, speed in cuts:
        secs = length / speed * f
        if c.startswith("still/"): out.append((c, start, secs * speed, speed)); continue
        room = cut.room(c, start) - .05
        if secs * speed <= room: out.append((c, start, round(secs * speed, 3), speed)); continue
        slow = room / secs
        out.append((c, start, round(room, 3), round(max(slow, speed * .6), 3), round(secs, 3)))
    return out

def groups(items, maxw, maxc, breaks=".?!"):
    """Groups (word, start, end) into captions of at most maxw words and maxc characters, broken at punctuation."""
    lines, cur = [], []
    for w in items:
        if cur and (len(cur) >= maxw or len(" ".join(x[0] for x in cur + [w])) > maxc or w[1] - cur[-1][2] > .6):
            lines.append(cur); cur = []
        cur.append(w)
        if w[0][-1] in breaks and (len(cur) > 1 or breaks != ".?!"): lines.append(cur); cur = []
    if cur: lines.append(cur)
    return lines

def subs(items, maxw, maxc):
    return [(" ".join(x[0] for x in l), l[0][1], max(l[-1][2], l[0][1] + .7)) for l in groups(items, maxw, maxc)]

# Burned-in captions for the shorts, in Muck In's colours: a few big words at a time, each caption bouncing in, and the
# word being said swelling and turning splat orange.
CREAM, ORANGE, MUD = "&H00E0F3FF", "&H002F7AFF", "&H000E1A2A"     # #fff3e0, #ff7a2f, #2a1a0e (ASS is blue-green-red)
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Pop,Arial Black,{size},{CREAM},{CREAM},{MUD},{MUD},0,0,0,0,100,100,1,0,1,{line},{shadow},5,50,50,0,1
Style: Title,Arial Black,{tsize},{ORANGE},{ORANGE},{MUD},{MUD},0,0,0,0,100,100,2,0,1,{tline},{shadow},5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

LOOK = {"tall": dict(w=1080, h=1920, size=140, line=13, shadow=7, y=1180, maxc=12,     # middle-low, clear of the app's buttons
                    tsize=124, tline=14, ty=430),                                    # titles: high, clear of the captions
        "wide": dict(w=1920, h=1080, size=86, line=8, shadow=4, y=905, maxc=20,      # lower third
                    tsize=110, tline=11, ty=200)}

# The big words over the first 2 seconds of each short: its most visual moment, before the voice explains it.
HOOKS = {"going-great": "EVERYTHING IS BROKEN", "second-map": "WE BOUGHT A WRECK", "tractor": "MY TRACTOR FLOATS",
         "big-field": "IT CAN'T TURN ROUND", "combine": "IT CUT NOTHING", "catching-grain": "NEVER STOP HARVESTING",
         "too-many-words": "TOO. MANY. SIGNS", "muck": "BROWN BALLOONS", "bigger": "THE BIGGEST PLOUGH",
         "driver": "WHO'S DRIVING?", "wheels": "WATCH THE WHEELS", "buildings": "SPOT THE DIFFERENCE",
         "fences": "FIVE TRIES AT A HEDGE", "garden": "WHO LIVED HERE?", "locked-out": "WE LOCKED OURSELVES OUT", "put-right": "FIXING A WRECKED FARM", "prices": "£60,000 FOR £200 OF WHEAT",
         "machines": "NONE OF THIS WAS OURS", "yard": "NO DOOR. NO WINDOWS", "farmers": "THE COW WAS TALLER"}
END = "FOLLOW THE BUILD"
POP = r"\fscx60\fscy60\t(0,110,\fscx112\fscy112)\t(110,200,\fscx100\fscy100)"

def no_stops(t):
    """Without full stops at the ends of words ("great." -> "great"); "0.5" and web addresses keep theirs."""
    return re.sub(r"\.+(?=\s|$)", "", t)

def ass(items, path, kind, total, said, hook=None, todo=()):
    L = LOOK[kind]; y = L["y"]; mid = L["w"] // 2
    ts = lambda t: f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"
    caps = groups([(w.upper(), a, z) for w, a, z in items], 3, L["maxc"], ".?!,;:")
    ev = []
    for i, cap in enumerate(caps):
        end = max(cap[-1][2] + .25, cap[0][1] + .6)
        if i + 1 < len(caps): end = min(end, caps[i + 1][0][1])
        for k, (w, a, z) in enumerate(cap):
            s = cap[0][1] if k == 0 else a
            e = cap[k + 1][1] if k + 1 < len(cap) else end
            if e - s < .02: continue
            pop = r"\fscx72\fscy72\t(0,90,\fscx108\fscy108)\t(90,170,\fscx100\fscy100)" if k == 0 else ""
            swell = r"\fscx116\fscy116\t(0,120,\fscx104\fscy104)" if k else ""     # the first word swells with the caption
            back = r"\fscx100\fscy100" if k else ""
            words = [rf"{{\c{ORANGE}{swell}}}{no_stops(x)}{{\c{CREAM}{back}}}" if j == k else no_stops(x) for j, (x, _, _) in enumerate(cap)]
            ev.append(f"Dialogue: 0,{ts(s)},{ts(e)},Pop,,0,0,0,,{{\\an5\\pos({mid},{y}){pop}}}" + " ".join(words))
    title = lambda a, z, t: f"Dialogue: 1,{ts(a)},{ts(z)},Title,,0,0,0,,{{\\an5\\pos({mid},{L['ty']}){POP}}}{t}"
    if hook: ev.append(title(0, 2.2, hook))
    ev.append(title(min(said + .2, total - 1.2), total, END))
    ev += [f"Dialogue: 1,{ts(a)},{ts(z)},Pop,,0,0,0,,{{\\an1\\pos(40,{L["h"] - 40})\\fs44\\c{ORANGE}}}VOICE TO RECORD" for a, z in todo]
    head = ASS_HEAD.replace("{CREAM}", CREAM).replace("{MUD}", MUD).replace("{ORANGE}", ORANGE)
    for k, v in L.items(): head = head.replace("{" + k + "}", str(v))
    open(path, "w", encoding="utf-8").write(head + "\n".join(ev) + "\n")

def srt(rows, path):
    ts = lambda t: f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d},{int(t * 1000 % 1000):03d}"
    rows = [(t, a, min(z, rows[i + 1][1] - .02) if i + 1 < len(rows) else z) for i, (t, a, z) in enumerate(rows)]
    open(path, "w", encoding="utf-8").write("".join(f"{i}\n{ts(a)} --> {ts(z)}\n{no_stops(t)}\n\n" for i, (t, a, z) in enumerate(rows, 1)))

MUSIC_DIR = os.path.abspath(f"{HERE}/../../../../music/Muck In")     # CC0 tracks, see music/README.md
MUSIC_LUFS = -27           # each track levelled to this under the voice, before ducking
# Each chapter gets a track that suits it: the busiest, bounciest ones under the bugs and jokes, the calm ones under the
# quieter bits. Ranked by notes a second (librosa onsets): banjo-something 6.3, happy-ukulele 5.2, ladada 5.1,
# homely-arcade 5.0 ... walk-with-me 3.0, hush-hamlet 2.6.
MOOD = {"Cold open": "banjo-something", "What Muck In is": "ladada-guitar", "Hollowmere": "walk-with-me",
        "The tractor": "happy-ukulele-island", "The first big field": "green-hills", "The harvest": "apple-cider",
        "Catching the grain": "harvest-season", "Too many words": "homely-arcade", "Muck": "shepherd-dog",
        "Bigger machines": "firefly-stream", "The tractor driver": "one-step-at-a-time", "Putting Hollowmere right": "hush-hamlet",
        "The prices": "falling-leaf-path", "Our own machines": "an-evening-at-the-bar", "The yard and the hats": "autumn-valley",
        "Our own farmers": "feel-good-island", "The wheels": "happy-ukulele-island", "The buildings": "ladada-guitar",
        "Fences": "apple-cider", "The garden": "hush-hamlet", "The last bug": "banjo-something", "What's next": "cozy-fall-shop"}
SFX_DIR = f"{HERE}/sfx"
SFX_LEVEL = 0.5            # all effects, on top of each one's own volume: kept well under the voice
# (start of the line, word in it, sound in sfx/, volume). The sound starts as the word does. A word that comes more than
# once means its last time, or "word#n" its nth. Sources and licences: sfx/README.md.
SFX = [("The first tractor in my", "hovering", "boing", .55),
       ("This one can't turn round", "around", "honk", .4),
       ("This combine harvester doesn't", "harvest", "crickets", .35),
       ("And this one's throwing", "floor", "splat", .5),
       ("So, yeah. Version 0.5", "great", "record-scratch", .6),
       ("Our tractor hovered", "hovered", "slide-up", .45),
       ("Fix up the barn", "hovering", "boing", .55),
       ("It was also parked inside", "floor", "bonk", .55),
       ("We ploughed one lane", "around", "fail", .4),
       ("My tractor could plough", "around", "fail", .4),
       ("And then you wait", "wait", "crickets", .35),
       ("The combine does two lanes", "nothing", "crickets", .35),
       ("Yes, that is the same mistake", "again", "honk", .4),
       ("It did miss, the first time", "behind", "splat", .45),
       ("This is the muck spreader", "does", "squelch", .55),
       ("At first it flew as high", "balloons", "slide-up", .4),
       ("At first it flew as high", "that", "ding", .35),
       ("That's not one of us driving", "driving", "honk", .4),
       ("At first, with no work left", "good", "fail", .4),
       ("And we made ear defenders", "ridiculous", "honk", .45),
       ("So we made them properly", "properly", "ding", .35),
       ("We charged a thousand pounds", "wheat", "cash", .45),
       ("Every price was a guess", "cost", "cash", .4),
       ("Now one watering is enough", "wheat", "ding", .35),
       ("And now, a confession", "confession", "sting", .5),
       ("And the muck spreader. Stand", "back", "squelch", .55),
       ("This was our farmhouse", "windows", "fail", .35),
       ("And hair used to poke", "yours", "pop", .45),
       ("And then we noticed the cow", "cow", "moo", .45),
       ("Watch the front wheels", "turn", "honk", .4),
       ("That's three times now", "corners", "fail", .4),
       ("So we measured the shop", "farmer", "bonk", .45),
       ("It's the same barn", "paint", "crickets", .3),
       ("The hedge took five goes", "log", "bonk", .4),
       ("Even the swing", "swing", "ding", .35),
       ("One problem. Nobody", "in", "fail", .4)]

def silent(b):
    """A line with no voice yet: (word, start, end) at speaking pace, from 0, with a breath after each sentence."""
    out, t = [], 0
    for w in b["say"].split():
        d = .16 + .035 * len(w); out.append((w, t, t + d)); t += d + (.4 if w[-1] in ".?!" else .15 if w[-1] in "," else 0)
    return out

def build(bl, words, kind, out, audio, maxw, maxc, hook=None):
    jobs, items, vo, at, hush, marks, hits, todo = [], [], [], 0.0, [], [], [], []
    for i, b in enumerate(bl):
        segs = pieces(b, words) if b["take"] else []
        speech = sum(z - a for a, z in segs) if segs else silent(b)[-1][2]
        dur = LEAD + speech + TAIL + (1.5 if i == len(bl) - 1 else 0)     # room for the end card after the last word
        said = at + LEAD + speech
        if not marks or marks[-1][0] != b["chapter"]: marks.append((b["chapter"], round(at, 2)))
        cuts = fit(b["cuts"], dur)
        jobs += [(c, kind) for c in cuts]
        for a, z in segs: vo.append((at + LEAD + remap(a, segs), a, z))
        shown = [(w, at + LEAD + remap(s, segs), at + LEAD + remap(e, segs)) for w, s, e in shown_words(b, words)] if segs else [(w, at + LEAD + s, at + LEAD + e) for w, s, e in silent(b)]
        if not segs: todo.append((at, at + dur))
        items += shown
        for line_start, word, f, vol in SFX:              # a sound effect on the word it belongs to
            if b["say"].startswith(line_start):
                name, _, nth = word.partition("#")
                at_word = [s for w, s, e in shown if re.sub(r"[^a-z']", "", w.lower()) == name]
                assert at_word, f"no '{word}' in: {b['say']}"
                hits.append((at_word[int(nth) - 1] if nth else at_word[-1], f, vol))
        t = at
        for c in fit(b["cuts"], dur):                     # a whoosh as each before-and-after split appears
            if c[0].startswith("split:"): hits.append((t, "whoosh", .5))
            t += c[4] if len(c) > 4 else c[2] / c[3]
        line = sum(c[4] if len(c) > 4 else c[2] / c[3] for c in cuts)
        if b["punch"]: hush.append((at + LEAD - .1, at + line))     # the music stops for the punchline
        at += line
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as p: files = list(p.map(cut.piece, jobs))
    cut.join(files, out + ".pic.mp4")
    sr = 48000; track = np.zeros(int((at + 1) * sr), np.float32)
    for put, a, z in vo:
        i = int(put * sr); track[i:i + len(audio[int(a * sr):int(z * sr)])] += audio[int(a * sr):int(z * sr)]
    track.astype("<f4").tofile(out + ".vo.f32")
    rows = subs(items, maxw, maxc); srt(rows, out + ".srt")
    ass(items, out + ".ass", kind, at, said, hook, todo)
    json.dump(marks, open(out + ".chapters.json", "w"), indent=0)
    vf = ["-vf", f"ass={os.path.basename(out)}.ass", "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21", "-b:v", "0"]
    # Music: each chapter's own track from its start, crossfading 1.5 s into the next chapter's, ducked under the voice
    # and silent under punchlines. Sound effects sit on top, not ducked.
    if hook: hits.append((0, "pop", .6))
    ins, chain, n = [], "", 2
    ends = [t for _, t in marks[1:]] + [at]
    for k, ((ch, a), z) in enumerate(zip(marks, ends)):
        ins += ["-t", f"{z - a + 1.5:.2f}", "-i", f"{MUSIC_DIR}/{MOOD[ch]}.mp3"]
        ms = int(a * 1000)
        chain += (f"[{n}:a]aformat=channel_layouts=stereo:sample_rates=48000,loudnorm=I={MUSIC_LUFS}:TP=-6:LRA=11,"
                  f"afade=t=in:d={.6 if k == 0 else 1.5},afade=t=out:st={z - a:.2f}:d=1.5,adelay={ms}|{ms}[t{k}];"); n += 1
    chain += "".join(f"[t{k}]" for k in range(len(marks))) + f"amix=inputs={len(marks)}:duration=longest:normalize=0[mm];"
    for k, (t, f, vol) in enumerate(hits):
        ins += ["-i", f"{SFX_DIR}/{f}.wav"]; ms = int(t * 1000)
        chain += f"[{n}:a]aformat=channel_layouts=stereo:sample_rates=48000,volume={vol * SFX_LEVEL:.3f},adelay={ms}|{ms}[s{k}];"; n += 1
    fx = "".join(f"[s{k}]" for k in range(len(hits)))
    quiet = f"volume=0:enable='{'+'.join(f'between(t,{a:.2f},{z:.2f})' for a, z in hush)}'," if hush else ""
    mix = (f"{chain}[mm]{quiet}afade=t=out:st={at - 3:.2f}:d=3[m];"
           "[0:a]volume=0.2[g];[1:a]aformat=channel_layouts=stereo,loudnorm=I=-16:TP=-1.5:LRA=11,asplit[v][key];"
           "[m][key]sidechaincompress=threshold=0.02:ratio=5:attack=30:release=500[md];"
           f"[g][v][md]{fx}amix=inputs={3 + len(hits)}:duration=first:normalize=0,volume=2.5dB,alimiter=limit=0.8:level=disabled[a]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", os.path.basename(out) + ".pic.mp4", "-f", "f32le", "-ar", "48000", "-ac", "1", "-i", os.path.basename(out) + ".vo.f32",
                    *ins, "-filter_complex", mix,
                    "-map", "0:v", "-map", "[a]", *vf, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", os.path.basename(out) + ".mp4"],
                   check=True, cwd=os.path.dirname(out))
    os.remove(out + ".pic.mp4"); os.remove(out + ".vo.f32")
    return at

if __name__ == "__main__":
    words = load_words(); bl = blocks(); align(bl, words)
    rows = ["# Which take is used\n", "| Line | Take at | Matched |", "|---|---|---|"]
    for b in bl:
        t = b["take"]
        rows.append(f"| {b['say'][:70]} | {words[t[0]]['s']:.1f} s | {b.get('score', 0):.0%} |" if t else f"| {b['say'][:70]} | MISSING | |")
    open(f"{HERE}/vo/takes.md", "w", encoding="utf-8").write("\n".join(rows) + "\n")
    weak = [r for r, b in zip(rows[3:], bl) if not b["take"] or b["score"] < .8]
    print(len(bl), "lines;", len(weak), "weak or missing"); print("\n".join(weak))
    if "--check" in sys.argv: sys.exit()
    audio = voice(48000, clean=True)
    only = sys.argv[1:]
    state = lambda bs: "voiced" if all(b["take"] for b in bs) else "preview"
    if not only or "long" in only:
        mine = [b for b in bl if not b["short_only"]]
        long_len = build(mine, words, "wide", f"{HERE}/long/devlog-{cut.VERSION}-{state(mine)}-wide", audio, 12, 42)
        print("long", state(mine), cut.clock(long_len))
    n = 0
    for slug in dict.fromkeys(b["slug"] for b in bl if b["slug"]):
        n += 1
        if only and slug not in only: continue
        mine = [b for b in bl if b["slug"] == slug and not b["long_only"]]
        secs = build(mine, words, "tall", f"{HERE}/shorts/{n:02d}-{slug}-{state(mine)}-tall", audio, 4, 22, HOOKS.get(slug))
        print(f"short {n:02d} {slug} {state(mine)}: {secs:.0f} s")
