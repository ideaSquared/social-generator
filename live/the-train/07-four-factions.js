// Four tickets, one per faction: what they want, and what they hold over everyone.
title(`Nobody on this train is the villain`);
const list = [['The Directorate', 'We survive because someone keeps order.', 'Government and security', 1], ['The Engineers’ Guild', 'We keep you warm. Remember that.', 'Everything that keeps the train running', 2],
  ['The Free Assembly', 'The people who live here should have a say.', 'The homes, and everyone in them', 3], ['The Exchange', 'You can have it. It’ll cost you.', 'Trade, and anything scarce', 4]];
const cols = wide ? 2 : 1, w = wide ? 874 : 936, h = wide ? 330 : 228, g = wide ? 28 : 18, y0 = wide ? 196 : 250;
list.forEach(([name, says, holds, step], i) => {
  const x = 72 + (i % cols) * (w + g), y = y0 + Math.floor(i / cols) * (h + g), stub = wide ? 230 : 236, full = i < 2, r = 16;
  const s = full ? C.lamp : C.frost;
  S('path', {d: `M${x} ${y}H${x+w-stub-r}a${r} ${r} 0 0 0 ${2*r} 0H${x+w}V${y+h}H${x+w-stub+r}a${r} ${r} 0 0 0 ${-2*r} 0H${x}Z`, fill: C.snow}, step);
  S('rect', {x, y, width: 18, height: h, fill: s}, step);
  S('path', {d: `M${x+w-stub} ${y+r+10}V${y+h-r-6}`, stroke: C.frost, 'stroke-width': 5, 'stroke-dasharray': '4 14', 'stroke-linecap': 'round'}, step);
  T(x + 50, y + (wide ? 28 : 18), w - stub - 60, name, 'sign', step, 'font-size:54px');
  T(x + 50, y + (wide ? 102 : 78), w - stub - 90, `“${says}”`, '', step, 'font-size:36px;line-height:1.2');
  T(x + 50, y + h - (wide ? 90 : 62), w - stub - 80, `Holds: ${holds.toLowerCase()}`, 'small', step);
  T(x + w - stub + 28, y + h / 2 - 54, stub - 46, full ? 'In the first release' : 'In the background', 'sign', step, 'font-size:36px');
});
if (wide) pen('factions.none', 900, 920, 940, 5, -1);
else pen('factions.none', 72, 1232, 960, 5, -1, 'font-size:42px');
