// Four groups of district plates, in the order they would be built.
title(`Where your ticket gets you`);
const groups = [
  ['In the prototype', C.lamp, C.ink, [['Lower Decks', 'Crowded homes. Yours is here'], ['Commons', 'Markets, bars, public services']]],
  ['Added for the first release', C.ink, C.snow, [['Engineering', 'Power, heat and repairs'], ['Gardens', 'Food, grown under lights'], ['Frontier', 'One carriage, and the way outside'], ['A sealed carriage', 'For people who go looking']]],
  ['You see it, you don’t go in', C.steel, C.snow, [['Directorate', 'Government and security'], ['The engine', 'Nobody knows how it works']]],
  ['Maybe later', null, C.ink, [['Archives', 'Records, and what you’re not told']]]];
let y = wide ? 196 : 186;
const pw = wide ? 425 : 456, ph = wide ? 128 : 112, per = wide ? 4 : 2, g = 20;
groups.forEach(([name, fill, ink, list], n) => {
  const side = wide && n === 3, x0 = side ? 72 + 2 * (pw + g) + 100 : 72;
  if (side) y -= 54 + ph + 30;
  T(x0, y, 900, name, 'sign', n + 1);
  list.forEach(([a, b], i) => {
    const x = x0 + (i % per) * (pw + g), py = y + 54 + Math.floor(i / per) * (ph + 14);
    S('rect', {x, y: py, width: pw, height: ph, rx: 10, fill: fill || 'none', stroke: fill || C.steel, 'stroke-width': 4, ...(fill ? {} : {'stroke-dasharray': '14 10'})}, n + 1);
    T(x + 24, py + (wide ? 18 : 14), pw - 40, a, 'sign', n + 1, `font-size:48px;color:${ink}`);
    T(x + 24, py + (wide ? 74 : 66), pw - 30, b, '', n + 1, `font-size:26px;color:${ink}`);
  });
  y += 54 + Math.ceil(list.length / per) * (ph + 14) + (wide ? 16 : 10);
});
if (wide) { pen('where.directorate', 420, 912, 660, 5, -2); arrow(410, 930, 320, 850, -25, 5); }
else { pen('where.directorate', 600, 960, 420, 5, -2); arrow(590, 985, 480, 878, -25, 5); }
