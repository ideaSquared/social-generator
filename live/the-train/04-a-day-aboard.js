// A timetable: one line, six stops, one revealed per step, then the loop back.
title(`What you actually do all day`);
const stops = [['Wake up', 'The tannoy reads the notices. The view has changed.'], ['Go to work', 'Trade, eat, talk. Everyone has a routine.'],
  ['Spot something', 'A fault, a rumour, a document, someone missing.'], ['Dig into it', 'Talk, watch, search. Compare what people say with what you find.'],
  ['Decide', 'Report it, trade it, hide it or act on it.'], ['Live with it', 'Heat comes back, security moves in, or someone leaves.']];
if (wide) {
  const y = 540, x0 = 110, gap = 300;
  S('rect', {x: x0, y: y - 8, width: gap * 5, height: 16, fill: C.ink});
  stops.forEach(([a, b], i) => {
    const x = x0 + i * gap;
    S('circle', {cx: x, cy: y, r: 27, fill: C.ice, stroke: C.ink, 'stroke-width': 11});
    S('circle', {cx: x, cy: y, r: 16, fill: C.lamp}, i + 1);
    T(x - 30, y + 62, 290, a, 'sign', i + 1, 'font-size:50px');
    T(x - 30, y + 128, 262, b, '', i + 1, 'font-size:32px');
  });
  S('path', {d: `M${x0 + gap*5} ${y - 50}C${x0 + gap*5} 310 ${x0} 310 ${x0} ${y - 56}M${x0 - 18} ${y - 82}L${x0} ${y - 54}L${x0 + 22} ${y - 80}`, fill: 'none', stroke: C.biro, 'stroke-width': 5, 'stroke-linecap': 'round'}, 7);
  pen('day.loop', 1010, 286, 560, 7);
} else {
  const x = 120, y0 = 236, gap = 172;
  S('rect', {x: x - 8, y: y0, width: 16, height: gap * 5, fill: C.ink});
  stops.forEach(([a, b], i) => {
    const y = y0 + i * gap;
    S('circle', {cx: x, cy: y, r: 27, fill: C.ice, stroke: C.ink, 'stroke-width': 11});
    S('circle', {cx: x, cy: y, r: 16, fill: C.lamp}, i + 1);
    T(196, y - 30, 640, a, 'sign', i + 1, 'font-size:54px');
    T(196, y + 32, 560, b, '', i + 1, 'font-size:32px');
  });
  S('path', {d: `M860 ${y0 + gap*5}C1010 ${y0 + gap*4} 1010 ${y0 + gap} 868 ${y0 + 4}M900 ${y0 - 6}L868 ${y0 + 4}L884 ${y0 + 36}`, fill: 'none', stroke: C.biro, 'stroke-width': 5, 'stroke-linecap': 'round'}, 7);
  pen('day.loop', 770, 590, 180, 7, 3);
}
