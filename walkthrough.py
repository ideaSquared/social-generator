#!/usr/bin/env python3
"""Walkthrough videos: a "screen recording" made by a script, not by a person.

A walkthrough is a list of steps (tap this, type that, scroll, swipe) with captions. This script plays the
steps in headless Chrome against a demo copy of the product, records the screen, then puts the recording in a
phone or browser frame on the brand background with a title card, the captions, a progress bar and an end
card. The result is a 1080x1920 MP4 and a cover image.

No AI, and nothing invented: the only text added is the title, captions, footnote and end line from the config.

    python walkthrough.py walkthroughs/adoptdontshop.json --out out/library/walkthroughs [--only NAME] [--debug]

See docs/walkthroughs.md for the config format and how to run the demo product.
"""
import argparse, base64, json, os, re, shutil, subprocess, sys, tempfile, time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cdp  # noqa: E402

W, H, FPS = 1080, 1920, 30
BAR_H = 10
FADE = 0.3                # cross-fade between the title, the recording and the end card
TITLE_S, END_S = 2.2, 2.8
ACCENT = {'AdoptDontShop': '#dc1a45', 'ideaSquared': '#e8911a', 'CreatrGrid': '#7c3aed', 'Wellyboot Games': '#f2b632'}
BRANDS = tuple(ACCENT)
DEVICES = {
    # scale 2 keeps the recording sharper than the size it is shown at
    'phone': dict(w=390, h=844, scale=2, mobile=True,
                  ua='Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) '
                     'Chrome/126.0.0.0 Mobile Safari/537.36'),
    'desktop': dict(w=1280, h=800, scale=1, mobile=False, ua=None),
}
TOP_KEYS = {'name', 'brand', 'base_url', 'device', 'title', 'end', 'footnote', 'setup', 'steps', 'music', 'serve'}
REQUIRED = ('name', 'brand', 'base_url', 'title', 'steps')
VERBS = {'goto', 'wait_for', 'wait', 'tap', 'type', 'scroll', 'swipe', 'caption', 'js'}
SWIPES = {'left': (-1, 0), 'right': (1, 0), 'up': (0, -1), 'down': (0, 1)}
STEP_KEYS = {'goto': set(), 'wait_for': {'timeout'}, 'wait': set(), 'tap': {'optional'}, 'type': {'text'},
             'scroll': {'in'}, 'swipe': {'on', 'distance'}, 'caption': set(), 'js': set()}
MAX_TEXT = 90
MAX_WAIT_MS = 20000
SETTLE = 0.35             # how much of a wait for the page is kept in the video; the rest is cut out
MIN_FRAME_STDDEV = 2.5


class ConfigError(Exception):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__('; '.join(self.problems))


class StepError(Exception):
    pass


# ---------------------------------------------------------------- config
def _check_step(step, where, setup):
    if not isinstance(step, dict):
        return [f'{where}: must be an object such as {{"tap": "text=Search"}}']
    verbs = [k for k in step if k in VERBS]
    if len(verbs) != 1:
        return [f'{where}: needs exactly one of {", ".join(sorted(VERBS))}']
    verb, value, out = verbs[0], step[verbs[0]], []
    extra = set(step) - {verb} - STEP_KEYS[verb]
    if extra:
        out.append(f'{where}: unknown keys {sorted(extra)} for "{verb}"')
    if verb in ('wait', 'scroll'):
        if isinstance(value, bool) or not isinstance(value, int):
            out.append(f'{where}: "{verb}" must be a whole number')
        elif verb == 'wait' and not 0 <= value <= MAX_WAIT_MS:
            out.append(f'{where}: "wait" must be 0 to {MAX_WAIT_MS} milliseconds')
    elif verb == 'swipe':
        if value not in SWIPES:
            out.append(f'{where}: "swipe" must be one of {", ".join(SWIPES)}')
        if not isinstance(step.get('on'), str) or not step.get('on'):
            out.append(f'{where}: "swipe" needs "on", the element to swipe')
    elif verb == 'caption':
        if not isinstance(value, str) or len(value) > MAX_TEXT:
            out.append(f'{where}: "caption" must be text of at most {MAX_TEXT} characters')
        if setup:
            out.append(f'{where}: captions belong in "steps"; "setup" is not recorded')
    elif not isinstance(value, str) or not value.strip():
        out.append(f'{where}: "{verb}" must be text')
    elif verb == 'js' and not setup:
        out.append(f'{where}: "js" is only allowed in "setup", so the video shows only real taps and typing')
    if verb == 'type' and not isinstance(step.get('text'), str):
        out.append(f'{where}: "type" needs "text", what to type')
    return out


