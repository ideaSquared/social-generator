#!/usr/bin/env python3
"""Narration for the explainer videos: the Kokoro speech model, run on this computer. No account, no cost per video.

    pip install kokoro-onnx
    python voice.py             # download the model once (about 350 MB) into voice/

KOKORO_DIR keeps the model somewhere else. The same words always give the same audio.
"""
import array
import hashlib
import os
import sys
import threading
import urllib.request
from pathlib import Path

URL = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/'
FILES = {                       # name: sha256
    'kokoro-v1.0.onnx': '7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5',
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


def trim(samples, quiet=QUIET):
    """The samples (-1 to 1) without the silence at either end."""
    loud = [i for i in range(0, len(samples), 24) if abs(samples[i]) > quiet]
    return samples[max(0, loud[0] - 240):loud[-1] + 960] if loud else samples[:0]


def speak(text, name):
    """The text in the voice called `name`, as 16-bit samples at RATE, silence trimmed. Raises VoiceError when there is no voice to use."""
    with _lock:
        model = _load()
        if name not in model.get_voices():
            raise VoiceError(f'there is no voice called "{name}" (see VOICES in voice.py)')
        audio, rate = model.create(text.replace('\u2019', "'").replace('\u2018', "'"), voice=name, speed=SPEED,
                                   lang='en-gb' if name.startswith('b') else 'en-us')
    if rate != RATE:
        raise VoiceError(f'the voice came back at {rate} Hz, expected {RATE}')
    return array.array('h', (int(max(-1.0, min(1.0, x)) * 32767) for x in trim(audio.tolist())))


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
        if not path.is_file():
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
