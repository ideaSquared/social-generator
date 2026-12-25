"""What was said in a recording, and when: two speech models, and any sound neither of them wrote down.
    <venv>/python hear.py <recording> ...      writes <recording>.heard.json and prints it, for you to write said.txt from"""
import glob, json, os, sys
import numpy as np
from common import read, sound
for d in glob.glob(sys.prefix + '/Lib/site-packages/nvidia/*/bin'):      # the GPU libraries pip put in the venv
    os.add_dll_directory(d); os.environ['PATH'] = d + ';' + os.environ['PATH']
from faster_whisper import WhisperModel

def model(name):
    try: return WhisperModel(name, device='cuda', compute_type='int8_float16')
    except (RuntimeError, ValueError) as e: print('no GPU, using the processor:', e); return WhisperModel(name, device='cpu', compute_type='int8')

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    found = {f: {} for f in sys.argv[1:]}
    for name in ('large-v3-turbo', 'medium.en'):
        m = model(name)
        for f in found:
            segs = m.transcribe(read(f, 16000), language='en', beam_size=5, condition_on_previous_text=False, word_timestamps=True)[0]
            found[f][name] = [[round(float(w.start), 2), round(float(w.end), 2), w.word.strip()] for s in segs for w in s.words]
        del m
    for f, by in found.items():
        json.dump(by, open(f + '.heard.json', 'w', encoding='utf-8'))
        print(f'\n==== {f}')
        for name, words in by.items():
            print(f'-- {name}'); line = []
            for i, w in enumerate(words):
                line.append(w)
                if i + 1 == len(words) or words[i + 1][0] - w[1] > .45 or w[2][-1] in '.?!':
                    print(f'{line[0][0]:6.1f}-{line[-1][1]:.1f}  ' + ' '.join(x[2] for x in line)); line = []
        for a, b in sound(read(f, 16000), 16000):         # a word Whisper left out, a cough, or a first try it tidied away
            if b - a > .25 and not any(w[0] < b and w[1] > a for words in by.values() for w in words): print(f'   sound with no words: {a:.1f}-{b:.1f}')