def validate_config(data, folder='.'):
    """Return the list of walkthroughs with defaults filled in. Raises ConfigError listing every problem.

    folder is where the config file is: the folders named in "serve" are relative to it."""
    items = data.get('walkthroughs') if isinstance(data, dict) else data
    if not isinstance(items, list) or not items:
        raise ConfigError(['config must be a non-empty list of walkthroughs (or {"walkthroughs": [...]})'])
    problems, out, seen = [], [], set()
    for i, raw in enumerate(items):
        if not isinstance(raw, dict):
            problems.append(f'walkthrough {i + 1}: must be an object'); continue
        tag = f'walkthrough {i + 1} ({raw.get("name", "?")})'
        unknown = set(raw) - TOP_KEYS
        if unknown:
            problems.append(f'{tag}: unknown keys {sorted(unknown)}')
        missing = [k for k in REQUIRED if not raw.get(k)]
        if missing:
            problems.append(f'{tag}: missing {missing}'); continue
        name = raw['name']
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', name):
            problems.append(f'{tag}: name must be letters, digits, "-" or "_"')
        elif name in seen:
            problems.append(f'{tag}: duplicate name')
        seen.add(name)
        if raw['brand'] not in BRANDS:
            problems.append(f'{tag}: brand must be one of {BRANDS}')
        device = raw.get('device', 'phone')
        if device not in DEVICES:
            problems.append(f'{tag}: device must be one of {tuple(DEVICES)}')
        url = raw['base_url']
        if not isinstance(url, str) or urlparse(url).scheme not in ('http', 'https', 'file'):
            problems.append(f'{tag}: base_url must start with http://, https:// or file://')
        for key in ('title', 'end', 'footnote'):
            v = raw.get(key)
            if v is not None and (not isinstance(v, str) or len(v) > MAX_TEXT):
                problems.append(f'{tag}: {key} must be text of at most {MAX_TEXT} characters')
        music = raw.get('music', True)
        if not isinstance(music, bool):
            problems.append(f'{tag}: music must be true or false')
        serve = raw.get('serve', {})
        if not isinstance(serve, dict) or not all(isinstance(k, str) and k.startswith('/') and k.endswith('/') and isinstance(v, str) and v
                                                 for k, v in serve.items()):
            problems.append(f'{tag}: serve must map a path such as "/uploads/demo/" to a folder')
            serve = {}
        for key, setup in (('setup', True), ('steps', False)):
            steps = raw.get(key, [])
            if not isinstance(steps, list):
                problems.append(f'{tag}: {key} must be a list'); continue
            for n, step in enumerate(steps):
                problems += _check_step(step, f'{tag}: {key} {n + 1}', setup)
        out.append(dict(name=name, brand=raw['brand'], base_url=url.rstrip('/'), device=device, title=raw['title'],
                        end=raw.get('end') or '', footnote=raw.get('footnote') or '', music=music,
                        serve={k: os.path.normpath(os.path.join(folder, v)) for k, v in serve.items()},
                        setup=raw.get('setup', []), steps=raw['steps']))
    if problems:
        raise ConfigError(problems)
    return out


def load_config(path):
    try:
        with open(path, encoding='utf-8') as f:
            return validate_config(json.load(f), os.path.dirname(os.path.abspath(path)))
    except (OSError, ValueError) as e:
        raise ConfigError([f'cannot read config {path}: {e}'])


# ---------------------------------------------------------------- the timeline (pure)
def apply_cuts(times, cuts):
    """Move each time earlier by the cut time before it. A time inside a cut lands on the cut's start."""
    out = []
    for t in times:
        shift = 0.0
        for a, b in cuts:
            if t >= b:
                shift += b - a
            elif t > a:
                shift += t - a
        out.append(t - shift)
    return out


def frame_durations(times, end):
    """How long each frame stays on screen: until the next frame, and the last one until `end`."""
    nxt = list(times[1:]) + [max(end, times[-1])]
    return [max(0.0, b - a) for a, b in zip(times, nxt)]


def caption_segments(marks, total):
    """[(text, seconds)] covering the whole recording. marks are (time, text), in order. Before the first
    caption the text is empty; a caption that would show for under a fifth of a second is dropped."""
    marks = [(0.0, '')] + [(min(max(t, 0.0), total), text) for t, text in marks]
    segs = []
    for (t, text), (nxt, _) in zip(marks, marks[1:] + [(total, '')]):
        if nxt - t < 0.2:
            continue
        if segs and segs[-1][0] == text:
            segs[-1] = (text, segs[-1][1] + nxt - t)
        else:
            segs.append((text, nxt - t))
    if not segs:
        return [('', total)]
    short = total - sum(d for _, d in segs)
    segs[-1] = (segs[-1][0], segs[-1][1] + short)
    return segs


