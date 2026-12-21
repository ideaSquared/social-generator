// One bar per row, each on its own scale: the full bar is the first plan, the amber part is what is left.
title(`The first plan was a ${top_('hours_before')}-hour game. So I got the red pen out.`);
const rows = [['Hours to finish', 'hours'], ['Carriages to walk through', 'carriages'], ['Companions', 'companions'], ['Backgrounds to pick from', 'backgrounds']];
const x0 = 72, y0 = wide ? 316 : 360, rowH = wide ? 158 : 206, full = wide ? 1180 : 936, h = 54;
const defs = S('defs', {});
const p = S('pattern', {id: 'cut', width: 18, height: 18, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)'}, 0, defs);
S('rect', {width: 6, height: 18, fill: C.red}, 0, p);
rows.forEach(([name, k], i) => {
  const y = y0 + i * rowH, before = top_(k + '_before'), after = top_(k + '_after'), keep = full * after / before;
  T(x0, y, 620, name, 'sign');
  T(x0 + full - 300, y, 300, 'was ' + fact(k + '_before'), 'sign', 1, `text-align:right;color:${C.steel}`);
  S('rect', {x: x0, y: y + 54, width: full, height: h, rx: 4, fill: C.frost});
  S('rect', {x: x0 + keep + 3, y: y + 54, width: full - keep - 3, height: h, rx: 4, fill: 'url(#cut)', draw: 'wipe'}, i + 2);
  S('rect', {x: x0, y: y + 54, width: keep, height: h, rx: 4, fill: C.lamp, draw: 'wipe'}, i + 2);
  if (wide) T(x0 + full + 40, y + 46, 420, 'now ' + fact(k + '_after'), 'big', i + 2);
  else T(x0, y + 112, 500, 'now ' + fact(k + '_after'), 'sign', i + 2);
});
if (wide) { pen('cut.me', 1400, 236, 480, 6, 2); pen('cut.voice', 72, 948, 900, 7, -1); }
else { pen('cut.me', 560, 290, 470, 6, -1); pen('cut.voice', 330, 1188, 700, 7, -1); }
T(wide ? 1180 : 72, wide ? 1002 : 1236, wide ? 668 : 936, 'Bars run to the top of each range.', 'small', 0, wide ? 'text-align:right' : '');
