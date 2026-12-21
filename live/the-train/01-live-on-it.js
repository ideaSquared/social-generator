// Snowfield, then one carriage cut open, with its neighbours running off both edges.
title(`You never drive the train. You live on it.`);
S('path', {d: `M0 ${H*.42}Q${W*.2} ${H*.34} ${W*.42} ${H*.41}T${W} ${H*.36}V${H}H0Z`, fill: C.snow});
const cw = wide ? 1160 : 800, ch = wide ? 420 : 440, cx = (W - cw) / 2, cy = wide ? 430 : 560, gap = 46;
const lit = (x, y, w, h) => S('rect', {x, y, width: w, height: h, rx: 6, fill: C.lamp});
function shell(x) {
  S('rect', {x, y: cy, width: cw, height: ch, rx: 26, fill: C.ink});
  S('rect', {x: x + 30, y: cy - 16, width: cw - 60, height: 18, fill: C.snow});
  for (const f of [.13, .23, .77, .87]) {
    S('circle', {cx: x + cw * f, cy: cy + ch + 26, r: 38, fill: C.ink});
    S('circle', {cx: x + cw * f, cy: cy + ch + 26, r: 14, fill: C.steel});
  }
}
S('rect', {x: 0, y: cy + ch + 64, width: W, height: 10, fill: C.steel});
for (const side of [-1, 1]) {
  const x = cx + side * (cw + gap);
  shell(x);
  for (let r = 0; r < 2; r++) for (let i = 0; i < 9; i++) lit(x + 50 + i * (cw - 90) / 9, cy + 60 + r * (ch / 2 - 10), 70, 100);
  S('rect', {x: side < 0 ? cx - gap : cx + cw, y: cy + 90, width: gap, height: ch - 130, fill: C.steel});
}
shell(cx);
// Inside: two decks of rooms. Each is a bunk, a table or a stove, and most have somebody in.
const cols = wide ? 5 : 4, rw = (cw - 60 - (cols - 1) * 12) / cols, rh = (ch - 72) / 2;
const person = (x, y, c = C.ink) => { S('circle', {cx: x, cy: y - 74, r: 17, fill: c}); S('path', {d: `M${x-22} ${y}V${y-34}a22 20 0 0 1 44 0V${y}Z`, fill: c}); };
for (let r = 0; r < 2; r++) for (let c = 0; c < cols; c++) {
  const x = cx + 30 + c * (rw + 12), y = cy + 30 + r * (rh + 12), b = y + rh, mine = r === 0 && c === 1;
  S('rect', {x, y, width: rw, height: rh, rx: 4, fill: mine ? '#ffd27a' : C.lamp, opacity: mine ? 1 : .82});
  S('path', {d: `M${x + rw/2} ${y}v26m-16 0h32l-8 -14h-16z`, stroke: C.ink, 'stroke-width': 4, fill: C.ink});
  const kind = (r * 3 + c) % 3;
  if (mine || kind === 0) {
    S('path', {d: `M${x+16} ${b}V${b-120}M${x+rw*.62} ${b}V${b-120}M${x+16} ${b-30}H${x+rw*.62}M${x+16} ${b-92}H${x+rw*.62}`, stroke: C.ink, 'stroke-width': 7, fill: 'none'});
    S('rect', {x: x + 20, y: b - 108, width: 34, height: 14, rx: 6, fill: C.snow});
    if (mine) person(x + rw * .8, b, C.biro);
  } else if (kind === 1) {
    S('path', {d: `M${x+rw*.28} ${b-46}h${rw*.44}M${x+rw/2} ${b-46}V${b}`, stroke: C.ink, 'stroke-width': 8});
    person(x + rw * .18, b); person(x + rw * .82, b);
  } else {
    S('path', {d: `M${x+24} ${b}v-62h56v62zM${x+46} ${b-62}V${y}`, stroke: C.ink, 'stroke-width': 8, fill: C.ink});
    person(x + rw * .7, b);
  }
}
T(72, wide ? 942 : 1120, 936, `It hasn’t stopped in ${fact('years')} years.`, 'sign', 0, `font-size:${wide ? 50 : 60}px`);
const mx = cx + 30 + 1.8 * rw + 12;
if (wide) {
  pen('live.you', 860, 290, 520, 2); arrow(850, 325, mx + 6, cy + 66, 50, 2);
  pen('live.engine', 1390, 262, 420, 3, 2); arrow(1640, 365, 1850, 405, -30, 3);
} else {
  pen('live.you', 72, 330, 420, 2); arrow(330, 432, mx - 4, cy + 72, -40, 2);
  pen('live.engine', 640, 390, 380, 3, 2); arrow(860, 490, 1030, 540, -30, 3);
}