# ---------------------------------------------------------------- layout (pure)
def plan_layout(device):
    """Where everything goes on the 1080x1920 frame: the caption box, the device and its screen.

    The top 170 and bottom 220 pixels are left clear, because Reels and TikTok draw their own buttons there."""
    if device == 'phone':
        sw = 560
        sh = round(sw * DEVICES['phone']['h'] / DEVICES['phone']['w'])
        b = 20
        x, y = (W - sw - 2 * b) // 2, 440
        return dict(text=(90, 200, 900, 220), x=x, y=y, sw=sw, sh=sh, b=b, ow=sw + 2 * b, oh=sh + 2 * b, bar=0,
                    screen=(x + b, y + b), radius=round(sw * 0.13))
    sw = 960
    sh = round(sw * DEVICES['desktop']['h'] / DEVICES['desktop']['w'])
    bar = round(sw * 0.045)
    x, y = (W - sw) // 2, 700
    return dict(text=(90, 260, 900, 380), x=x, y=y, sw=sw, sh=sh, b=0, ow=sw, oh=sh + bar, bar=bar,
                screen=(x, y + bar), radius=0)


# ---------------------------------------------------------------- driving the page
PAGE_JS = r"""
(() => {
  if (window.__wt) return;
  const visible = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05; };
  const inView = r => r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const find = sel => {
    let found = [];
    const tagged = /^([a-z][a-z0-9]*):text=/.exec(sel);       // "button:text=TikTok": only that kind of element
    if (tagged || sel.startsWith('text=')) {
      const want = norm(sel.slice(sel.indexOf('text=') + 5)).toLowerCase();
      const all = [...document.querySelectorAll(tagged ? tagged[1] : 'button, a, [role=button], [role=tab], [role=link], label, summary, input[type=submit], h1, h2, h3, h4, p, span, div')];
      const label = el => norm(el.innerText || el.value || el.getAttribute('aria-label')).toLowerCase();
      found = all.filter(el => label(el) === want && visible(el));
      if (!found.length) found = all.filter(el => label(el).includes(want) && visible(el) && !el.querySelector('button, a'));
      // the smallest match is the control itself, not a container that happens to hold only it
      found.sort((a, b) => a.getBoundingClientRect().width * a.getBoundingClientRect().height -
                           b.getBoundingClientRect().width * b.getBoundingClientRect().height);
    } else {
      found = [...document.querySelectorAll(sel)].filter(visible);
    }
    // prefer one already on screen, so a tap goes where the viewer is looking
    return found.find(el => inView(el.getBoundingClientRect())) || found[0] || null;
  };
  const dot = () => {
    let d = document.getElementById('__wt_dot');
    if (!d) {
      d = document.createElement('div'); d.id = '__wt_dot';
      d.style.cssText = 'position:fixed;left:0;top:0;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;' +
        'background:rgba(15,23,42,.28);border:3px solid rgba(255,255,255,.95);box-shadow:0 2px 10px rgba(0,0,0,.35);' +
        'z-index:2147483647;pointer-events:none;opacity:0;transform:translate(' + innerWidth / 2 + 'px,' + innerHeight * .8 + 'px)';
      document.documentElement.appendChild(d);
    }
    return d;
  };
  window.__wt = {
    box(sel) {
      const el = find(sel);
      if (!el) return null;
      const r = el.getBoundingClientRect();
      const x = r.left + r.width / 2, y = r.top + r.height / 2;
      // "on screen" means a tap at its centre would land on it: not scrolled away, and not under a fixed bar
      const hit = x >= 0 && x <= innerWidth && y >= 0 && y <= innerHeight ? document.elementFromPoint(x, y) : null;
      return { x, y, w: r.width, h: r.height, onScreen: !!hit && (el.contains(hit) || hit.contains(el)) };
    },
    centre(sel) { const el = find(sel); if (el) el.scrollIntoView({ block: 'center', behavior: 'smooth' }); return !!el; },
    move(x, y, ms) { const d = dot(); d.style.transition = 'transform ' + ms + 'ms cubic-bezier(.4,0,.2,1), opacity 150ms';
      d.style.opacity = 1; d.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(1)'; },
    press(down) { const d = dot(); d.style.transition = 'transform 120ms, opacity 150ms';
      d.style.transform = d.style.transform.replace(/scale\([^)]*\)/, 'scale(' + (down ? .7 : 1) + ')'); },
    hide() { dot().style.opacity = 0; },
    scroll(sel, dy, ms) {
      const el = sel ? find(sel) : null;
      const start = el ? el.scrollTop : scrollY, t0 = performance.now();
      const tick = now => {
        const k = Math.min(1, (now - t0) / ms), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        if (el) el.scrollTop = start + dy * e; else scrollTo(0, start + dy * e);
        if (k < 1) requestAnimationFrame(tick); };
      requestAnimationFrame(tick);
    },
  };
})();
"""


