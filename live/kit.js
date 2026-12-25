// The drawing helpers, and the two ways to show a picture: all at once (show), or drawn on by hand (draw).
// A visual is a function that calls these. W and H are the canvas, `wide` says which of the two shapes it is.
const VISUALS = {};
const stage = document.getElementById('stage'), art = document.getElementById('art');
const css = n => getComputedStyle(document.documentElement).getPropertyValue('--' + n).trim();
const C = Object.fromEntries(['ice', 'snow', 'ink', 'steel', 'frost', 'lamp', 'on-lamp', 'red', 'biro'].map(n => [n, css(n)]));
let wide, W, H, made = [];          // made: everything in the picture, in the order it was drawn
let split = false;                  // a video draws the headline first, as step 0, so that the first card can wait for its word
let focus = false;                  // a session's picture: what has been said fades back while the next thing is drawn

const keep = (el, step) => { if (step) el.dataset.step = step; made.push(el); return el; };
const words = s => { const d = document.createElement('div'); d.innerHTML = s; return d.textContent.split(/\s+/).filter(Boolean); };
const spell = (el, s) => words(s).forEach((w, i) => {
  if (i) el.append(' ');
  el.append(Object.assign(document.createElement('span'), {className: 'w', textContent: w}));
});

/** A printed shape has dead straight edges. This gives it the wobble of one drawn by hand, the same every time. */
function wobble(el) {
  const L = el.getTotalLength(), gap = 6;
  if (L < 40) return el;
  const seed = made.length * 1.7, off = (s, k) => 1.5 * Math.sin(s / 47 + seed + k) + .9 * Math.sin(s / 19 + seed * 2 + k * 3);
  const subs = []; let last;
  for (let s = 0; ; s = Math.min(s + gap, L)) {
    const p = el.getPointAtLength(s);
    if (!last || Math.hypot(p.x - last.x, p.y - last.y) > gap * 1.6) subs.push([]);
    const edge = p.x <= 0 || p.x >= W || p.y >= H;           // the ground must still reach the side of the paper
    const past = (v, max) => v <= 0 ? v - 12 : v >= max ? v + 12 : v;
    subs.at(-1).push(edge ? [past(p.x, W), past(p.y, H), p] : [p.x + off(s, 0), p.y + off(s, 2), p]);
    last = p;
    if (s >= L) break;
  }
  const d = subs.map(q => {
    const a = q[0][2], b = q.at(-1)[2];
    return 'M' + q.map(([x, y]) => x.toFixed(1) + ' ' + y.toFixed(1)).join('L') + (q.length > 3 && Math.hypot(a.x - b.x, a.y - b.y) < gap + 2 ? 'Z' : '');
  }).join('');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  for (const {name, value} of el.attributes) if (!/^(x|y|width|height|rx|cx|cy|r|d)$/.test(name)) path.setAttribute(name, value);
  path.setAttribute('d', d);
  el.replaceWith(path);
  return path;
}
/** One SVG shape. draw: 'wipe' colours it in from left to right instead of outlining it first. clean: true skips the wobble.
    under: true is the wider line beneath the next one, drawn at the same time as it. */
function S(tag, attrs, step, parent = art) {
  let el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  const {draw, clean, under, ...rest} = attrs;
  if (rest.stroke && !rest.fill) rest.fill = 'none';
  for (const k in rest) el.setAttribute(k, rest[k]);
  parent.append(el);
  if (parent !== art || !el.getTotalLength) return el;
  if (!clean && !(Math.min(rest.width, rest.height) < 8)) el = wobble(el);
  el.dataset.draw = draw || 'line'; if (under) el.dataset.under = 1;
  return keep(el, step);
}
/** The headline. */
function title(s) { const h = document.createElement('h1'); spell(h, s); stage.append(h); keep(h); }
/** A block of printed words that wraps at w. cls: sign, big, small. */
function T(x, y, w, s, cls = '', step, style = '') {
  const el = document.createElement('div');
  el.className = 't ' + cls;
  el.style.cssText = `left:${x}px;top:${y}px;width:${w}px;${style}`;
  spell(el, s);
  stage.append(el);
  return keep(el, step);
}
/** Alex's handwriting. The words live in notes.json, never here. */
function pen(key, x, y, w, step, turn = -2, style = '') {
  if (!(key in NOTES)) throw Error('notes.json has no "' + key + '"');
  const el = T(x, y, w, NOTES[key], '', step, `transform:rotate(${turn}deg);${style}`);
  el.className = 'pen';
  return el;
}
/** A biro arrow from one point to another. bend pushes the middle sideways. */
function arrow(x1, y1, x2, y2, bend = 40, step, colour = C.biro, width = 5) {
  const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy) || 1;
  const cx = (x1 + x2) / 2 - dy / L * bend, cy = (y1 + y2) / 2 + dx / L * bend;
  const a = Math.atan2(y2 - cy, x2 - cx), h = 24;
  const tip = s => `${x2 - h * Math.cos(a + s)} ${y2 - h * Math.sin(a + s)}`;
  for (const d of [`M${x1} ${y1}Q${cx} ${cy} ${x2} ${y2}`, `M${tip(.5)}L${x2} ${y2}L${tip(-.45)}`])      // the line, then its head
    S('path', {d, fill: 'none', clean: true, stroke: colour, 'stroke-width': width, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, step);
}
/** A figure from facts.json, so no number is typed into a picture. */
function fact(key) {
  if (!(key in FACTS)) throw Error('facts.json has no "' + key + '"');
  return FACTS[key].value;
}
/** The number a range like "35 to 50" ends on. */
const top_ = key => Number(String(fact(key)).match(/\d+/g).at(-1));

