// Six prohibition signs, in the style of the ones by the doors.
title(`Not allowed on board`);
const line = (d, extra = {}) => ({d, clean: true, fill: 'none', stroke: C.ink, 'stroke-width': 13, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', ...extra});
const signs = [
  ['Driving the train', 'Or building it, or upgrading it', line('M-44 46H44M0 46L26 -40M26 -40m-15 0a15 15 0 1 0 30 0a15 15 0 1 0 -30 0')],
  ['Multiplayer', 'Of any kind', line('M-34 -22m-17 0a17 17 0 1 0 34 0a17 17 0 1 0 -34 0M-62 48v-22a28 24 0 0 1 56 0v22M34 -22m-17 0a17 17 0 1 0 34 0a17 17 0 1 0 -34 0M6 48v-22a28 24 0 0 1 56 0v22')],
  ['Romance', 'Your neighbours are just neighbours', line('M0 48C-90 -12 -46 -62 0 -22C46 -62 90 -12 0 48Z', {fill: C.ink})],
  ['Hunger meters', 'Eat because you want to', line('M-30 -52V-22M-14 -52V-22M2 -52V-22M-30 -22a16 16 0 0 0 32 0M-14 -6V52M36 52V-52c-22 14 -22 50 0 58')],
  ['Random carriages', 'Every one is made by hand', line('M-42 -42H42V42H-42ZM-18 -18h.1M18 18h.1M18 -18h.1M-18 18h.1M0 0h.1')],
  ['Pay to win', 'You buy the game. That’s it', line('M0 0m-50 0a50 50 0 1 0 100 0a50 50 0 1 0 -100 0M22 -20c-8 -14 -32 -10 -32 8c0 14 4 22 -10 36h40M-22 4h30')]];
const cols = wide ? 3 : 2, cw = (W - 144) / cols, y0 = wide ? 200 : 190, ch = wide ? 390 : 344, r = wide ? 104 : 92;
signs.forEach(([a, b, shape], i) => {
  const cx = 72 + cw * (i % cols + .5), cy = y0 + Math.floor(i / cols) * ch + r + 12, step = i + 1;
  S('circle', {cx, cy, r, fill: C.snow}, step);
  S('path', {...shape, transform: `translate(${cx} ${cy}) scale(${r / 104})`}, step);
  S('circle', {cx, cy, r: r - 9, fill: 'none', stroke: C.red, 'stroke-width': 18}, step);
  const k = (r - 9) * Math.SQRT1_2;
  S('path', {d: `M${cx-k} ${cy-k}L${cx+k} ${cy+k}`, stroke: C.red, 'stroke-width': 18}, step);
  T(cx - cw / 2, cy + r + 14, cw, a, 'sign', step, 'text-align:center;font-size:50px');
  T(cx - cw / 2, cy + r + 68, cw, b, 'small', step, 'text-align:center;font-size:28px');
});
if (wide) { pen('nope.drive', 72 + cw * .5 + 130, 230, 260, 7, 4); }
else { pen('nope.drive', 420, 178, 250, 7, 4, 'font-size:38px'); }
