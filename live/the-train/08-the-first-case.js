// A page from the player's journal: three things you have been told, stamped as you work them out, then who gets to know.
title(`The heat goes off. Someone is lying about why.`);
const x = 72, y = wide ? 268 : 330, w = wide ? 1180 : 936, row = wide ? 172 : 176, h = row * 3 + 40;
S('rect', {x, y, width: w, height: h, rx: 6, fill: C.snow});
S('rect', {x: x + 60, y, width: 3, height: h, fill: C.red, opacity: .5});
const lines = [['The heat and power are out.', 'You are standing in it', 'Confirmed', C.ink], ['Somebody did it on purpose.', 'You heard it. You can’t prove it', 'Rumour', C.steel],
  ['It was just a fault.', 'What you were told. What you found says otherwise', 'Contradicted', C.red]];
lines.forEach(([a, b, stamp, color], i) => {
  const ry = y + 28 + i * row;
  T(x + 94, ry + 14, w - 440, a, 'sign', 1, 'font-size:48px');
  T(x + 94, ry + 74, w - (wide ? 480 : 440), b, 'small', 1, 'font-size:28px');
  if (i) S('rect', {x: x + 20, y: ry - 8, width: w - 40, height: 2, fill: C.frost});
  T(x + w - 330, ry + 34, 290, stamp, 'sign', i + 2, `font-size:46px;text-align:center;color:${color};border:6px solid ${color};border-radius:10px;padding:8px 0 10px;transform:rotate(${[-4, 3, -3][i]}deg)`);
});
const px = wide ? 1310 : 72, py = wide ? 268 : 940;
T(px, py, 560, `${fact('clues')} clues`, 'big', 1);
T(px, py + 82, wide ? 520 : 420, `At least ${fact('clues_talk')} only come from talking to people.`, '', 1, 'font-size:34px');
const qx = wide ? px : 560;
T(qx, py + (wide ? 250 : 0), 480, 'Then you choose', 'sign', 5, 'font-size:50px');
['Report it', 'Trade it', 'Hide it', 'Act on it'].forEach((s, i) => {
  const bx = qx + (i % 2) * 226, by = py + (wide ? 320 : 68) + Math.floor(i / 2) * 84;
  S('rect', {x: bx, y: by, width: 212, height: 70, rx: 8, fill: C.lamp}, 5);
  T(bx, by + 14, 212, s, 'sign', 5, 'text-align:center');
});
if (wide) { pen('case.fault', 480, 880, 600, 4); arrow(470, 895, 330, 800, -30, 4); pen('case.who', 1310, 790, 500, 5); }
else { pen('case.fault', 72, 1130, 440, 4); pen('case.who', 560, 1190, 440, 5); }
