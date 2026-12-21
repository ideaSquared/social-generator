# Finds each subtitle word in the voice exactly, by forced alignment: the words are known, so a speech model (MMS_FA,
# wav2vec2) only has to place them in the audio. Whisper's own word times can be seconds out.
#   <venv with torch + torchaudio>/python align.py     writes vo/aligned.json, read by vo.py
import json, re
import numpy as np, torch, torchaudio
import vo

SR = 16000

SAID = {"0.5": ["zeropointfive", "ohpointfive", "noughtpointfive", "pointfive"],     # as it may be read out
        "0.6": ["zeropointsix", "ohpointsix", "noughtpointsix", "pointsix"]}

def letters(w, way=0):
    n = re.sub(r"[^0-9.]", "", w).strip(".")
    if n in SAID: return SAID[n][way]
    t = re.sub(r"[^a-z']", "", w.lower().replace("’", "'"))
    return t if t and not re.search(r"\d", w) else "*"          # other numbers: any sound

def main():
    words = vo.load_words(); bl = vo.blocks(); vo.align(bl, words)
    audio = vo.voice(SR)
    bundle = torchaudio.pipelines.MMS_FA
    model, tok, aligner = bundle.get_model(with_star=True), bundle.get_tokenizer(), bundle.get_aligner()
    out, report, prev = {}, [], None
    for b in bl:
        if not b["take"]: continue
        segs = vo.rough_pieces(b, words)
        shown = [x for x, _, _ in vo.subtitle_words(b, words)]
        a0, a1 = max(0, segs[0][0] - .15), segs[-1][1] + .15
        if prev and not b["pickup"] and prev < a1 and prev - a0 < 2: a0 = max(a0, prev + .04)       # never the end of the line before
        wav = torch.from_numpy(audio[int(a0 * SR):int(a1 * SR)].copy())[None]
        with torch.inference_mode():
            em, _ = model(wav)
        fps = wav.shape[1] / em.shape[1] / SR
        # "*" (any sound) between and around the words: a stumble or a repeated word is matched by a star, not a word
        def place(way):
            toks = ["*"] + [t for x in shown for t in (letters(x, way), "*")]
            return aligner(em[0], tok(toks))[1::2]
        sure = lambda spans: min(np.mean([s.score for s in sp]) for x, sp in zip(shown, spans) if re.search(r"0\.[56]", x))
        spans = max(map(place, range(4)), key=sure) if re.search(r"0\.[56]", " ".join(shown)) else place(0)
        times, score = [], []
        for sp in spans:
            times.append([round(a0 + sp[0].start * fps, 3), round(a0 + sp[-1].end * fps, 3)])
            score.append(float(np.mean([s.score for s in sp])))
        out[" ".join(shown)] = times
        if not b["pickup"]: prev = times[-1][1]
        report.append((min(score), b["say"][:60]))
    json.dump(out, open(vo.ALIGNED, "w"), indent=0)
    report.sort()
    print(len(out), "lines aligned. Least sure:")
    for s, t in report[:8]: print(f"  {s:.2f}  {t}")

if __name__ == "__main__":
    main()