// ---------------------------------------------------------------- showing a picture
/** Put a picture on the stage, with nothing showing yet. */
function build(name, shape) {
  finish();
  wide = shape === 'wide'; [W, H] = wide ? [1920, 1080] : [1080, 1350];
  stage.className = shape + ' blank';
  art.setAttribute('viewBox', `0 0 ${W} ${H}`);
  art.replaceChildren();
  stage.querySelectorAll('.t,.pen,h1,.foot,img').forEach(e => e.remove());
  made = []; focus = false;
  VISUALS[name]();
  if (stage.classList.contains('ending')) return;
  const foot = Object.assign(document.createElement('div'), {className: 'foot'});
  spell(foot, SHOW.foot); if (SHOW.mark) foot.insertAdjacentHTML('afterbegin', SHOW.mark);
  stage.append(foot); keep(foot);
}
const steps = () => Math.max(1, ...made.map(e => +e.dataset.step || 1));
/** How bright something is once step n is done. Handwriting and the last step bring everything back. */
const FADED = .45;
const level = (el, n) => !focus || !el.dataset.step || +el.dataset.step >= n || n === steps() || is_note(n) ? 1 : FADED;
const is_note = n => made.some(e => +e.dataset.step === n && (e.className === 'pen' || e.dataset.mark));
const step_of = el => +el.dataset.step || (split && focus ? 0 : 1);
/** Everything up to step n, at once. 0 is blank paper. */
function show(n) {
  finish();
  stage.classList.toggle('blank', n < (split && focus ? 0 : 1));
  for (const e of made) if (e.dataset.step) { e.classList.toggle('on', +e.dataset.step <= n); if (focus) e.style.opacity = level(e, n); }
}

let running = [];
/** Jump to the end of whatever is being drawn. True if something was. */
function finish() {
  const busy = running.some(a => a.playState !== 'finished');
  running.forEach(a => a.cancel()); running = [];
  return busy;
}
/** Show step n by drawing it: shapes are outlined then coloured in, words are written. pace: 1 is normal, 2 is twice as slow. */
function draw(n, pace = 1) {
  show(n);
  const parts = [];
  for (const el of made) {
    if (step_of(el) !== n) continue;
    if (focus && el.tagName === 'H1') { for (const w of el.children) parts.push([w, w.textContent.length * 9 + 12]); continue; }      // the first card must not wait for it
    if (el.dataset.draw) parts.push([el, 60 + 14 * Math.sqrt(el.getTotalLength())]);
    else for (const w of el.querySelectorAll('.w')) parts.push([w, w.textContent.length * (el.className === 'pen' ? 60 : 22) + 30]);
  }
  const total = parts.reduce((t, p) => t + (p[0].dataset.under ? 0 : p[1]), 0), most = n === 1 ? 5500 : n ? 2600 : 700, k = Math.min(1, most / total) * pace;
  let at = 0;
  for (const [el, ms] of parts) {
    const time = {delay: at, duration: Math.max(ms * k, (n ? 220 : 90) * pace), fill: 'backwards', easing: 'ease-in-out'};
    const go = (frames, t = time) => running.push(el.animate(frames, t));
    if (at) go([{visibility: 'hidden'}, {visibility: 'hidden'}], {duration: at});
    if (el.dataset.draw !== 'line' || el.getAttribute('stroke-dasharray')) {
      go([{clipPath: 'inset(-12px 100% -12px -12px)'}, {clipPath: 'inset(-12px -12px -12px -12px)'}]);
    } else {
      const L = Math.ceil(el.getTotalLength()) + 1, line = {strokeDasharray: `0 ${L}`}, full = {strokeDasharray: `${L} ${L}`};
      if (el.getAttribute('stroke')) go([{...line, fillOpacity: 0}, {...full, fillOpacity: 0, offset: .8}, {...full, fillOpacity: 1}]);
      else {
        const pencil = {stroke: C.steel, strokeWidth: '4px'};
        go([{...line, ...pencil, strokeOpacity: 1, fillOpacity: 0}, {...full, ...pencil, strokeOpacity: 1, fillOpacity: 0, offset: .6}, {...full, ...pencil, strokeOpacity: 0, fillOpacity: 1}]);
      }
    }
    if (!el.dataset.under) at += ms * k;
  }
  const quick = 350 * pace, back = n === steps() && !is_note(n), long = Math.max(at, quick) + (back ? quick : 0), part = Math.min(.45, quick / long);
  for (const el of made) {
    const from = level(el, n - 1), to = level(el, n), mid = back && +el.dataset.step < n && focus ? FADED : to;
    if (+el.dataset.step < n && (from !== to || mid !== to))
      running.push(el.animate([{opacity: from}, {opacity: mid, offset: part}, {opacity: mid, offset: 1 - part}, {opacity: to}], {duration: long}));
  }
}

/** Called by live.py: words that run off the picture, or over other words. */
function faults() {
  const out = [], m = 20;
  const boxes = [...document.querySelectorAll('.t,.pen,h1,.foot')].filter(e => e.textContent.trim() && getComputedStyle(e).visibility !== 'hidden')
    .map(e => { const r = document.createRange(); r.selectNodeContents(e); return [e.textContent.trim().slice(0, 40), [...r.getClientRects()].filter(b => b.width > 1)]; });
  for (const [name, rs] of boxes) if (rs.some(b => b.left < m || b.top < m || b.right > W - m || b.bottom > H - m)) out.push(`off the edge: "${name}"`);
  const hit = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 4 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 10;
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++)
    if (boxes[i][1].some(a => boxes[j][1].some(b => hit(a, b)))) out.push(`words overlap: "${boxes[i][0]}" and "${boxes[j][0]}"`);
  return out;
}