class Session(cdp.Page):
    """A Chrome page that can be recorded.

    The recording is Chrome's own screencast: a frame each time the screen changes. Chrome sizes those frames by
    the scale it was started with, not the emulated device's, which is why record() passes the scale on the
    command line as well. Requests for the paths in `serve` are answered from a local folder: see "serve" in
    docs/walkthroughs.md."""

    def __init__(self, ws, frames_dir, serve=None):
        super().__init__(ws)
        self.frames_dir, self.frames, self.recording, self.serve = frames_dir, [], False, serve or {}

    def _send(self, method, params):
        """Send without waiting for the answer (which nothing needs)."""
        self.next_id += 1
        self.ws.send(json.dumps({'id': self.next_id, 'method': method, 'params': params}))

    def _take(self, msg):
        """Deal with a message Chrome sent unasked. True when it was a paused request or a frame."""
        method, p = msg.get('method'), msg.get('params', {})
        if method == 'Page.screencastFrame':
            self._send('Page.screencastFrameAck', {'sessionId': p['sessionId']})
            if self.recording:
                path = os.path.join(self.frames_dir, f'{len(self.frames):06d}.jpg')
                with open(path, 'wb') as f:
                    f.write(base64.b64decode(p['data']))
                self.frames.append((time.time(), path))
            return True
        if method != 'Fetch.requestPaused':
            return False
        body = local_file(self.serve, p['request']['url'])
        if body is None:
            self._send('Fetch.continueRequest', {'requestId': p['requestId']})
            return True
        kind = 'image/png' if body[:4] == b'\x89PNG' else 'image/webp' if body[8:12] == b'WEBP' else 'image/jpeg'
        self._send('Fetch.fulfillRequest', {
            'requestId': p['requestId'], 'responseCode': 200, 'body': base64.b64encode(body).decode(),
            'responseHeaders': [{'name': 'Content-Type', 'value': kind}, {'name': 'Access-Control-Allow-Origin', 'value': '*'},
                                {'name': 'Cache-Control', 'value': 'no-store'},
                                {'name': 'Cross-Origin-Resource-Policy', 'value': 'cross-origin'}]})
        return True

    def _note(self, msg):
        if not self._take(msg) and 'method' in msg:
            self.events.append(msg)
            del self.events[:-200]

    def call(self, method, params=None, timeout=60):
        self.next_id += 1
        want = self.next_id
        self.ws.send(json.dumps({'id': want, 'method': method, 'params': params or {}}))
        deadline = time.time() + timeout
        while True:
            msg = json.loads(self.ws.recv(max(0.1, deadline - time.time())))
            if msg.get('id') == want:
                if 'error' in msg:
                    raise cdp.CDPError(f"{method}: {msg['error'].get('message', 'failed')}")
                return msg.get('result', {})
            self._note(msg)

    def start_recording(self, width, height):
        self.recording = True
        self.call('Page.startScreencast', {'format': 'jpeg', 'quality': 92, 'maxWidth': width, 'maxHeight': height,
                                           'everyNthFrame': 1})

    def stop_recording(self):
        self.call('Page.stopScreencast')
        self.recording = False

    def wait_event(self, name, timeout):
        """True once the named event has arrived. Unlike cdp.Page's, this keeps answering paused requests."""
        deadline = time.time() + timeout
        while not any(e.get('method') == name for e in self.events):
            left = deadline - time.time()
            if left <= 0:
                return False
            self.pump(min(left, 0.1))
        self.events = [e for e in self.events if e.get('method') != name]
        return True

    def pump(self, seconds):
        """Wait, dealing with whatever Chrome sends meanwhile (frames, while recording)."""
        deadline = time.time() + seconds
        while True:
            left = deadline - time.time()
            if left <= 0:
                return
            try:
                self._note(json.loads(self.ws.recv(left)))
            except cdp.CDPError:
                return

    def js(self, expression, await_promise=False):
        r = self.call('Runtime.evaluate', {'expression': expression, 'returnByValue': True, 'awaitPromise': await_promise})
        if r.get('exceptionDetails'):
            raise StepError('the page raised an error: ' + r['exceptionDetails'].get('text', 'unknown'))
        return r.get('result', {}).get('value')


def local_file(serve, url):
    """The bytes to answer `url` with, or None when it is not under a served path or the file is missing.

    serve maps a URL path prefix to a folder. Only plain file names are served, never a path that climbs out."""
    path = urlparse(url).path
    for prefix, folder in serve.items():
        name = path[len(prefix):] if path.startswith(prefix) else None
        if name and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', name):
            try:
                with open(os.path.join(folder, name), 'rb') as f:
                    return f.read()
            except OSError:
                return None
    return None


