# Checks the finished videos; a person still has to listen.
#   python check.py [file.mp4 ...]     default: every voiced video. For each: loudness and peak, whether voice sounds under
#                                      each word on screen, and what Whisper hears against the subtitles, both ways
#   python check.py --voice            S sounds in the cleaned voice against the raw recording: keep within about 2 dB
import sys, re, glob, subprocess, difflib
import numpy as np
import transcribe, vo

def loudness(f):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", f, "-vn", "-af", "loudnorm=print_format=summary", "-f", "null", "-"], capture_output=True, text=True).stderr
    return [float(re.search(rf"Input {k}:\s+(\S+)", out)[1]) for k in ("Integrated", "True Peak")]

def in_sync(f, a):
    """Words on screen (from the .ass) with no voice within a quarter of a second of lighting up."""
    secs = lambda t: sum(float(x) * k for x, k in zip(t.split(":"), (3600, 60, 1)))
    db = 20 * np.log10(np.sqrt(np.convolve(a ** 2, np.ones(160) / 160, "same")[::160]) + 1e-9); late = []
    for l in open(f[:-4] + ".ass", encoding="utf-8"):
        if not l.startswith("Dialogue: 0"): continue
        e = l.split(",", 9); i = int(secs(e[1]) * 100)
        if not (db[i:i + 25] > db.max() - 30).any(): late.append((round(i / 100, 1), re.sub(r"\{[^}]*\}", "", e[9]).strip()))
    return late

def differences(f, a, m):
    plain = lambda t: re.sub(r"[^a-z0-9' ]", "", t.lower()).split()
    H = plain(" ".join(s.text for s in transcribe.hear(m, a)))
    R = plain(" ".join(l for l in open(f[:-4] + ".srt", encoding="utf-8").read().split("\n") if l and "-->" not in l and not l.isdigit()))
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, R, H, autojunk=False).get_opcodes():
        if op != "equal": print("   subtitles:", " ".join(R[max(0, i1 - 1):i2 + 1]), "| heard:", " ".join(H[max(0, j1 - 1):j2 + 1]))

def ess():
    import clean
    words = vo.load_words(); bl = vo.blocks(); vo.align(bl, words); f = np.fft.rfftfreq(2048, 1 / 48000)
    for k, v in enumerate(vo.VOS):
        segs = [(x - vo.offset(k), z - vo.offset(k)) for b in bl if b["take"] and b["pickup"] == k for x, z in vo.pieces(b, words)]
        got, S = [], None
        for name in (".wav", ".clean.wav"):
            a = vo.read(v + name, 48000); a = a * 10 ** ((clean.LEVEL - clean.level(a, segs)) / 20)
            x = np.concatenate([a[int(p * 48000):int(q * 48000)] for p, q in segs]); x = x[:len(x) // 2048 * 2048].reshape(-1, 2048)
            P = np.abs(np.fft.rfft(x * np.hanning(2048))) ** 2; hi = P[:, (f > 4500) & (f < 11000)].sum(1)
            if S is None: S = (hi / (P[:, f > 80].sum(1) + 1e-9) > .5) & (hi > np.percentile(hi, 80))      # the S sounds, found in the raw voice
            got.append(10 * np.log10(P[S][:, (f >= 5000) & (f < 10000)].sum(1).mean()))
        print(f"{v[-4:]}: S sounds {got[1] - got[0]:+.1f} dB against the raw recording")

if __name__ == "__main__":
    if "--voice" in sys.argv: ess(); sys.exit()
    m = transcribe.model("large-v3-turbo")
    for f in sys.argv[1:] or sorted(glob.glob(f"{vo.HERE}/long/*-voiced-*.mp4") + glob.glob(f"{vo.HERE}/shorts/*-voiced-*.mp4")):
        a = vo.read(f, 16000); lufs, peak = loudness(f)
        print(f"== {f}\n   {lufs} LUFS, peak {peak} dB | words with no voice under them: {in_sync(f, a) or 'none'}"); differences(f, a, m)
