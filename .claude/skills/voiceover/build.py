"""Render explainer videos (rows with Scenes:) with recordings in place of the local voice. Run from the repo root, with the ordinary Python:
    python -X utf8 build.py <posts.csv> --out <folder> <ID>=<folder with voice.wav> ...
Each scene's words in the sheet must be the words that were said: the captions are made from them."""
import array, json, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
import explainer, render, voice

plain = lambda t: re.sub(r'[^a-z0-9]', '', t.lower())

def main():
    csv, out = sys.argv[1], sys.argv[sys.argv.index('--out') + 1]
    takes = dict(a.split('=', 1) for a in sys.argv[2:] if '=' in a)
    voice.RATE, kept = 48000, {}                          # the recording's own rate: the local voice's cuts everything over 12 kHz
    for folder in map(Path, takes.values()):
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(folder / 'voice.wav'), '-ac', '1', '-ar', str(voice.RATE), '-f', 's16le', '-'], capture_output=True, check=True).stdout
        pcm = array.array('h', raw)
        for line in json.loads((folder / 'voice.json').read_text(encoding='utf-8')):
            a, b = round(line['start'] * voice.RATE), round(line['end'] * voice.RATE)
            kept[plain(line['text'])] = pcm[a:b], [max(0, round(w[0] - line['start'], 3)) for w in line['words']]
    def said(text, speak, name):
        if plain(text) not in kept: raise SystemExit(f'nothing recorded for: {text}\nPut the words that were said in the sheet.')
        samples, starts = kept[plain(text)]
        assert len(starts) == len(text.split()), text
        return samples, starts
    explainer.speak_line = said
    for brand in voice.VOICES: voice.VOICES[brand] = 'own voice'      # what the manifest says
    sys.argv = ['render.py', csv, '--out', out, '--only', ','.join(takes)]
    render.main()

if __name__ == '__main__': main()
