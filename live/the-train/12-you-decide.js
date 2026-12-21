// A ballot slip. The first option in each pair is the one the design leans towards.
title(`Three things I can’t decide. Tick a box.`);
const asks = [['When it kicks off', 'Sneak, talk, run. Guns are rare', 'Proper gunfights from the start'], ['Going outside', 'One short trip into the snow', 'Never leave the train'], ['How long', `${fact('hours_after')} hours, then it’s over`, 'Longer, or I’m not interested']];
const y0 = wide ? 214 : 286, row = wide ? 232 : 276, x0 = 72, w = W - 144;
asks.forEach(([q, a, b], i) => {
  const y = y0 + i * row, step = i + 1, h = row - 22;
  S('rect', {x: x0, y, width: w, height: h, rx: 8, fill: C.snow}, step);
  T(x0 + 36, y + (wide ? 74 : 22), 480, q, 'sign', step, 'font-size:56px');
  [a, b].forEach((s, j) => {
    const bx = wide ? x0 + 560 : x0 + 36, by = y + (wide ? 28 : 96) + j * (wide ? 84 : 76);
    S('rect', {x: bx, y: by, width: 56, height: 56, rx: 4, fill: 'none', stroke: C.ink, 'stroke-width': 6}, step);
    T(bx + 84, by + 5, wide ? 1000 : 760, s, '', step, 'font-size:36px;font-weight:500');
  });
});
if (wide) pen('ask.tell', 1100, 930, 740, 4); else pen('ask.tell', 300, 1130, 720, 4);