class Player:
    """Plays walkthrough steps on a Session and notes what the video needs: captions and stretches to cut."""

    def __init__(self, page, wt, debug_dir=None):
        self.page, self.wt, self.dev = page, wt, DEVICES[wt['device']]
        self.captions, self.cuts, self.debug_dir, self.n = [], [], debug_dir, 0

    def wt_js(self, call, await_promise=False):
        self.page.js(PAGE_JS)
        return self.page.js(f'window.__wt.{call}', await_promise)

    def wait_for(self, selector, timeout=15000):
        """Wait until the element is on the page. In a recording, all but a moment of the wait is cut out."""
        start = time.time()
        while True:
            box = self.wt_js(f'box({json.dumps(selector)})')
            if box:
                break
            if (time.time() - start) * 1000 > timeout:
                raise StepError(f'"{selector}" did not appear within {timeout / 1000:g} seconds')
            self.page.pump(0.15)
        self.page.pump(SETTLE)
        end = time.time()
        if self.page.recording and end - start > 2 * SETTLE:
            self.cuts.append((start, end - SETTLE))
        return box

    def _point(self, selector):
        """Bring the element into view and return its centre."""
        box = self.wait_for(selector)
        if not box['onScreen']:
            self.wt_js(f'centre({json.dumps(selector)})')
            for _ in range(12):                      # a long scroll takes a while: wait until it has stopped
                self.page.pump(0.35)
                now = self.wt_js(f'box({json.dumps(selector)})') or box
                still, box = abs(now['y'] - box['y']) < 1, now
                if still:
                    break
        return box['x'], box['y']

    def _touch(self, kind, x, y):
        if self.dev['mobile']:
            points = [] if kind == 'touchEnd' else [{'x': round(x), 'y': round(y)}]
            self.page.call('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})
        else:
            kinds = {'touchStart': 'mousePressed', 'touchMove': 'mouseMoved', 'touchEnd': 'mouseReleased'}
            self.page.call('Input.dispatchMouseEvent', {'type': kinds[kind], 'x': round(x), 'y': round(y),
                                                        'button': 'left', 'buttons': 0 if kind == 'touchEnd' else 1, 'clickCount': 1})

    def tap(self, selector):
        x, y = self._point(selector)
        self.wt_js(f'move({x},{y},420)')
        self.page.pump(0.5)
        self.wt_js('press(true)')
        self.page.pump(0.13)
        self._touch('touchStart', x, y)
        self._touch('touchEnd', x, y)
        self.wt_js('press(false)')
        self.page.pump(0.35)
        self.wt_js('hide()')

    def type(self, selector, text):
        self.tap(selector)
        for ch in text:
            self.page.call('Input.insertText', {'text': ch})
            self.page.pump(0.05)
        self.page.pump(0.3)

    def scroll(self, dy, inside=None):
        ms = min(1600, max(500, abs(dy) * 1.4))
        self.wt_js(f'scroll({json.dumps(inside)},{int(dy)},{int(ms)})')
        self.page.pump(ms / 1000 + 0.3)

    def swipe(self, direction, on, distance=None):
        x, y = self._point(on)
        dx, dy = SWIPES[direction]
        dist = distance or round(self.dev['w'] * 0.62)
        self.wt_js(f'move({x},{y},380)')
        self.page.pump(0.45)
        self.wt_js('press(true)')
        self._touch('touchStart', x, y)
        steps = 14
        for i in range(1, steps + 1):
            k = i / steps
            e = 1 - (1 - k) ** 2
            px, py = x + dx * dist * e, y + dy * dist * e
            self._touch('touchMove', px, py)
            self.wt_js(f'move({px},{py},0)')
            self.page.pump(0.03)
        self._touch('touchEnd', px, py)
        self.wt_js('hide()')
        self.page.pump(0.6)

    def goto(self, target):
        url = target if re.match(r'^[a-z]+://', target) else self.wt['base_url'] + target
        start = time.time()
        self.page.events = []
        nav = self.page.call('Page.navigate', {'url': url})
        if nav.get('errorText'):
            raise StepError(f'{url} did not load ({nav["errorText"]})')
        self.page.wait_event('Page.loadEventFired', 60)
        self.page.pump(0.5)
        if self.page.recording:
            self.cuts.append((start, time.time() - SETTLE))

    def play(self, step):
        self.n += 1
        if 'goto' in step:
            self.goto(step['goto'])
        elif 'wait_for' in step:
            self.wait_for(step['wait_for'], step.get('timeout', 15000))
        elif 'wait' in step:
            self.page.pump(step['wait'] / 1000)
        elif 'tap' in step:
            if step.get('optional') and not self.wt_js(f'box({json.dumps(step["tap"])})'):
                return
            self.tap(step['tap'])
        elif 'type' in step:
            self.type(step['type'], step['text'])
        elif 'scroll' in step:
            self.scroll(step['scroll'], step.get('in'))
        elif 'swipe' in step:
            self.swipe(step['swipe'], step['on'], step.get('distance'))
        elif 'caption' in step:
            self.captions.append((time.time(), step['caption']))
        elif 'js' in step:
            self.page.js(step['js'], await_promise=True)
            self.page.pump(0.2)
        if self.debug_dir:
            shot = self.page.call('Page.captureScreenshot', {'format': 'png'}, timeout=60)
            verb = next(k for k in step if k in VERBS)
            with open(os.path.join(self.debug_dir, f'{self.wt["name"]}_{self.n:02d}_{verb}.png'), 'wb') as f:
                f.write(base64.b64decode(shot['data']))


def describe(step):
    verb = next((k for k in step if k in VERBS), '?')
    return f'{verb} {json.dumps(step[verb])}' if verb in step else str(step)


def record(wt, frames_dir, chrome, debug_dir=None):
    """Play the walkthrough and record its "steps". Returns (frames [(seconds, path)], captions [(seconds, text)], total seconds)."""
    dev = DEVICES[wt['device']]
    profile = tempfile.mkdtemp(prefix='wt-')
    args = cdp.launch_args(chrome, profile)
    args.insert(1, f'--force-device-scale-factor={dev["scale"]}')     # the screencast is sized by this, not the emulation
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ws = None
    try:
        port = cdp._debug_port(profile, proc)
        ws = cdp.WebSocket('127.0.0.1', port, cdp._page_socket(port))
        page = Session(ws, frames_dir, wt['serve'])
        page.call('Page.enable')
        page.call('Emulation.setDeviceMetricsOverride', cdp.metrics(dev['w'], dev['h'], dev['scale'], dev['mobile']))
        if dev['mobile']:
            page.call('Emulation.setTouchEmulationEnabled', {'enabled': True, 'maxTouchPoints': 1})
        if dev['ua']:
            page.call('Emulation.setUserAgentOverride', {'userAgent': dev['ua']})
        page.call('Page.addScriptToEvaluateOnNewDocument', {'source': PAGE_JS})
        if wt['serve']:
            page.call('Fetch.enable', {'patterns': [{'urlPattern': f'*{prefix}*'} for prefix in wt['serve']]})
        player = Player(page, wt, debug_dir)
        where = 'setup'
        try:
            for i, step in enumerate(wt['setup']):
                where = f'setup {i + 1} ({describe(step)})'
                player.play(step)
            page.start_recording(dev['w'] * dev['scale'], dev['h'] * dev['scale'])
            start = time.time()
            page.pump(0.6)
            for i, step in enumerate(wt['steps']):
                where = f'step {i + 1} ({describe(step)})'
                player.play(step)
            page.pump(0.8)
            end = time.time()
            page.stop_recording()
        except (StepError, cdp.CDPError) as e:
            if debug_dir:
                try:
                    shot = page.call('Page.captureScreenshot', {'format': 'png'}, timeout=30)
                    with open(os.path.join(debug_dir, f'{wt["name"]}_failed.png'), 'wb') as f:
                        f.write(base64.b64decode(shot['data']))
                except cdp.CDPError:
                    pass
            raise StepError(f'{where}: {e}')
        if not page.frames:
            raise StepError('nothing was recorded')
        cuts = [(a - start, b - start) for a, b in player.cuts]
        times = apply_cuts([max(0.0, t - start) for t, _ in page.frames], cuts)
        marks = apply_cuts([t - start for t, _ in player.captions], cuts)
        total = apply_cuts([end - start], cuts)[0]
        frames = [(t, path) for t, (_, path) in zip(times, page.frames)]
        return frames, list(zip(marks, [text for _, text in player.captions])), total
    except FileNotFoundError:
        raise StepError(f'Chrome not found ({chrome}); set the CHROME environment variable')
    finally:
        cdp._shut_down(proc, ws)
        shutil.rmtree(profile, ignore_errors=True)


# ---------------------------------------------------------------- composing
def still_html(wt, caption, plan, blank):
    """The background for one caption: brand background, lock-up, caption, footnote and the empty device."""
    import render as R
    import lib
    import product_shots as PS
    P = PS.brand_parts(wt['brand'], W, H, 'wt')
    body = P['bg']
    body += f'<div style="position:absolute;left:90px;top:96px;z-index:3;transform:scale(.8);transform-origin:left top">{P["lock"]()}</div>'
    if caption:
        tx, ty, tw, th = plan['text']
        text = lib.typo(caption)
        size, _ = PS.fit_text(text, '', tw, th, P['em'])
        body += (f'<div style="position:absolute;left:{tx}px;top:{ty}px;width:{tw}px;height:{th}px;display:flex;align-items:flex-end">'
                 f'<h1 style="font-size:{min(size, 68)}px;line-height:1.1;color:{P["h1"]};{P["h1css"]};text-wrap:balance">{R.esc(text)}</h1></div>')
    f = dict(x=plan['x'], y=plan['y'], sw=plan['sw'], sh=plan['sh'], b=plan['b'], ow=plan['ow'], oh=plan['oh'], bar=plan['bar'])
    if wt['device'] == 'phone':
        body += PS.phone_html(f, blank)
    else:
        body += PS.desktop_html(f, blank, PS.url_host(wt['base_url']) if not wt['base_url'].startswith('http://localhost') else '', False)
    if wt['footnote']:
        body += R.foot_html(wt['footnote'], H, wt['brand'], bottom=150)
    return R.page_html(P['css'], body, W, H)


def card_html(wt, kind, text):
    import render as R
    import lib
    tpl = R.T.get(wt['brand'])
    text = lib.typo(text)
    if tpl:
        body = tpl['vtitle'](text, W, H) if kind == 'title' else tpl['vend'](text, W, H)
        css = tpl['css']
    else:
        body = R.cg_vtitle(text, W, H) if kind == 'title' else R.cg_end(text, W, H, 420)
        css = R.CG_CSS
    return R.page_html(css, body, W, H)


def write_mask(path, plan):
    """White where the recording shows, black where the device's rounded corners hide it."""
    from PIL import Image, ImageDraw
    s = 4
    im = Image.new('L', (plan['sw'] * s, plan['sh'] * s), 0)
    ImageDraw.Draw(im).rounded_rectangle((0, 0, plan['sw'] * s - 1, plan['sh'] * s - 1), radius=plan['radius'] * s, fill=255)
    im.resize((plan['sw'], plan['sh']), Image.LANCZOS).save(path)


def write_frame_list(path, frames, total):
    """The ffmpeg concat list that shows each recorded frame for as long as it was on screen."""
    durs = frame_durations([t for t, _ in frames], total)
    lines = ['ffconcat version 1.0']
    for (_, p), d in zip(frames, durs):
        if d > 0:
            lines += [f"file '{os.path.abspath(p)}'", f'duration {d:.4f}']
    lines.append(f"file '{os.path.abspath(frames[-1][1])}'")       # the concat format drops the last duration without this
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def build_command(title_png, stills, end_png, frame_list, mask_png, out_path, plan, accent, total, track=None, start=0.0):
    """The ffmpeg argument list for the finished video (pure: nothing is run).

    stills is [(png, seconds)], one per caption, and together they last `total` seconds: the length of the
    recording. end_png may be None. track is a music file or None."""
    if not stills or abs(sum(d for _, d in stills) - total) > 0.05:
        raise ValueError('the caption backgrounds must cover the recording exactly')
    cards = [(title_png, TITLE_S)] + list(stills) + ([(end_png, END_S)] if end_png else [])
    cmd = ['ffmpeg', '-y', '-loglevel', 'error']
    for png, d in cards:
        cmd += ['-loop', '1', '-framerate', str(FPS), '-t', f'{d + FADE:.3f}', '-i', png]
    n = len(cards)
    cmd += ['-f', 'concat', '-safe', '0', '-i', frame_list, '-loop', '1', '-framerate', str(FPS), '-i', mask_png]
    parts = [f'[{i}:v]scale={W}:{H},setsar=1,format=yuv420p,fps={FPS}[c{i}]' for i in range(n)]
    prev, off = '[c0]', 0.0
    for i in range(1, n):
        off += cards[i - 1][1]
        parts.append(f'{prev}[c{i}]xfade=transition=fade:duration={FADE}:offset={off:.3f}[x{i}]')
        prev = f'[x{i}]'
    length = sum(d for _, d in cards) + FADE
    sx, sy = plan['screen']
    parts.append(f'[{n}:v]fps={FPS},scale={plan["sw"]}:{plan["sh"]}:flags=lanczos,format=rgba,'
                 f'tpad=stop_mode=clone:stop_duration=1,trim=duration={total:.3f},setpts=PTS-STARTPTS+{TITLE_S:.3f}/TB[scr]')
    parts.append(f'[{n + 1}:v]format=gray,trim=duration={total:.3f},setpts=PTS-STARTPTS+{TITLE_S:.3f}/TB[msk]')
    parts.append('[scr][msk]alphamerge,'
                 f'fade=t=in:st={TITLE_S:.3f}:d={FADE}:alpha=1,fade=t=out:st={TITLE_S + total - FADE:.3f}:d={FADE}:alpha=1[phone]')
    parts.append(f'{prev}[phone]overlay=x={sx}:y={sy}:eof_action=pass[withscr]')
    parts.append(f'color=c={accent}:s={W}x{BAR_H}:r={FPS}:d={length:.3f},format=yuv420p[bar]')
    parts.append(f'[withscr]drawbox=x=0:y=0:w=iw:h={BAR_H}:color=white@0.18:t=fill[tr]')
    parts.append(f"[tr][bar]overlay=x='-W+W*t/{length:.3f}':y=0:eval=frame:shortest=1,format=yuv420p[v]")
    audio = ['-an']
    if track:
        import music
        cmd += music.input_args(track)
        parts.append(music.audio_filter(n + 2, length, start))
        audio = music.output_args(length)
    cmd += ['-filter_complex', ';'.join(parts), '-map', '[v]', '-t', f'{length:.3f}', '-c:v', 'libx264',
            '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', '-r', str(FPS)] + audio + ['-movflags', '+faststart', out_path]
    return cmd


def check_frames(frames):
    """Raise StepError when the recording is blank: the product was not running, or the page did not render."""
    from PIL import Image, ImageStat
    sample = frames[:: max(1, len(frames) // 5)]
    if all(max(ImageStat.Stat(Image.open(p).convert('L')).stddev) < MIN_FRAME_STDDEV for _, p in sample):
        raise StepError('the recording is blank: is the demo product running?')


def pick_track(wt, index):
    import music
    if not wt['music']:
        return None, 0.0
    name, start = music.pick(music.tracks_for(wt['brand']), music.load_cuts(), index)
    return music.resolve(name), start


def make(wt, out_dir, chrome, index=0, debug_dir=None, check=False):
    """Record and compose one walkthrough. Returns the MP4 path.

    With check, the steps are played and the recording is thrown away: no video is made. Returns a line saying
    how long the video would be."""
    import render as R
    tmp = tempfile.mkdtemp(prefix='wt-work-')
    try:
        frames_dir = os.path.join(tmp, 'frames')
        os.makedirs(frames_dir)
        frames, marks, total = record(wt, frames_dir, chrome, debug_dir)
        check_frames(frames)
        if check:
            return f'{wt["name"]}: ok, {TITLE_S + total + (END_S if wt["end"] else 0):.0f} seconds'
        plan = plan_layout(wt['device'])

        def render(name, html):
            hp, png = os.path.join(tmp, name + '.html'), os.path.join(tmp, name + '.png')
            with open(hp, 'w', encoding='utf-8') as f:
                f.write(html)
            R.shot((hp, png, W, H))
            return png

        from PIL import Image
        blank = os.path.join(tmp, 'blank.png')
        Image.new('RGB', (8, 8), '#0d1017').save(blank)
        title = render('title', card_html(wt, 'title', wt['title']))
        end = render('end', card_html(wt, 'end', wt['end'])) if wt['end'] else None
        stills = [(render(f'still{i}', still_html(wt, text, plan, blank)), d) for i, (text, d) in enumerate(caption_segments(marks, total))]
        mask, flist = os.path.join(tmp, 'mask.png'), os.path.join(tmp, 'frames.txt')
        write_mask(mask, plan)
        write_frame_list(flist, frames, total)
        track, start = pick_track(wt, index)
        mp4 = os.path.join(out_dir, wt['name'] + '.mp4')
        done = subprocess.run(build_command(title, stills, end, flist, mask, mp4, plan, ACCENT[wt['brand']], total, track, start),
                              capture_output=True, text=True)
        if done.returncode:
            raise StepError('ffmpeg failed: ' + done.stderr.strip()[-400:])
        shutil.copyfile(title, os.path.join(out_dir, wt['name'] + '_cover.png'))
        return mp4
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description='Scripted walkthrough videos of a demo product.')
    ap.add_argument('config')
    ap.add_argument('--out', default='out/library/walkthroughs')
    ap.add_argument('--only', help='comma-separated walkthrough names')
    ap.add_argument('--check', action='store_true', help='play every step to prove it still works, without making a video')
    ap.add_argument('--debug', action='store_true', help='also save a screenshot after every step, in <out>/debug')
    a = ap.parse_args(argv)
    try:
        items = load_config(a.config)
    except ConfigError as e:
        for p in e.problems:
            print('config error:', p, file=sys.stderr)
        return 2
    if a.only:
        want = {s.strip() for s in a.only.split(',')}
        unknown = want - {w['name'] for w in items}
        if unknown:
            print('unknown walkthrough names:', ', '.join(sorted(unknown)), file=sys.stderr)
            return 2
    from render import CHROME
    os.makedirs(a.out, exist_ok=True)
    debug_dir = os.path.join(a.out, 'debug') if a.debug else None
    if debug_dir:
        os.makedirs(debug_dir, exist_ok=True)
    failed = 0
    for index, wt in enumerate(items):
        if a.only and wt['name'] not in want:
            continue
        try:
            print(make(wt, a.out, CHROME, index, debug_dir, a.check), flush=True)
        except (StepError, cdp.CDPError, RuntimeError) as e:
            failed += 1
            print(f'{wt["name"]}: FAILED: {e}', file=sys.stderr)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
