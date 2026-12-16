#!/usr/bin/env python3
"""The pictures and footage behind a text video: one per scene, from the brand's own media, from stock, or none.

A video's scenes are its hook and each beat (the close is the brand's end card). Each scene gets a background, chosen in
this order:

  1. The draft's own "Visuals:" list, one line per scene, in order (hook first):

         Visuals:
         - stock: dog running on a beach        a stock search (Pixabay), needs PIXABAY_API_KEY
         - file: dogs/bella.jpg                 a file (or a folder: one file from it) in media/<Brand>/
         - brand                                no picture: the brand's moving background

     A line with no "stock:" or "file:" in front is a stock search, unless it names a file or folder that exists.
  2. The brand's media library, media/<Brand>/ (MEDIA_DIR to keep it elsewhere): photos (.jpg, .jpeg, .png, .webp), drawings (.svg: logos and the like, shown on the brand's background) and
     clips (.mp4, .mov, .webm, .mkv). A scene with no line of its own gets the next file from it, starting at a place
     chosen from the draft key, so the same draft always gets the same files and two drafts in a row do not.
  3. Nothing: the brand's moving background.

Stock comes from Pixabay (pixabay.com/service/license-summary: free for commercial use, no credit needed, not to be sold
as is). Every search result and every downloaded file is kept in media/.stock/, so building the same draft again gives
the same pictures without asking Pixabay again, and the manifest records where each one came from. Without
PIXABAY_API_KEY a stock line falls back to the library, with a warning.

Standard library only.
"""
import hashlib, json, os, re, shutil, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path

VIDEO_EXTS = ('.mp4', '.mov', '.webm', '.mkv')
IMAGE_EXTS = ('.jpg', '.jpeg', '.png', '.webp', '.svg')
SAFE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]*( [A-Za-z0-9_-]+)*$')
STOCK_DIR = '.stock'
MIN_CLIP = 3.0                  # seconds: shorter stock clips are passed over
UA = 'social-generator/1.0'
PIXABAY_LICENCE = 'Pixabay Content License (pixabay.com/service/license-summary)'


# Animals a search can name. A stock hit for "dog ..." must be tagged as a dog: Pixabay's search alone returns a cow.
ANIMALS = {
    'dog': ('dog', 'dogs', 'puppy', 'puppies', 'pup', 'pups', 'doggy', 'hound', 'greyhound', 'whippet', 'lurcher', 'labrador', 'retriever',
            'spaniel', 'terrier', 'collie', 'husky', 'pug', 'poodle', 'beagle', 'dachshund', 'corgi', 'chihuahua', 'bulldog', 'staffie',
            'shepherd', 'boxer', 'rottweiler'),
    'cat': ('cat', 'cats', 'kitten', 'kittens', 'kitty', 'feline', 'tabby', 'ginger cat'),
    'rabbit': ('rabbit', 'rabbits', 'bunny', 'bunnies'),
    'horse': ('horse', 'horses', 'pony', 'ponies', 'foal'),
    'guinea pig': ('guinea pig', 'guinea pigs', 'cavy'),
    'hamster': ('hamster', 'hamsters'),
    'bird': ('bird', 'birds', 'parrot', 'budgie'),
}


NOT_LIVE = ('cartoon', 'animation', 'animated', 'anime', 'illustration', 'vector', '3d', 'render', 'drawing', 'comic', 'mascot',
            'greenscreen', 'green screen', 'chroma', 'ai generated', 'ai art', 'digital art')
SEASONAL = ('christmas', 'xmas', 'santa', 'halloween', 'easter')       # a Christmas tree behind a post that is not about Christmas
FARM = ('lion', 'lions', 'tiger', 'leopard', 'cheetah', 'lynx', 'wolf', 'wolves', 'fox', 'cow', 'cows', 'cattle', 'donkey', 'chicken', 'chickens', 'rooster', 'hen', 'sheep', 'pig', 'goat', 'duck')


def animals_in(text):
    """The animal families a piece of text names, for example 'dog and cat' -> {'dog', 'cat'}."""
    low = ' ' + re.sub(r'[^a-z ]+', ' ', (text or '').lower()) + ' '
    return {fam for fam, words in ANIMALS.items() if any(f' {w} ' in low for w in words)}


def fits_query(query, hit):
    """True unless the query names an animal that the hit's tags do not show."""
    want = animals_in(query)
    if not want:
        return True
    tags = ' '.join(re.split(r'\s*,\s*', hit.get('tags') or ''))
    low = ' ' + re.sub(r'[^a-z ]+', ' ', tags.lower()) + ' '
    farm = any(f' {w} ' in low for w in FARM) and not any(f' {w} ' in ' ' + re.sub(r'[^a-z ]+', ' ', query.lower()) + ' ' for w in FARM)
    cartoon = any(f' {w} ' in low for w in NOT_LIVE)
    qlow = ' ' + re.sub(r'[^a-z ]+', ' ', query.lower()) + ' '
    seasonal = any(f' {w} ' in low and f' {w} ' not in qlow for w in SEASONAL)
    other = animals_in(tags) - want                            # a cat in the picture for a dog
    return want <= animals_in(tags) and not farm and not cartoon and not other and not seasonal


