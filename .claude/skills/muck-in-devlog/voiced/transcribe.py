# What was said in each recording, with Whisper (faster-whisper).
#   python transcribe.py           vo/VO-<n>.words.json (read by vo.py) and VO-<n>.transcript.txt, for each new vo/VO-<n>.wav
#   python transcribe.py --takes   after vo.py --check: each take in use heard by two models, printed where either differs
#                                  from the subtitles. Ad-libs and dropped words found here go in SPOKEN in vo.py.
import sys, os, re, glob, json
for d in glob.glob(sys.prefix + "/Lib/site-packages/nvidia/*/bin"):      # the GPU libraries pip put in the venv
    os.add_dll_directory(d); os.environ["PATH"] = d + ";" + os.environ["PATH"]
from faster_whisper import WhisperModel
import vo

SR = 16000

def model(name):
    try: return WhisperModel(name, device="cuda", compute_type="int8_float16")
    except (RuntimeError, ValueError) as e: print("no GPU, using the processor:", e); return WhisperModel(name, device="cpu", compute_type="int8")

def hear(m, audio, **more):
    return list(m.transcribe(audio, language="en", beam_size=5, condition_on_previous_text=False, **more)[0])

if __name__ == "__main__" and "--takes" not in sys.argv:
    todo = [f[:-4] for f in sorted(glob.glob(f"{vo.HERE}/vo/VO-?.wav")) if not os.path.exists(f[:-4] + ".words.json")]
    m = model("large-v3-turbo") if todo else None
    for v in todo:
        segs = hear(m, vo.read(v + ".wav", SR), word_timestamps=True)
        json.dump([dict(w=w.word, s=round(float(w.start), 2), e=round(float(w.end), 2)) for s in segs for w in s.words], open(v + ".words.json", "w"))
        open(v + ".transcript.txt", "w", encoding="utf-8").write("\n".join(f"{s.start:.1f} {s.text}" for s in segs) + "\n")
        print(os.path.basename(v), sum(len(s.words) for s in segs), "words")
elif __name__ == "__main__":
    words = vo.load_words(); bl = vo.blocks(); vo.align(bl, words); audio = vo.voice(SR)
    plain = lambda t: re.sub(r"[^a-z0-9 ]", "", t.lower())
    takes = []
    for b in bl:
        if not b["take"]: continue
        first, end = b["take"]
        stop = min(words[end + 1]["s"] + .3 if end + 1 < len(words) else 1e9, words[end]["e"] + 1.6)
        takes.append((audio[int(max(0, words[first]["s"] - .4) * SR):int(stop * SR)], " ".join(w for w, _, _ in vo.subtitle_words(b, words))))
    heard = []
    for name in ("medium.en", "large-v3-turbo"):
        m = model(name); heard.append([" ".join(s.text.strip() for s in hear(m, a)) for a, _ in takes])
    for (_, shown), a, b in zip(takes, *heard):
        if plain(a) != plain(shown) or plain(b) != plain(shown): print(f"\nsubtitles  {shown}\nmedium.en  {a}\nturbo      {b}")
