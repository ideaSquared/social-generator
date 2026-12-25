// Little drawings for the cards of a session: "- Read = Every change @eye". Each is a list of pen strokes in a box 100 across.
const ICONS = {
  bin: ['M18 28H82', 'M38 27V16H62V27', 'M26 30L32 88H68L74 30', 'M43 42L45 76', 'M57 42L55 76'],
  book: ['M50 26C38 16 22 16 10 20V78C22 74 38 74 50 84', 'M50 26C62 16 78 16 90 20V78C78 74 62 74 50 84', 'M50 27V83'],
  bricks: ['M10 58H50V86H10Z', 'M50 58H90V86H50Z', 'M30 30H70V58H30Z'],
  bug: ['M50 32C70 32 74 48 74 60C74 76 64 88 50 88C36 88 26 76 26 60C26 48 30 32 50 32Z', 'M36 34C36 18 64 18 64 34', 'M50 34V87', 'M27 50L10 40', 'M26 64H8', 'M30 76L14 88', 'M73 50L90 40', 'M74 64H92', 'M70 76L86 88'],
  chat: ['M12 20H88V66H46L28 84V66H12Z', 'M28 36H72', 'M28 50H58'],
  clock: ['M50 12C72 12 88 28 88 50C88 72 72 88 50 88C28 88 12 72 12 50C12 28 28 12 50 12Z', 'M50 28V51L66 61'],
  cross: ['M20 20L80 80', 'M80 20L20 80'],
  eye: ['M8 50C24 24 76 24 92 50C76 76 24 76 8 50Z', 'M50 35C58 35 65 42 65 50C65 58 58 65 50 65C42 65 35 58 35 50C35 42 42 35 50 35Z', 'M49 48L52 51'],
  list: ['M22 14H78V88H22Z', 'M33 34L38 39L46 29', 'M54 35H68', 'M33 53L38 58L46 48', 'M54 54H68', 'M33 72L38 77L46 67', 'M54 73H68'],
  lock: ['M20 46H80V88H20Z', 'M32 45V32C32 8 68 8 68 32V45', 'M50 60V73'],
  person: ['M50 12C60 12 67 20 67 30C67 40 60 48 50 48C40 48 33 40 33 30C33 20 40 12 50 12Z', 'M16 88C16 66 30 57 50 57C70 57 84 66 84 88Z'],
  question: ['M30 34C30 8 72 10 70 34C69 48 50 48 50 66', 'M50 82V85'],
  robot: ['M20 34H80V82H20Z', 'M50 33V18', 'M46 14H54', 'M37 50V57', 'M63 50V57', 'M38 70H62', 'M19 52H9V66H19', 'M81 52H91V66H81'],
  spanner: ['M87 27A21 21 0 1 1 71 11L61 23L66 33L77 35Z', 'M53 41L17 77C10 86 21 94 28 87L62 50'],
  target: ['M50 12C72 12 88 28 88 50C88 72 72 88 50 88C28 88 12 72 12 50C12 28 28 12 50 12Z', 'M50 32C60 32 68 40 68 50C68 60 60 68 50 68C40 68 32 60 32 50C32 40 40 32 50 32Z', 'M49 49L51 51'],
  tick: ['M14 54L40 80L88 22'],
  warning: ['M50 12L92 86H8Z', 'M50 38V60', 'M50 72V75'],
};
/** Draw one, s across, with a slight wobble. */
function icon(name, x, y, s, colour, step) {
  ICONS[name].forEach((d, n) => {
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path'), pts = [];
    p.setAttribute('d', d);
    const L = p.getTotalLength(), count = Math.max(1, Math.ceil(L / 1.5));
    for (let i = 0; i <= count; i++) {
      const q = p.getPointAtLength(L * i / count), off = k => .7 * Math.sin(i / 9 + n * 2 + k);
      pts.push(`${(x + (q.x + off(0)) * s / 100).toFixed(1)} ${(y + (q.y + off(2)) * s / 100).toFixed(1)}`);
    }
    S('path', {d: 'M' + pts.join('L'), clean: true, stroke: colour, 'stroke-width': Math.max(5, s * .055), 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, step);
  });
}
