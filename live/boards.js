// Diagrams that lay themselves out, for sessions written as plain text (docs/live.md). Each part is one step.
// A part is {name, more, step}: what is written, the smaller words under it, and when it is drawn.
const LAYOUTS = {};
/** A session's picture: the headline, its diagram in the space that is left, then the handwriting along the bottom. */
function board({headline, kind, axes, parts, notes}) {
  title(headline);
  const h1 = stage.querySelector('h1'), x = 72, w = W - 144, top = h1.offsetTop + h1.offsetHeight + 40;
  let bottom = H - 96;
  for (const n of [...notes].reverse()) {
    const el = pen(n.key, x + 20, 0, w - 40, n.step, -1);
    bottom -= el.offsetHeight + 14;
    el.style.top = bottom + 'px';
  }
  LAYOUTS[kind]({x, y: top, w, h: bottom - top - (notes.length ? 26 : 0)}, parts, axes);
}
/** Words in a box, centred, made smaller until they fit. */
function words_in(x, y, w, h, part, step, colour, align = 'center') {
  let size = 60, a, b;
  do {
    [a, b].forEach(e => { if (e) { e.remove(); made.splice(made.indexOf(e), 1); } });
    const css = `text-align:${align};color:${colour};text-wrap:balance;`;
    a = T(x, y, w, part.name, 'sign', step, css + `font-size:${size}px`);
    b = part.more ? T(x, y, w, part.more, '', step, css + `font-size:${Math.max(24, size * .6)}px`) : null;
    size -= 4;
  } while (size > 24 && (a.offsetHeight + (b ? b.offsetHeight + 8 : 0) > h || a.scrollWidth > w + 1 || (b && b.scrollWidth > w + 1)));
  const at = y + (h - a.offsetHeight - (b ? b.offsetHeight + 8 : 0)) / 2;
  a.style.top = at + 'px';
  if (b) b.style.top = at + a.offsetHeight + 8 + 'px';
}
const INKS = () => [[C.ink, C.snow], [C.lamp, C.ink], [C.snow, C.ink], [C.steel, C.snow]];
function card(x, y, w, h, part, i) {
  const [fill, ink] = INKS()[i % 4];
  S('rect', {x, y, width: w, height: h, rx: 16, fill}, part.step);
  words_in(x + 22, y + 14, w - 44, h - 28, part, part.step, ink);
}
/** A printed arrow. The handwritten one is arrow(). */
function link(x1, y1, x2, y2, step) {
  const a = Math.atan2(y2 - y1, x2 - x1), tip = s => `${x2 - 26 * Math.cos(a + s)} ${y2 - 26 * Math.sin(a + s)}`;
  for (const d of [`M${x1} ${y1}L${x2} ${y2}`, `M${tip(.55)}L${x2} ${y2}L${tip(-.55)}`])
    S('path', {d, clean: true, stroke: C.red, 'stroke-width': 8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, step);
}

const row = (b, parts, gap, most, join) => {
  const n = parts.length, across = wide, size = ((across ? b.w : b.h) - gap * (n - 1)) / n, deep = Math.min(across ? b.h : b.w, across ? most : 1e9);
  const off = across ? (b.h - deep) / 2 : 0;
  parts.forEach((p, i) => {
    const at = i * (size + gap);
    if (join && i) across ? link(b.x + at - gap + 10, b.y + b.h / 2, b.x + at - 10, b.y + b.h / 2, p.step) : link(b.x + b.w / 2, b.y + at - gap + 8, b.x + b.w / 2, b.y + at - 8, p.step);
    across ? card(b.x + at, b.y + off, size, deep, p, join ? 0 : i) : card(b.x, b.y + at, b.w, size, p, join ? 0 : i);
  });
};
LAYOUTS.steps = (b, parts) => row(b, parts, wide ? 84 : 64, 360, true);
LAYOUTS.compare = (b, parts) => row(b, parts, 36, 560, false);
LAYOUTS.list = (b, parts) => {
  const h = Math.min(b.h / parts.length, 170), y0 = b.y + (b.h - h * parts.length) / 2;
  parts.forEach((p, i) => {
    const y = y0 + i * h;
    S('circle', {cx: b.x + 40, cy: y + h / 2, r: 34, fill: C.lamp}, p.step);
    T(b.x, y + h / 2 - 25, 80, String(i + 1), 'sign', p.step, 'text-align:center;font-size:48px');
    words_in(b.x + 110, y + 6, b.w - 110, h - 12, p, p.step, C.ink, 'left');
  });
};
LAYOUTS.loop = (b, parts) => {
  const n = parts.length, cw = wide ? 400 : 330, ch = wide ? 150 : 180, cx = b.x + b.w / 2, cy = b.y + b.h / 2;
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
  parts.forEach((p, i) => { if (i) join(i - 1, i, p.step); card(at[i][0] - cw / 2, at[i][1] - ch / 2, cw, ch, p, i ? 0 : 1); });
  join(n - 1, 0, parts.at(-1).step);
};
LAYOUTS.stack = (b, parts) => {                      // the first is at the bottom, and each one up is narrower
  const n = parts.length, gap = 12, h = Math.min((b.h - gap * (n - 1)) / n, 190), full = Math.min(b.w, 1300), y0 = b.y + b.h - (b.h - h * n - gap * (n - 1)) / 2;
  parts.forEach((p, i) => { const w = full * (1 - .5 * i / Math.max(1, n - 1)); card(b.x + (b.w - w) / 2, y0 - (i + 1) * h - i * gap, w, h, p, i); });
};
LAYOUTS.bars = (b, parts) => {
  const n = parts.length, h = Math.min(b.h / n, 190), y0 = b.y + (b.h - h * n) / 2, value = p => parseFloat(p.more.replace(/[^\d.]/g, ''));
  const most = Math.max(...parts.map(value)), full = b.w - 230;
  parts.forEach((p, i) => {
    const y = y0 + i * h, len = Math.max(8, full * value(p) / most);
    T(b.x, y, b.w, p.name, 'sign', p.step, 'font-size:46px');
    S('rect', {x: b.x, y: y + 54, width: len, height: Math.min(h - 84, 70), rx: 5, fill: i ? C.steel : C.lamp, draw: 'wipe'}, p.step);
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
  const g = axes_(b, axes), end = 250, len = g.w - end, used = [];
  parts.forEach((p, i) => {
    const f = CURVES[p.more], at = t => `${(g.x + t * len).toFixed(1)} ${(g.y + g.h * (1 - f(t))).toFixed(1)}`, colour = [C.red, C.ink, C.steel, C.lamp][i % 4];
    S('path', {d: 'M' + Array.from({length: 61}, (_, k) => at(k / 60)).join('L'), clean: true, stroke: colour, 'stroke-width': 11, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, p.step);
    const el = T(g.x + len + 24, 0, end - 24, p.name, 'sign', p.step, `font-size:42px;color:${i % 4 === 3 ? C.ink : colour}`), tall = el.offsetHeight;
    let y = Math.max(g.y, Math.min(g.y + g.h - tall, g.y + g.h * (1 - f(1)) - tall / 2));
    for (const [a, z] of used.sort((p, q) => p[0] - q[0])) if (y < z + 8 && y + tall > a - 8) y = z + 10;      // under a label already there
    el.style.top = y + 'px'; used.push([y, y + tall]);
  });
};
LAYOUTS.grid = (b, parts, axes) => {                 // top left, top right, bottom left, bottom right
  const g = axes_(b, axes), w = (g.w - 16) / 2, h = (g.h - 16) / 2;
  parts.forEach((p, i) => card(g.x + (i % 2) * (w + 16), g.y + (i > 1) * (h + 16), w, h, p, i));
};
LAYOUTS.venn = (b, parts) => {                       // the last part goes where the circles meet
  const n = parts.length - 1, cx = b.x + b.w / 2, cy = b.y + b.h / 2, two = n === 2;
  const r = two ? Math.min(b.h / 2, b.w / 3.3) : Math.min(b.h / 3.5, b.w / 3.5), d = two ? r * .65 : r * .72;
  const at = two ? [[-d, 0], [d, 0]] : [[0, -d * 1.02], [-d, d * .73], [d, d * .73]], mid = parts[n];
  parts.slice(0, n).forEach((p, i) => {
    const [x, y] = [cx + at[i][0], cy + at[i][1]], out = two ? .42 : .38;
    S('circle', {cx: x, cy: y, r, fill: [C.lamp, C.steel, C.red][i], 'fill-opacity': .45, stroke: C.ink, 'stroke-width': 6}, p.step);
    const w = r * (two ? .85 : .95), h = r * (two ? .9 : .55), tx = x + at[i][0] * out / (two ? .65 : .72) * 1.05, ty = y + at[i][1] * out / (two ? 1 : .72) * 1.05;
    words_in(tx - w / 2, ty - h / 2, w, h, p, p.step, C.ink);
  });
  const w = r * (two ? .62 : .62), h = r * (two ? .8 : .44);
  words_in(cx - w / 2, cy - h / 2, w, h, mid, mid.step, C.ink);
};
