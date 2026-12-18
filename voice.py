#!/usr/bin/env python3
"""Narration for the explainer videos: the Kokoro speech model, run on this computer. No account, no cost per video.

    pip install kokoro-onnx
    python voice.py             # download the model once (about 350 MB) into voice/

KOKORO_DIR keeps the model somewhere else. The same words always give the same audio. The model also says when each
phoneme is spoken, which is where the captions get their timing; an older model file still speaks, without that.
"""
import array
import difflib
import hashlib
import os
import sys
import threading
import urllib.request
from pathlib import Path

URL = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/'
FILES = {                       # name: sha256. The v1.1 release's kokoro-v1.0.onnx is the same voice with a timing output (the v1.0 release's file has the sha 7d5df8ec...)
    'kokoro-v1.0.onnx': 'beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a',
    'voices-v1.0.bin': 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d',
}
# The voice of each brand. Names: https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md (a... American, b... British)
VOICES = {
    'AdoptDontShop': 'af_heart',
    'ideaSquared': 'af_heart',
    'CreatrGrid': 'af_bella',
    'Wellyboot Games': 'af_bella',
}
SPEED = 1.1
RATE = 24000
QUIET = 0.01                    # below this share of full scale counts as silence at the ends

_lock = threading.Lock()        # videos build in parallel: one model, one line at a time
_model = None


class VoiceError(Exception):
    pass


def folder():
    return Path(os.environ.get('KOKORO_DIR') or Path(__file__).resolve().parent / 'voice')


def _load():
    global _model
    if _model is None:
        if any(not (folder() / n).is_file() for n in FILES):
            raise VoiceError('the voice model is not downloaded (run: python voice.py)')
        try:
            from kokoro_onnx import Kokoro
        except ImportError:
            raise VoiceError('kokoro-onnx is not installed (run: pip install kokoro-onnx)') from None
        _model = Kokoro(*(str(folder() / n) for n in FILES))
    return _model


def ends(samples, quiet=QUIET):
    """Where the sound starts and stops: the samples (-1 to 1) without the silence at either end are samples[a:b]."""
    loud = [i for i in range(0, len(samples), 24) if abs(samples[i]) > quiet]
    return (max(0, loud[0] - 240), loud[-1] + 960) if loud else (0, 0)


def trim(samples, quiet=QUIET):
    """The samples (-1 to 1) without the silence at either end."""
    a, b = ends(samples, quiet)
    return samples[a:b]


def word_starts(model, text, lang, spans):
    """When each written word of `text` starts, from the model's (phoneme, start, end) spans, or None when the spoken
    sounds are not the written words' sounds with confidence. Each written word is phonemized alone and its sounds are
    matched up with the spoken ones (stress and spaces aside), so a number, a symbol or two words the voice runs together
    are placed by their sounds and not by counting words. A word on a stretch that does not match is not placed."""
    heard = [(p, start) for p, start, _ in spans if p not in ' \u02c8\u02cc']
    said = [''.join(c for c in model.tokenizer.phonemize(w, lang) if c not in ' \u02c8\u02cc') for w in text.split()]
    sounds, where = ''.join(said), []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, sounds, ''.join(p for p, _ in heard), autojunk=False).get_opcodes():
        if tag != 'equal' and i2 - i1 > 3:
            return None                             # more than a few sounds that do not match
        where += [min(j1 + k, max(j2 - 1, j1), len(heard) - 1) for k in range(i2 - i1)]
    out, at = [], 0
    for w in said:
        out.append(heard[where[min(at, len(where) - 1)]][1])
        at += len(w)
    return out


def speak(text, name):
    """-> (the text in the voice called `name` as 16-bit samples at RATE with the silence trimmed, when each written word
    starts in them, or None when that is not known). Raises VoiceError when there is no voice to use."""
    text = text.replace('\u2019', "'").replace('\u2018', "'")
    lang = 'en-gb' if name.startswith('b') else 'en-us'
    with _lock:
        model = _load()
        if name not in model.get_voices():
            raise VoiceError(f'there is no voice called "{name}" (see VOICES in voice.py)')
        spans = None
        if getattr(model, 'has_timings', False):       # no extra pauses: the sound is the same as without timings
            audio, rate, spans = model.create_timed(text, voice=name, speed=SPEED, lang=lang, sentence_pause=0, clause_pause=0)
            starts = word_starts(model, text, lang, [(t.phoneme, t.start, t.end) for t in spans])
        else:
            audio, rate = model.create(text, voice=name, speed=SPEED, lang=lang)
    if rate != RATE:
        raise VoiceError(f'the voice came back at {rate} Hz, expected {RATE}')
    audio = audio.tolist()
    a, b = ends(audio)
    samples = array.array('h', (int(max(-1.0, min(1.0, x)) * 32767) for x in audio[a:b]))
    if spans is None or starts is None:
        return samples, None
    return samples, [round(min(max(0.0, t - a / RATE), len(samples) / RATE), 3) for t in starts]


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def download():
    folder().mkdir(parents=True, exist_ok=True)
    for name, want in FILES.items():
        path = folder() / name
        if not path.is_file() or sha256(path) != want:      # an older model with the same name is fetched again
            print(f'downloading {name} ...')
            part = path.with_suffix('.part')
            urllib.request.urlretrieve(URL + name, part)
            if sha256(part) != want:
                part.unlink()
                raise VoiceError(f'{name} is not the expected file, so it was not kept')
            os.replace(part, path)
        print(f'ready: {path}')


if __name__ == '__main__':
    try:
        download()
    except (OSError, VoiceError) as e:
        sys.exit(f'error: {e}')