def media_dir():
    """The media library: MEDIA_DIR if set, else media/ next to this file."""
    return Path(os.environ.get('MEDIA_DIR') or Path(__file__).resolve().parent / 'media')


def kind_of(path):
    ext = Path(path).suffix.lower()
    return 'video' if ext in VIDEO_EXTS else 'image' if ext in IMAGE_EXTS else None


def files_in(folder):
    """Every photo and clip under the folder, in path order. Hidden folders (such as .stock) are left out."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    found = []
    for p in folder.rglob('*'):
        rel = p.relative_to(folder)
        if p.is_file() and kind_of(p) and not any(part.startswith('.') for part in rel.parts):
            found.append(p)
    return sorted(found, key=lambda p: p.relative_to(folder).as_posix().lower())


def brand_folder(brand, root=None):
    brand = (brand or '').strip()
    if not SAFE_NAME.match(brand):
        return None
    return (Path(root) if root else media_dir()) / brand


def inside(base, rel):
    """base/rel if it stays inside base, else None (no ../ escapes)."""
    try:
        path = (Path(base) / rel).resolve()
        base = Path(base).resolve()
    except (OSError, ValueError):
        return None
    return path if path == base or base in path.parents else None


# ---------------------------------------------------------------- the draft's Visuals: lines
def parse_line(line):
    """One Visuals: line -> (kind, value): ('stock', query), ('file', path) or ('brand', '')."""
    text = re.sub(r'^[-*•]\s*', '', (line or '').strip())
    text = re.sub(r'^\d{1,3}[.)]\s*', '', text).strip()
    m = re.match(r'^(stock|file|photo|clip|video|library|ai)\s*:\s*(.*)$', text, re.I)
    if m:
        word = m.group(1).lower()
        value = m.group(2).strip()
        if word in ('file', 'photo', 'clip', 'video', 'library'):
            return ('file', value)
        return (word, value)
    if text.lower() in ('brand', 'none', 'no', '-', 'plain'):
        return ('brand', '')
    return ('guess', text)


def stable(key, salt=''):
    return int(hashlib.sha1(f'{key}|{salt}'.encode('utf-8')).hexdigest()[:8], 16)


class Picked:
    """One scene's background: path (None for the brand background), kind ('image', 'video' or None) and where it came from."""
    def __init__(self, path=None, source='brand', credit=None):
        self.path = Path(path) if path else None
        self.kind = kind_of(path) if path else None
        self.source = source
        self.credit = credit or {}

    def record(self, root):
        out = {'source': self.source}
        if self.path:
            try:
                out['file'] = self.path.resolve().relative_to(Path(root).resolve()).as_posix()
            except ValueError:
                out['file'] = self.path.name
        out.update(self.credit)
        return out


def choose(brand, key, lines, scenes, stock=None, root=None, warn=print):
    """[Picked] for each of `scenes` scenes. lines are the draft's Visuals: lines (may be fewer than scenes, or none)."""
    root = Path(root) if root else media_dir()
    folder = brand_folder(brand, root)
    library = files_in(folder) if folder else []
    used = set()
    start = stable(key) % len(library) if library else 0
    step = [0]

    def from_library(pool=None):
        pool = library if pool is None else pool
        if not pool:
            return None
        base = stable(key, str(pool[0].parent)) % len(pool) if pool is not library else start
        for k in range(len(pool)):
            cand = pool[(base + step[0] + k) % len(pool)]
            if cand not in used or k == len(pool) - 1:
                step[0] += 1
                used.add(cand)
                return Picked(cand, 'library')
        return None

    picks = []
    for i in range(scenes):
        kind, value = parse_line(lines[i]) if i < len(lines) else ('library', '')
        got = None
        if kind == 'brand':
            picks.append(Picked())
            continue
        if kind == 'guess' and folder and value:
            p = inside(folder, value)
            if p and (p.is_dir() or (p.is_file() and kind_of(p))):
                kind = 'file'
            else:
                kind = 'stock'
        if kind == 'file':
            p = inside(folder, value) if folder and value else None
            if p and p.is_file() and kind_of(p):
                got = Picked(p, 'library')
                used.add(p)
            elif p and p.is_dir():
                got = from_library(files_in(p))
            if not got:
                warn(f'warning: visual {i + 1}: no photo or clip "{value}" in media/{brand}/, used the library instead')
        elif kind == 'stock':
            if not value:
                warn(f'warning: visual {i + 1}: "stock:" needs words to search for')
            elif stock is None:
                warn(f'warning: visual {i + 1}: stock search "{value}" skipped (set PIXABAY_API_KEY to use stock)')
            else:
                try:
                    got = stock.find(value, i)
                    if got is None:
                        warn(f'warning: visual {i + 1}: no stock result for "{value}", used the library instead')
                except StockError as e:
                    warn(f'warning: visual {i + 1}: stock search "{value}" failed ({e}), used the library instead')
        elif kind == 'ai':
            warn(f'warning: visual {i + 1}: AI pictures are not set up yet ("ai: {value}"), used the library instead')
        if got is None:
            got = from_library() or Picked()
        picks.append(got)
    return picks


