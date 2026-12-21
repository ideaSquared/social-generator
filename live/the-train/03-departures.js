// A departures board. What each game asks of you is from its store page or announcement: check before posting.
title(`Other games give you the train. I want to give you a bunk.`);
const games = [['EverRail', 'Craft to survive'], ['Frostrail', 'Shoot to survive'], ['Frostliner', 'Build a city on rails'],
  ['Frostrain 2', 'Rule as the conductor'], ['Enginefall', 'Fight for the engine'], ['Last Train Home', 'Command an armoured train']];
const x = 72, y = wide ? 292 : 340, w = W - 144, row = wide ? 80 : 98, split = wide ? 640 : 370, fs = wide ? 54 : 46;
const h = row * 8 + (wide ? 4 : 10);
S('rect', {x, y, width: w, height: h, rx: 14, fill: C.ink});
T(x + 36, y + row * .32, 300, 'Game', 'sign', 0, `color:${C.frost};font-size:36px`);
T(x + split, y + row * .32, 500, 'You are here to', 'sign', 0, `color:${C.frost};font-size:36px`);
const line = (i, a, b, color, step) => {
  const mine = i === games.length;
  const top = y + row * (i + 1);
  S('rect', {x: x + 20, y: top, width: w - 40, height: row - 8, rx: 5, fill: mine ? C.lamp : '#20343f', draw: 'wipe'}, mine ? step : 0);
  if (!mine) S('rect', {x: x + 20, y: top + (row - 8) / 2 - 1, width: w - 40, height: 2, fill: C.ink, opacity: .55});
  for (const [tx, s] of [[x + 36, a], [x + split, b]])
    T(tx, top + (row - 8 - fs) / 2, w - split, s, 'sign', step, `font-size:${fs}px;line-height:1;color:${color}`);
};
games.forEach(([a, b], i) => line(i, a, b, C.lamp, i + 1));
line(6, 'This one', 'Live there', C.ink, 7);
if (wide) { pen('board.mine', 1290, 968, 560, 8); arrow(1280, 990, 1130, 915, 30, 8); }
else { pen('board.mine', 420, 1190, 600, 8); arrow(520, 1185, 560, 1105, 20, 8); }
