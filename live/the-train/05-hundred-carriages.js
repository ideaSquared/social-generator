// One little carriage per carriage. Which ones light up is scattered on purpose: class does not run front to back here.
title(`More than ${fact('carriages_total')} carriages. You get to walk into about ten.`);
const cols = wide ? 20 : 10, rows = 100 / cols, x0 = 72, y0 = wide ? 300 : 286, pw = (W - 144) / cols, ph = wide ? 104 : 72;
const first = [17, 24, 38, 41, 42, 56, 63, 70, 77, 88, 93, 9], proto = first.slice(3, 3 + Number(fact('carriages_prototype')));
const max = top_('carriages_after'), box = i => [x0 + (i % cols) * pw, y0 + Math.floor(i / cols) * ph];
for (let i = 0; i < Number(fact('carriages_total')); i++) {
  const [x, y] = box(i), w = pw - 12, h = wide ? 58 : 44;
  const car = (fill, step) => {
    S('rect', {x, y, width: w, height: h, rx: 8, fill}, step);
    for (const f of [.24, .76]) S('circle', {cx: x + w * f, cy: y + h + 5, r: 7, fill}, step);
  };
  car(C.frost);
  if (first.slice(0, max).includes(i)) {
    car(C.ink, 2);
    for (const f of [.14, .41, .68]) S('rect', {x: x + w * f, y: y + 12, width: w * .18, height: h * .4, rx: 2, fill: C.lamp}, 2);
  }
  if (proto.includes(i)) S('rect', {x: x - 7, y: y - 9, width: w + 14, height: h + 30, rx: 12, fill: 'none', stroke: C.red, 'stroke-width': 6}, 3);
}
const ky = y0 + rows * ph + (wide ? 24 : 26);
const key = (x, y, words, draw, step) => { draw(x, y); T(x + 76, y - 6, wide ? 480 : 820, words, 'sign', step, 'font-size:38px'); };
const chip = (fill, step) => (x, y) => S('rect', {x, y, width: 56, height: 34, rx: 6, fill}, step);
const at = i => wide ? [72 + i * 590, ky] : [72, ky + i * 56];
key(...at(0), `First release: ${fact('carriages_after')}`, (x, y) => { chip(C.ink, 2)(x, y); S('rect', {x: x + 12, y: y + 9, width: 32, height: 12, fill: C.lamp}, 2); }, 2);
key(...at(1), `Prototype: ${fact('carriages_prototype')}`, (x, y) => S('rect', {x: x + 2, y, width: 52, height: 34, rx: 8, fill: 'none', stroke: C.red, 'stroke-width': 6}, 3), 3);
if (wide) { pen('hundred.rest', 72, ky + 74, 860, 2, -1); pen('hundred.order', 1010, ky + 74, 840, 4, -1); }
else { pen('hundred.rest', 540, ky - 4, 500, 2, -1); pen('hundred.order', 72, ky + 120, 900, 4, -1); }