# ---------------------------------------------------------------- Pixabay
class StockError(Exception):
    pass


def urllib_get(url, timeout=60):
    """GET a URL -> bytes. Uses the system's proxy settings."""
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise StockError(f'HTTP {e.code}') from None
    except (urllib.error.URLError, OSError) as e:
        raise StockError(str(getattr(e, 'reason', e))) from None


class Pixabay:
    """Search Pixabay for a clip (preferred) or a photo, download it once, and keep both in the cache folder."""
    API = 'https://pixabay.com/api/'

    def __init__(self, key, cache, get=urllib_get):
        self.key, self.cache, self.get = key, Path(cache), get
        self.taken = set()
        self.last_error = None

    @classmethod
    def from_env(cls, root=None, env=None, get=urllib_get):
        key = ((env if env is not None else os.environ).get('PIXABAY_API_KEY') or '').strip()
        return cls(key, (Path(root) if root else media_dir()) / STOCK_DIR, get) if key else None

    def _search(self, kind, query):
        """The hits for one search, from the cache when it has them."""
        name = f'pixabay-{kind}-{hashlib.sha1((query.lower() + "|film").encode("utf-8")).hexdigest()[:16]}.json'
        path = self.cache / name
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding='utf-8'))['hits']
            except (OSError, ValueError, KeyError):
                pass
        params = {'key': self.key, 'q': query[:100], 'safesearch': 'true', 'per_page': 20}
        if kind == 'photo':
            params.update(image_type='photo', orientation='vertical')
        else:
            params.update(video_type='film')                # live action: Pixabay's video search mixes in animations
        url = (self.API + ('videos/' if kind == 'video' else '')) + '?' + urllib.parse.urlencode(params)
        try:
            data = json.loads(self.get(url))
        except ValueError:
            raise StockError('Pixabay sent something that is not JSON') from None
        except StockError as e:
            raise StockError(str(e).replace(self.key, '[key]')) from None
        hits = data.get('hits') if isinstance(data, dict) else None
        if not isinstance(hits, list):
            raise StockError('Pixabay sent no results list')
        self.cache.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'query': query, 'hits': hits}, indent=1), encoding='utf-8')
        return hits

    @staticmethod
    def video_file(hit):
        """(url, width, height) of the best size of a video hit: the smallest that is at least 1080 high, else the largest."""
        sizes = [v for v in (hit.get('videos') or {}).values() if isinstance(v, dict) and v.get('url')]
        if not sizes:
            return None
        big = [v for v in sizes if (v.get('height') or 0) >= 1080]
        v = min(big, key=lambda v: v.get('height') or 0) if big else max(sizes, key=lambda v: v.get('height') or 0)
        return v['url'], v.get('width') or 0, v.get('height') or 0

    def _download(self, url, name):
        path = self.cache / name
        if not path.is_file() or path.stat().st_size == 0:
            self.cache.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f'{path.suffix}.{uuid.uuid4().hex[:8]}.part')     # videos build in parallel and can want the same file
            tmp.write_bytes(self.get(url, timeout=300))
            try:
                os.replace(tmp, path)
            except OSError:                         # another build put the same file there first (Windows refuses the swap)
                tmp.unlink(missing_ok=True)
                if not path.is_file() or path.stat().st_size == 0:
                    raise
        return path

    def find(self, query, scene=0):
        """Picked for the query, or None if nothing fits. A hit already used in this video is passed over."""
        self.last_error = None
        try:
            for kind in ('video', 'photo'):
                for hit in self._search(kind, query):
                    hid = f'{kind}-{hit.get("id")}'
                    if hid in self.taken or not fits_query(query, hit):
                        continue
                    if kind == 'video':
                        if (hit.get('duration') or 0) < MIN_CLIP:
                            continue
                        f = self.video_file(hit)
                        if not f:
                            continue
                        path = self._download(f[0], f'pixabay-{hid}.mp4')
                    else:
                        url = hit.get('largeImageURL') or hit.get('webformatURL')
                        if not url:
                            continue
                        ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
                        path = self._download(url, f'pixabay-{hid}{ext if ext in IMAGE_EXTS else ".jpg"}')
                    self.taken.add(hid)
                    return Picked(path, 'pixabay', {'id': hit.get('id'), 'page': hit.get('pageURL'), 'by': hit.get('user'),
                                                    'query': query, 'licence': PIXABAY_LICENCE})
        except StockError as e:
            self.last_error = str(e)
            raise
        return None


def ensure_folders(root=None):
    """Make media/<Brand>/ for each brand with templates, so the owner can see where files go."""
    import render
    root = Path(root) if root else media_dir()
    for brand in render.T:
        (root / brand).mkdir(parents=True, exist_ok=True)


if __name__ == '__main__':
    import sys
    ensure_folders()
    print(f'media folders are ready under {media_dir()}')
    sys.exit(0)
