// Diagrams that lay themselves out, for sessions written as plain text (docs/live.md). Each part is one step.
// A part is {name, more, step}: what is written, the smaller words under it, and when it is drawn.
const LAYOUTS = {};
let as_cover = false, cover_words = '';                                // live.py asks for a picture's cover in place of the picture
let walls = [];                                      // places handwriting must keep off, though its arrow may cross them
const plain = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
/** A session's picture: the headline, its diagram in the space that is left, then the handwriting: along the bottom, or beside what it points at. */
function board({headline, kind, axes, parts, notes, strikes = [], image}) {
  if (as_cover) return cover(headline, parts);
  focus = true; walls = [];
  title(headline);
  if (parts.some(p => p.tone)) parts.forEach(p => { p.plain = !p.tone; });
  const h1 = stage.querySelector('h1'), x = 72, w = W - 144, top = h1.offsetTop + h1.offsetHeight + 40;
  let bottom = H - 96;
  const loose = notes.filter(n => n.to == null), aimed = notes.filter(n => n.to != null);
  for (const n of loose.reverse()) {
    const el = pen(n.key, x + 20, 0, w - 40, n.step, -1, NOTE);
    bottom -= el.offsetHeight + 14;
    el.style.top = bottom + 'px';
  }
  const floor = bottom;
  for (const n of aimed) n.el = pen(n.key, 0, 0, 0, n.step, -2, NOTE + 'width:max-content;max-width:640px;');
  const room = aimed.length ? Math.max(...aimed.map(n => n.el.offsetHeight)) + 110 : 0, rows = !wide && ['steps', 'compare'].includes(kind);
  if (!rows && !['graph', 'loop', 'code', 'photo'].includes(kind)) bottom -= room;            // those have room inside, and rows make it under the card
  LAYOUTS[kind]({x, y: top, w, h: bottom - top - (loose.length ? 26 : 0), room, under: rows ? aimed.map(n => n.to) : []}, parts, kind === 'photo' ? IMAGES[image] : axes);
  strikes.forEach(s => strike(parts[s.to].spot, s.step, kind === 'code'));
  if (kind === 'photo') parts.forEach(p => {
    p.el = T(0, 0, 0, plain(p.name), '', p.step, NOTE + 'transform:rotate(-2deg);width:max-content;'); p.el.className = 'pen';
    beside(p, p.spot, parts, top, floor);
  });
  aimed.forEach(n => beside(n, parts[n.to].spot, parts, top, floor));
}
/** Something crossed out in red: one line through code, a big cross over anything else. */
function strike({x, y, w, h}, step, line) {
  const all = line ? [[x - 14, y + h * .56, x + w + 14, y + h * .44]] : [[x + w * .1, y + h * .12, x + w * .9, y + h * .88], [x + w * .9, y + h * .12, x + w * .1, y + h * .88]];
  for (const [a, b, c, d] of all) for (const [stroke, width] of line ? [[C.red, 9]] : [[C.ice, 30], [C.red, 16]])
    S('path', {d: `M${a} ${b}L${c} ${d}`, stroke, 'stroke-width': width, 'stroke-linecap': 'round', under: stroke === C.ice}, step).dataset.mark = 1;
}
const NOTE = 'font-size:58px;';
/** Handwriting in the nearest clear space to a part, with an arrow to it. Each layout leaves the part's place in part.spot. */
function beside(note, spot, parts, top, floor) {
  const el = note.el;
  const s = stage.getBoundingClientRect(), k = s.width / W, dots = [], full = [...walls, ...parts.map(p => p.spot).filter(b => b.w > 1)];
  for (const t of made) {
    if (t.className === 'pen' && !t.style.left.replace('0px', '')) continue;      // not placed yet
    if (t.dataset.draw) for (let i = 0, L = t.getTotalLength(); i < L; i += 20) { const p = t.getPointAtLength(i); dots.push([p.x, p.y]); }
    else for (const e of t.querySelectorAll('.w')) { const r = e.getBoundingClientRect(); full.push({x: (r.left - s.left) / k, y: (r.top - s.top) / k, w: r.width / k, h: r.height / k}); }
  }
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), into = (b, x, y, m) => x > b.x - m && x < b.x + b.w + m && y > b.y - m && y < b.y + b.h + m;
  let best = null;
  for (const [most, least, gap, size] of [[640, 85, 16, 58], [360, 85, 16, 58], [250, 85, 16, 58], [250, 50, 9, 50], [200, 45, 7, 44]]) {      // on fewer, longer lines if there is room, and smaller if there is not
    if (best) break;
    el.style.maxWidth = most + 'px'; el.style.fontSize = size + 'px';
    const w = el.offsetWidth, h = el.offsetHeight;
    for (let y = top; y <= floor - h; y += 20) for (let x = 72; x <= W - 72 - w; x += 20) {
      const box = {x, y, w, h};
      if (full.some(b => x < b.x + b.w + gap && x + w > b.x - gap && y < b.y + b.h + gap && y + h > b.y - gap) || dots.some(d => into(box, ...d, gap))) continue;
      const cx = spot.x + spot.w / 2, cy = spot.y + spot.h / 2, level = cy > y && cy < y + h;      // level with it: the arrow leaves from the side
      const from = [level ? clamp(cx, x, x + w) : clamp(cx, x + w * .2, x + w * .8), clamp(cy, y, y + h)];
      const to = [clamp(from[0], spot.x, spot.x + spot.w), clamp(from[1], spot.y, spot.y + spot.h)], far = Math.hypot(to[0] - from[0], to[1] - from[1]);
      if (far < least) continue;
      let cost = far + .5 * Math.hypot(x + w / 2 - spot.x - spot.w / 2, y + h / 2 - spot.y - spot.h / 2);
      for (let t = .1; t < .85; t += .1) { const p = [from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t]; if (full.some(b => b !== spot && !b.open && into(b, ...p, 4))) cost = Infinity; }
      if (cost < (best?.cost ?? Infinity)) best = {cost, x, y, from, to, far};
    }
  }
  if (!best) throw Error(`no clear way for "${el.textContent}" to point there. Point it at another line, or leave out the "->"`);
  el.style.left = best.x + 'px'; el.style.top = best.y + 'px';
  const at = d => [0, 1].map(i => best.from[i] + (best.to[i] - best.from[i]) * d / best.far);
  const line = [...at(10), ...at(best.far - 14), Math.min(24, best.far / 6), note.step];
  if (walls.length) arrow(...line, C.ice, 15);        // so it shows on a photo
  arrow(...line);
}
const under = size => Math.max(24, size * .56);
/** The biggest size, up to most, at which a part's words fit in a box. */
function fit_in(w, h, part, most) {
  for (let size = most; size > 24; size -= 4) {
    const all = [T(0, 0, w, part.name, 'sign', 0, `font-size:${size}px;text-wrap:balance`)];
    if (part.more) all.push(T(0, 0, w, part.more, '', 0, `font-size:${under(size)}px;text-wrap:balance`));
    const tall = all.reduce((t, e) => t + e.offsetHeight + 8, -8), ok = tall <= h && all.every(e => e.scrollWidth <= w + 1);
    all.forEach(e => { e.remove(); made.pop(); });
    if (ok) return size;
  }
  return 24;
}
/** Words in a box, centred. */
function words_in(x, y, w, h, part, step, colour, align = 'center', size = fit_in(w, h, part, 60)) {
  const css = `text-align:${align};color:${colour};text-wrap:balance;`;
  const a = T(x, y, w, part.name, 'sign', step, css + `font-size:${size}px`), b = part.more ? T(x, y, w, part.more, '', step, css + `font-size:${under(size)}px`) : null;
  const at = y + (h - a.offsetHeight - (b ? b.offsetHeight + 8 : 0)) / 2;
  a.style.top = at + 'px';
  if (b) b.style.top = at + a.offsetHeight + 8 + 'px';
}
const INKS = () => [[C.ink, C.snow], [C.lamp, C['on-lamp']], [C.snow, C.ink], [C.steel, C.snow]];
/** The colours of a part: what @good and @bad say, plain if only the others say, or by its place in the row. */
const paint = (p, i) => p.tone === 'good' ? [C.lamp, C['on-lamp']] : p.tone === 'bad' ? [C.red, C.snow] : INKS()[p.plain ? 0 : i % 4];
/** Where the icon and the words go in a card: icon on top if it is deep, at the side if it is not. */
function inside(w, h, part) {
  const pad = 14 + Math.min(w, h) * .05;
  if (!part.icon) return {x: pad, y: pad, w: w - 2 * pad, h: h - 2 * pad};
  const deep = h > 280 || w < h * 1.3, s = deep ? Math.min(h * .42, w * .5) : Math.min(h - 2 * pad, w * .26);
  return deep ? {s, ix: (w - s) / 2, iy: pad, x: pad, y: pad + s + 10, w: w - 2 * pad, h: h - 2 * pad - s - 10}
              : {s, ix: pad, iy: (h - s) / 2, x: pad + s + 14, y: pad, w: w - 2 * pad - s - 14, h: h - 2 * pad};
}
/** One size for the words of every card in a picture. w can be a list. */
const alike = (parts, w, h) => Math.min(...parts.map((p, i) => { const b = inside(w[i] ?? w, h, p); return fit_in(b.w * .92, b.h, p, 128); }));
function card(x, y, w, h, part, i, size) {
  const [fill, ink] = paint(part, i), b = inside(w, h, part);
  part.spot = {x, y, w, h};
  S('rect', {x, y, width: w, height: h, rx: 16, fill}, part.step);
  if (part.icon) icon(part.icon, x + b.ix, y + b.iy, b.s, ink, part.step);
  words_in(x + b.x, y + b.y, b.w, b.h, part, part.step, ink, 'center', size);
}
/** A printed arrow. The handwritten one is arrow(). */
function link(x1, y1, x2, y2, step) {
  const a = Math.atan2(y2 - y1, x2 - x1), tip = s => `${x2 - 26 * Math.cos(a + s)} ${y2 - 26 * Math.sin(a + s)}`;
  for (const d of [`M${x1} ${y1}L${x2} ${y2}`, `M${tip(.55)}L${x2} ${y2}L${tip(-.55)}`])
    S('path', {d, clean: true, stroke: C.steel, 'stroke-width': 8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, step);
}

const row = (b, parts, gap, most, join) => {
  const n = parts.length, across = wide, size = ((across ? b.w : b.h) - gap * (n - 1) - b.under.length * b.room) / n, deep = Math.min(across ? b.h : b.w, across ? most : 1e9);
  const off = across ? (b.h - deep) / 2 : 0, words = alike(parts, across ? size : b.w, across ? deep : size);
  parts.forEach((p, i) => {
    const at = i * (size + gap) + b.under.filter(k => k < i).length * b.room, from = at - gap - (b.under.includes(i - 1) ? b.room : 0);
    if (join && i) across ? link(b.x + at - gap + 10, b.y + b.h / 2, b.x + at - 10, b.y + b.h / 2, p.step) : link(b.x + b.w / 2, b.y + from + 8, b.x + b.w / 2, b.y + at - 8, p.step);
    across ? card(b.x + at, b.y + off, size, deep, p, join ? 0 : i, words) : card(b.x, b.y + at, b.w, size, p, join ? 0 : i, words);
  });
};
LAYOUTS.steps = (b, parts) => row(b, parts, wide ? 84 : 64, 440, true);
LAYOUTS.compare = (b, parts) => row(b, parts, 36, 620, false);
LAYOUTS.list = (b, parts) => {
  const h = Math.min(b.h / parts.length, 170), y0 = b.y + (b.h - h * parts.length) / 2;
  const size = Math.min(...parts.map(p => fit_in(b.w - 120, h - 16, p, 88)));
  parts.forEach((p, i) => {
    const y = y0 + i * h, [fill, ink] = paint(p, 1);
    p.spot = {x: b.x, y: y + 8, w: b.w, h: h - 16};
    S('circle', {cx: b.x + 44, cy: y + h / 2, r: 40, fill}, p.step);
    if (p.icon) icon(p.icon, b.x + 18, y + h / 2 - 26, 52, ink, p.step);
    else T(b.x, y + h / 2 - 27, 88, String(i + 1), 'sign', p.step, `text-align:center;font-size:52px;color:${ink}`);
    words_in(b.x + 120, y + 8, b.w - 120, h - 16, p, p.step, C.ink, 'left', size);
  });
};
LAYOUTS.loop = (b, parts) => {
  const n = parts.length, few = n < 5, cw = wide ? (few ? 480 : 400) : few ? 380 : 330, ch = wide ? (few ? 200 : 150) : few ? 230 : 180, size = alike(parts, cw, ch), cx = b.x + b.w / 2, cy = b.y + b.h / 2;
  const at = parts.map((_, i) => { const a = -Math.PI / 2 + i * 2 * Math.PI / n;
    return [cx + Math.cos(a) * Math.min((b.w - cw) / 2, 620), cy + Math.sin(a) * (b.h - ch) / 2]; });
  const edge = ([x, y], [tx, ty]) => {              // where the line from one card's middle to another's leaves the card
    const dx = tx - x, dy = ty - y, k = Math.min((cw / 2 + 16) / Math.abs(dx || 1e-9), (ch / 2 + 16) / Math.abs(dy || 1e-9));
    return [x + dx * k, y + dy * k];
  };
  const join = (i, j, step) => {
    const side = n === 2 ? (i ? 60 : -60) : 0, p = [at[i][0] + side, at[i][1]], q = [at[j][0] + side, at[j][1]];
    link(...edge(p, q), ...edge(q, p), step);
  };
  parts.forEach((p, i) => { if (i) join(i - 1, i, p.step); card(at[i][0] - cw / 2, at[i][1] - ch / 2, cw, ch, p, i ? 0 : 1, size); });
  join(n - 1, 0, parts.at(-1).step);
};
LAYOUTS.stack = (b, parts) => {                      // the first is at the bottom, and each one up is narrower
  const n = parts.length, gap = 12, h = Math.min((b.h - gap * (n - 1)) / n, 190), full = Math.min(b.w, 1300), y0 = b.y + b.h - (b.h - h * n - gap * (n - 1)) / 2;
  const ws = parts.map((_, i) => full * (1 - .5 * i / Math.max(1, n - 1))), size = alike(parts, ws, h);
  parts.forEach((p, i) => card(b.x + (b.w - ws[i]) / 2, y0 - (i + 1) * h - i * gap, ws[i], h, p, i, size));
};
LAYOUTS.bars = (b, parts) => {
  const n = parts.length, h = Math.min(b.h / n, 190), y0 = b.y + (b.h - h * n) / 2, value = p => parseFloat(p.more.replace(/[^\d.]/g, ''));
  const most = Math.max(...parts.map(value)), full = b.w - 230;
  parts.forEach((p, i) => {
    const y = y0 + i * h, len = Math.max(8, full * value(p) / most);
    p.spot = {x: b.x, y, w: len, h: h - 20};
    T(b.x, y, b.w, p.name, 'sign', p.step, 'font-size:46px');
    S('rect', {x: b.x, y: y + 54, width: len, height: Math.min(h - 84, 70), rx: 5, fill: p.tone || p.plain ? paint(p)[0] : i ? C.steel : C.lamp, draw: 'wipe'}, p.step);
    T(b.x + len + 24, y + 54 + Math.min(h - 84, 70) / 2 - 32, 210, p.more, 'sign', p.step, 'font-size:62px');
  });
};
const axes_ = (b, [across, up]) => {
  const x = b.x + 70, y = b.y + b.h - 64;
  S('path', {d: `M${x} ${b.y}V${y}H${b.x + b.w}`, stroke: C.ink, 'stroke-width': 8, 'stroke-linecap': 'round'});
  T(x, y + 16, b.x + b.w - x, across + ' →', 'sign', 0, 'text-align:right;font-size:40px');
  T(b.x + 34 - b.h / 2, b.y + b.h / 2 - 18, b.h, up + ' →', 'sign', 0, 'text-align:right;font-size:40px;transform:rotate(-90deg)');
  return {x: x + 14, y: b.y + 10, w: b.x + b.w - x - 14, h: y - b.y - 24};
};
const CURVES = {                                     // how high the line is (0 to 1) at each point along (0 to 1)
  up: t => .08 + .84 * t, down: t => .92 - .84 * t, flat: () => .5, 'speeds up': t => .06 + .86 * t ** 3, 'levels off': t => .06 + .86 * (1 - (1 - t) ** 3),
  hump: t => .1 + .8 * Math.sin(Math.PI * t), dip: t => .9 - .8 * Math.sin(Math.PI * t), wave: t => .5 + .3 * Math.sin(4 * Math.PI * t), 'rising wave': t => .1 + .7 * t + .13 * Math.sin(6 * Math.PI * t)};
LAYOUTS.graph = (b, parts, axes) => {
  const g = axes_(b, axes), end = wide ? 330 : 250, len = g.w - end, used = [];
  parts.forEach((p, i) => {
    const f = CURVES[p.more], at = t => `${(g.x + t * len).toFixed(1)} ${(g.y + g.h * (1 - f(t))).toFixed(1)}`, colour = p.tone || p.plain ? paint(p, 0)[0] : [C.red, C.ink, C.steel, C.lamp][i % 4];
    const line = (stroke, w, under) => S('path', {under, d: 'M' + Array.from({length: 61}, (_, k) => at(k / 60)).join('L'), clean: true, stroke, 'stroke-width': w, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, p.step);
    if (p.tone === 'good') line(C.ink, 21, true);                 // amber alone is too faint on paper
    line(colour, p.tone ? 13 : 11);
    p.spot = {x: g.x + .8 * len, y: g.y + g.h * (1 - f(.8)), w: 1, h: 1};
    const el = T(g.x + len + 24, 0, end - 24, p.name, 'sign', p.step, `font-size:${wide ? 54 : 42}px;color:${colour === C.lamp ? C.ink : colour}`), tall = el.offsetHeight;
    let y = Math.max(g.y, Math.min(g.y + g.h - tall, g.y + g.h * (1 - f(1)) - tall / 2));
    for (const [a, z] of used.sort((p, q) => p[0] - q[0])) if (y < z + 8 && y + tall > a - 8) y = z + 10;      // under a label already there
    el.style.top = y + 'px'; used.push([y, y + tall]);
  });
};
LAYOUTS.grid = (b, parts, axes) => {                 // top left, top right, bottom left, bottom right
  const g = axes_(b, axes), w = (g.w - 16) / 2, h = (g.h - 16) / 2, size = alike(parts, w, h);
  parts.forEach((p, i) => card(g.x + (i % 2) * (w + 16), g.y + (i > 1) * (h + 16), w, h, p, i, size));
};
LAYOUTS.venn = (b, parts) => {                       // the last part goes where the circles meet
  const n = parts.length - 1, cx = b.x + b.w / 2, cy = b.y + b.h / 2, two = n === 2;
  const r = two ? Math.min(b.h / 2, b.w / 3.3) : Math.min(b.h / 3.5, b.w / 3.5), d = two ? r * .65 : r * .72;
  const at = two ? [[-d, 0], [d, 0]] : [[0, -d * 1.02], [-d, d * .73], [d, d * .73]], mid = parts[n];
  parts.slice(0, n).forEach((p, i) => {
    const [x, y] = [cx + at[i][0], cy + at[i][1]], out = two ? .42 : .38;
    p.spot = {x: x - r, y: y - r, w: 2 * r, h: 2 * r};
    S('circle', {cx: x, cy: y, r, fill: [C.lamp, C.steel, C.red][i], 'fill-opacity': .45, stroke: C.ink, 'stroke-width': 6}, p.step);
    const w = r * (two ? .85 : .95), h = r * (two ? .9 : .55), tx = x + at[i][0] * out / (two ? .65 : .72) * 1.05, ty = y + at[i][1] * out / (two ? 1 : .72) * 1.05;
    words_in(tx - w / 2, ty - h / 2, w, h, p, p.step, C.ink);
  });
  const w = r * (two ? .62 : .62), h = r * (two ? .8 : .44);
  mid.spot = {x: cx - w / 2, y: cy - h / 2, w, h};
  words_in(cx - w / 2, cy - h / 2, w, h, mid, mid.step, C.ink);
};
/** The last thing in a video: a few words on the dark, and whose video it is. */
function ending(words) {
  stage.classList.add('ending');
  const w = W - 2 * 130, el = T(130, 0, w, words, 'last', 1), logo = SHOW.brand ? T(130, 0, w, SHOW.brand, 'name', 1) : null;
  logo?.insertAdjacentHTML('afterbegin', SHOW.mark);
  const gap = logo ? 90 : 0, top = (H - el.offsetHeight - gap - (logo?.offsetHeight ?? 0)) / 2;
  el.style.top = top + 'px';
  if (logo) logo.style.top = top + el.offsetHeight + gap + 'px';
}
/** Lines of code, typed one at a time. */
LAYOUTS.code = (b, parts) => {
  const mono = "font-family:'JetBrains Mono',Consolas,Menlo,'DejaVu Sans Mono',monospace;font-weight:400;white-space:nowrap;width:max-content;line-height:1.3;", n = parts.length;
  const indent = p => p.name.match(/^ */)[0].length, probe = T(0, 0, 0, 'M'.repeat(50), '', 0, mono + 'font-size:100px'), ch = probe.offsetWidth / 5000;
  probe.remove(); made.pop();
  const longest = Math.max(...parts.map(p => p.name.length)), room = (b.w - 88) * (b.room && wide ? .66 : 1);
  const size = Math.max(26, Math.min(58, room / longest / ch, (b.h - 64) / n / 1.5)), h = size * 1.5, tall = Math.min(b.h, h * n + 64 + b.room), y0 = b.y + (b.h - tall) / 2;
  S('rect', {x: b.x, y: y0, width: b.w, height: tall, rx: 16, fill: C.snow, stroke: C.frost, 'stroke-width': 4});
  parts.forEach((p, i) => {
    const x = b.x + 44 + indent(p) * ch * size, y = y0 + 32 + i * h, w = p.name.trim().length * ch * size;
    if (p.tone) S('rect', {x: x - 10, y: y + h * .06, width: w + 20, height: h * .88, rx: 8, fill: p.tone === 'good' ? C.lamp : C.red, 'fill-opacity': .28, draw: 'wipe'}, p.step);
    T(x, y + h * .07, 0, plain(p.name), '', p.step, mono + `font-size:${size}px`);
    p.spot = {x, y, w, h};
  });
};
/** A picture from a file, with rings drawn round things in it. The words for each ring are handwriting beside it. */
LAYOUTS.photo = (b, parts, image) => {
  const k = Math.min(b.w * (wide ? .66 : 1) / image.w, b.h * (wide ? 1 : .62) / image.h), w = image.w * k, h = image.h * k, y = wide ? b.y + (b.h - h) / 2 : b.y;
  const img = Object.assign(document.createElement('img'), {src: image.src});
  img.style.cssText = `position:absolute;left:${b.x}px;top:${y}px;width:${w}px;height:${h}px;border-radius:14px;outline:4px solid ${C.frost}`;
  stage.prepend(img); keep(img);
  walls.push({x: b.x, y, w, h, open: true});
  parts.forEach(p => {
    const [px, py, pw = 12, ph = pw * w / h] = p.more.split(/\s+/).map(Number), rx = pw / 200 * w, ry = ph / 200 * h, cx = b.x + px / 100 * w + (p.more.split(/\s+/).length > 2 ? rx : 0), cy = y + py / 100 * h + (p.more.split(/\s+/).length > 2 ? ry : 0);
    for (const [stroke, width] of [[C.ice, 17], [p.tone === 'good' ? C.lamp : C.red, 9]]) S('ellipse', {cx, cy, rx: rx + 12, ry: ry + 12, stroke, 'stroke-width': width, under: stroke === C.ice}, p.step);
    p.spot = {x: cx - rx - 12, y: cy - ry - 12, w: 2 * rx + 24, h: 2 * ry + 24};
  });
};
/** A cover: the headline as big as it goes, what the picture is made of, and whose it is. */
function cover(headline, parts) {
  stage.classList.add('ending');
  const x = 90, w = W - 180, tiles = parts.filter(p => p.icon).slice(0, 4), side = wide ? 230 : 200, low = SHOW.brand ? 150 : 70;
  const free = H - 90 - low - (tiles.length ? side + 60 : 0);
  let el, size = wide ? 240 : 190;
  do { if (el) { el.remove(); made.pop(); } el = T(x, 80, w, plain(cover_words || headline), 'last', 1, `font-size:${size}px`); size -= 6; } while (size > 60 && (el.offsetHeight > free || el.scrollWidth > w + 1));
  el.style.top = 80 + (free - el.offsetHeight) / 2 + 'px';
  tiles.forEach((p, i) => {
    const [fill, ink] = p.tone === 'bad' ? [C.red, '#fff'] : p.tone === 'good' || !parts.some(q => q.tone) && !i ? [C.lamp, C['on-lamp']] : [C.steel, '#fff'], left = x + i * (side + 30), top = H - low - side - 20;
    S('rect', {x: left, y: top, width: side, height: side, rx: 20, fill}, 1);
    icon(p.icon, left + side * .17, top + side * .17, side * .66, ink, 1);
  });
  if (SHOW.brand) T(x, H - 128, w, SHOW.brand, 'name', 1, 'font-size:52px').insertAdjacentHTML('afterbegin', SHOW.mark);
}
