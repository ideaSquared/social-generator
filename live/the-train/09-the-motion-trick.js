// Seen from the side: a parked carriage, and a strip of landscape tiles sliding past behind it and going round again.
title(`The train doesn’t move. The world does.`);
const n = wide ? 5 : 4, y = wide ? 300 : 380, th = wide ? 360 : 380, x0 = 72, tw = (W - 144) / n, seeY = y + th;
const tile = i => {
  const x = x0 + i * tw, k = i % n;
  S('rect', {x: x + 3, y, width: tw - 6, height: th, fill: C.snow});
  S('path', {d: `M${x+3} ${y+th*.55}L${x+tw*(.25+.08*k%.4)} ${y+th*.22}L${x+tw*.6} ${y+th*.5}L${x+tw*.8} ${y+th*.34}L${x+tw-3} ${y+th*.55}V${y+th}H${x+3}Z`, fill: C.frost});
  for (let t = 0; t < 1 + k % 3; t++) { const tx = x + 60 + t * 90; S('path', {d: `M${tx} ${y+th-30}l26 -80l26 80z`, fill: C.steel}); }
  S('rect', {x: x + 3, y, width: tw - 6, height: th, fill: 'none', stroke: C.red, 'stroke-width': 5, 'stroke-dasharray': '16 12'}, 2);
  T(x + 20, y + 14, 200, 'Tile ' + (i + 1), 'sign', 2, `font-size:36px;color:${C.red}`);
};
for (let i = 0; i < n; i++) tile(i);
// The carriage, parked in front.
const cw = wide ? 860 : 700, chh = 190, cx = (W - cw) / 2, cy = seeY - 90;
S('rect', {x: cx, y: cy, width: cw, height: chh, rx: 22, fill: C.ink});
for (let i = 0; i < 6; i++) S('rect', {x: cx + 40 + i * (cw - 60) / 6, y: cy + 40, width: 82, height: 74, rx: 6, fill: C.lamp});
for (const f of [.14, .26, .74, .86]) S('circle', {cx: cx + cw * f, cy: cy + chh + 14, r: 30, fill: C.ink});
S('rect', {x: 0, y: cy + chh + 44, width: W, height: 8, fill: C.steel});
T(cx + 40, cy + 128, cw - 80, 'Parked. Forever.', 'sign', 2, `color:${C.snow};text-align:center`);
// The way the tiles go, and round again.
const ly = y - 28;
S('path', {d: `M${W-90} ${ly}H96M120 ${ly-18}L94 ${ly}L120 ${ly+18}`, fill: 'none', stroke: C.red, 'stroke-width': 7}, 2);
const by = cy + chh + (wide ? 100 : 100);
T(72, by, wide ? 640 : 936, 'When a tile slides off one end, it goes back on the other. Sway and rail noise do the rest.', '', 3, 'font-size:34px');
if (wide) { pen('motion.secret', 800, by + 6, 440, 3); pen('motion.sick', 1290, by - 2, 560, 4, 1); }
else { pen('motion.secret', 72, by + 122, 460, 3); pen('motion.sick', 540, by + 118, 480, 4, 1); }
