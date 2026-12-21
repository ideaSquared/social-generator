// Five signals along one line. All at red until the evidence is there; the first is where the project is now.
title(`Five places I have to stop and prove it`);
const gates = [['Paper', 'Is this worth a prototype?'], ['Prototype', 'Does living aboard and solving one case make you want more?'], ['One polished slice', 'Do sneaking and going outside make it better?'],
  ['Steam page', 'Does anyone actually want it?'], ['Production', 'Can I finish it in the hours I have?']];
const lamp = (x, y, here, step) => {
  S('rect', {x: x - 38, y: y - 80, width: 76, height: 140, rx: 38, fill: C.ink}, step);
  S('circle', {cx: x, cy: y - 42, r: 24, fill: here ? '#35505e' : C.red}, step);
  S('circle', {cx: x, cy: y + 22, r: 24, fill: here ? C.lamp : '#35505e'}, step);
};
gates.forEach(([a, b], i) => {
  const step = i + 1, here = i === 0;
  if (wide) {
    const x = 130 + i * 352;
    if (!i) S('rect', {x: 0, y: 640, width: W, height: 12, fill: C.steel});
    S('rect', {x: x - 6, y: 440, width: 12, height: 200, fill: C.ink}, step); lamp(x, 390, here, step);
    T(x - 40, 676, 320, a, 'sign', step, 'font-size:48px'); T(x - 40, 736, 300, b, '', step);
  } else {
    const y = 330 + i * 176;
    if (!i) S('rect', {x: 72, y: 230, width: 12, height: 890, fill: C.steel});
    S('rect', {x: 78, y: y - 14, width: 60, height: 12, fill: C.ink}, step); lamp(170, y, here, step);
    T(250, y - 70, 760, a, 'sign', step, 'font-size:54px'); T(250, y - 8, 720, b, '', step, 'font-size:32px');
  }
});
const pass = `${fact('testers')} people who aren’t me play it. At least ${fact('testers_pass')} must want the next carriage, and ${fact('testers_pass')} must feel it moving.`;
if (wide) {
  pen('gates.here', 200, 290, 260, 1); arrow(250, 340, 182, 378, 20, 1);
  T(442, 908, 760, pass, '', 6, `background:${C.snow};padding:14px 22px;font-size:28px`); pen('gates.bar', 1230, 925, 480, 6);
} else {
  pen('gates.here', 520, 262, 300, 1); arrow(510, 290, 420, 290, 10, 1);
  T(72, 1150, 640, pass, '', 6, `background:${C.snow};padding:14px 22px;font-size:28px`); pen('gates.bar', 750, 1170, 280, 6);
}
