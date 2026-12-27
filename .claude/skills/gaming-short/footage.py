"""Look at a recording without opening a video editor.
    footage.py sheet <recording> <out.jpg> 2465 2466.5 5612-5620 700@715 ...
        frames with their second on them; a range gives six. The ruler is the crop number for edit.json; @715 draws that crop
    footage.py clips <recording> <out.mp4> <picks.txt>
        one rough, small video of numbered clips to choose from. picks.txt: "2470-2479 Every raid's the same", a line each"""
import io, re, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageDraw
import subs
from build import size
from common import run

def wanted(args):
    """[(second, crop or None)]"""
    out = []
    for a in args:
        t, _, x = a.partition('@'); s, _, e = t.partition('-'); x = int(x) if x else None
        out += [(float(s) + (float(e) - float(s)) * i / 5, x) for i in range(6)] if e else [(float(s), x)]
    return out

def sheet(rec, out, *args):
    W, H = size(rec); w, h = 480, round(480 * H / W); k = w / W; F = subs.font('ibm-plex-mono-500', 20); small = subs.font('ibm-plex-mono-500', 12)
    def one(job):
        t, x = job; im = Image.open(io.BytesIO(run('ffmpeg', '-nostdin', '-v', 'error', '-ss', t, '-i', rec, '-frames:v', 1, '-vf', f'scale={w}:{h}', '-f', 'image2pipe', '-c:v', 'mjpeg', '-', capture_output=True).stdout)).convert('RGB')
        d = ImageDraw.Draw(im); d.rectangle([0, 0, 92, 26], fill=(0, 0, 0)); d.text((4, 2), f'{t:g}', font=F, fill=(255, 230, 0))
        for m in range(0, W, 200): d.line([m * k, h - 8, m * k, h], fill=(255, 230, 0)); m % 400 or d.text((m * k + 2, h - 22), str(m), font=small, fill=(255, 230, 0), stroke_width=2, stroke_fill=(0, 0, 0))
        if x is not None: d.rectangle([x * k, 0, (x + H * 9 / 16) * k, h - 1], outline=(255, 60, 60), width=2)
        return im
    with ThreadPoolExecutor(5) as p: ims = list(p.map(one, wanted(args)))
    s = Image.new('RGB', (w * 4, h * -(-len(ims) // 4))); [s.paste(im, (i % 4 * w, i // 4 * h)) for i, im in enumerate(ims)]; s.save(out, quality=85)

def picks(text):
    """[(from, until, why)]"""
    out = [re.match(r'([\d.]+)-([\d.]+)\s+(.+)', l) for l in text.splitlines() if l.strip()]; assert all(out), 'picks.txt: "2470-2479 why" on each line'
    return [(float(m[1]), float(m[2]), m[3]) for m in out]

def clips(rec, out, f):
    P = picks(Path(f).read_text(encoding='utf-8')); shape = subs.SHAPES['wide']
    with tempfile.TemporaryDirectory() as d:
        def one(job):
            i, (s, e, why) = job; png, mp4 = f'{d}/{i}.png', f'{d}/{i}.mp4'; subs.label(f'{i}  {why}', shape).save(png)
            run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', s, '-t', e - s, '-i', rec, '-i', png, '-filter_complex', '[0:v]scale=1280:720,fps=30[v];[1:v]scale=1280:720[l];[v][l]overlay,format=yuv420p[o]', '-map', '[o]', '-map', '0:a:0', '-c:v', 'h264_nvenc', '-cq', 28, '-c:a', 'aac', '-ar', 48000, '-ac', 2, mp4); return mp4
        with ThreadPoolExecutor(2) as p: made = list(p.map(one, enumerate(P, 1)))
        Path(f'{d}/all.txt').write_text(''.join(f"file '{Path(m).as_posix()}'\n" for m in made)); run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'concat', '-safe', 0, '-i', f'{d}/all.txt', '-c', 'copy', '-movflags', '+faststart', out)
    print(f'{len(P)} clips, {sum(e - s for s, e, _ in P):.0f} s')

if __name__ == '__main__': dict(sheet=sheet, clips=clips)[sys.argv[1]](*sys.argv[2:])
