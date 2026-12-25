// Used by live.py to make a video: the same picture at any moment, so each frame can be photographed.
split = true;
var film, sub = document.body.appendChild(Object.assign(document.createElement('div'), {id: 'sub'}));
var lasts = () => Math.max(0, ...running.map(a => a.effect.getComputedTiming().endTime)) / 1000;
/** Fit the picture and its subtitles to the video. A wide picture sits on a dark desk with the words under it; a tall one has paper to spare. */
function frame(shape) {
  const wide = shape === 'wide', k = wide ? .9 : 1;
  stage.style.cssText = wide ? `left:96px;top:14px;transform:scale(${k})` : 'top:110px';
  document.body.style.background = wide || stage.classList.contains('ending') ? C.ink : C.ice;
  sub.style.cssText = `position:absolute;display:grid;place-items:center;text-align:center;font:600 ${wide ? 44 : 62}px/1.12 Sign;color:${wide ? '#fff' : C.ink};`
    + (wide ? 'left:96px;width:1728px;top:986px;height:94px' : 'left:90px;width:900px;top:1472px;height:148px');
}
/** When each line is drawn. rows: [[first step, last step, how many seconds it takes to say, when it is said, when the next is, how far
    into the line (0 to 1) the word is that it is drawn on]]. With no times, reading pace. */
function paced(rows) {
  const events = [], times = []; let t = focus ? .1 : .4;
  rows.forEach(([a, b, secs, from, to, on], row) => {
    const each = []; for (let n = a; n <= b; n++) { draw(n); each.push(lasts()); }
    const all = each.reduce((x, y) => x + y, 0), time = to == null ? Math.max(secs, all / 1.6) : Math.max(.3, to - from), start = from ?? t;
    let at = start;
    times.push([at, at + time]); t = at + time;
    if (!row && focus) { draw(0); const len = lasts(); events.push({t: at, n: 0, pace: 1, long: len}); at += Math.min(len, time * .3); }
    if (a === b && on) at = Math.max(at, Math.min(start + on * time, t - Math.max(1, all * .6), row ? 1e9 : start + 1.5));
    const pace = Math.min(1.2, (t - at) * .9 / (all || 1));
    each.forEach((len, i) => { events.push({t: at, n: a + i, pace, long: len * pace}); at += len * pace; });
  });
  return {events, times, length: t + 1};
}
/** What was scribbled over the picture on the live page, each line drawn again once its step is. */
function scribbled(strokes, events, length) {
  ink.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const out = [];
  for (const e of events) {
    const mine = strokes.filter(s => Math.max(s.step, 0) === e.n || e.n === 1 && !s.step && !events.some(x => x.n === 0)), next = events.find(x => x.t > e.t)?.t ?? length;
    let at = e.t + e.long + .1;
    const k = Math.min(1, Math.max(.8, next - at) * .9 / (mine.reduce((t, s) => t + s.secs, 0) || 1));
    for (const s of mine) {
      const el = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      for (const [key, v] of Object.entries({d: s.d, fill: 'none', stroke: s.colour, 'stroke-width': 7, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', visibility: 'hidden'})) el.setAttribute(key, v);
      ink.append(el);
      out.push({el, t: at, long: Math.max(.1, s.secs * k), L: el.getTotalLength() + 1}); at += s.secs * k;
    }
  }
  return out;
}
var ink = document.getElementById('ink');
/** subs: [[start, end, words, and in a short when each word is said: [[start, word]]]]. */
function cue(events, subs, strokes) { film = {events, subs, strokes, at: -1, len: 0}; show(-1); }
/** Words that should be up by now and are not. */
var missing = () => made.filter(e => e.classList.contains('on')).flatMap(e => [...e.querySelectorAll('.w')]).filter(w => getComputedStyle(w).visibility === 'hidden').map(w => w.textContent);
/** Put the picture as it is t seconds in. Returns a word that changes only when the picture does. */
function seek(t) {
  const at = film.events.findLastIndex(e => e.t <= t), e = film.events[at];
  if (at !== film.at) { draw(e.n, e.pace); running.forEach(a => a.pause()); film.len = lasts(); film.at = at; }
  const now = e ? Math.min(film.len, t - e.t) : 0, line = film.subs.find(s => s[0] <= t && t < s[1]), words = line?.[2] ?? '', word = line?.[3]?.findLastIndex(w => w[0] <= t) ?? -1;
  running.forEach(a => { a.currentTime = now * 1000; });
  let inked = '';
  for (const s of film.strokes) {
    const p = Math.max(0, Math.min(1, (t - s.t) / s.long));
    s.el.setAttribute('visibility', p ? 'visible' : 'hidden'); s.el.setAttribute('stroke-dasharray', `${p * s.L} ${s.L}`); inked += p.toFixed(2);
  }
  const key = [words, word].join();
  if (sub.dataset.key !== key) {
    sub.dataset.key = key; sub.style.color = words.startsWith('Your turn:') ? wide ? C.lamp : C.red : wide ? '#fff' : C.ink;
    if (!line?.[3]) sub.textContent = words;
    else {
      const whole = document.createElement('div');
      line[3].forEach(([, w], i) => {
        const el = Object.assign(document.createElement('span'), {textContent: w});
        if (i === word) el.style.cssText = `background:${C.lamp};color:${C['on-lamp']};box-shadow:0 0 0 9px ${C.lamp};border-radius:4px`;
        whole.append(i ? ' ' : '', el);
      });
      sub.replaceChildren(whole);
    }
  }
  return [at, now.toFixed(3), key, inked].join();
}
