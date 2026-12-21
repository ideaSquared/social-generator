// Used by live.py to make a video: the same picture at any moment, so each frame can be photographed.
var film, sub = document.body.appendChild(Object.assign(document.createElement('div'), {id: 'sub'}));
var lasts = () => Math.max(0, ...running.map(a => a.effect.getComputedTiming().endTime)) / 1000;
/** Fit the picture and its subtitles to the video. A wide picture sits on a dark desk with the words under it; a tall one has paper to spare. */
function frame(shape) {
  const wide = shape === 'wide', k = wide ? .9 : 1;
  stage.style.cssText = wide ? `left:96px;top:14px;transform:scale(${k})` : 'top:110px';
  document.body.style.background = wide ? C.ink : C.ice;
  sub.style.cssText = `position:absolute;display:grid;place-items:center;text-align:center;font:600 ${wide ? 44 : 62}px/1.12 Sign;color:${wide ? '#fff' : C.ink};`
    + (wide ? 'left:96px;width:1728px;top:986px;height:94px' : 'left:90px;width:900px;top:1472px;height:148px');
}
/** When each line is drawn. rows: [[first step, last step, how many seconds it takes to say, when it is said, when the next is]]. With no times, reading pace. */
function paced(rows) {
  const events = [], times = []; let t = .4;
  for (const [a, b, secs, from, to] of rows) {
    const each = []; for (let n = a; n <= b; n++) { draw(n); each.push(lasts()); }
    const all = each.reduce((x, y) => x + y, 0), time = to == null ? Math.max(secs, all / 1.6) : Math.max(.3, to - from);
    const pace = Math.min(1.2, time * .9 / (all || 1));
    let at = from ?? t;
    times.push([at, at + time]); t = at + time;
    each.forEach((len, i) => { events.push({t: at, n: a + i, pace}); at += len * pace; });
  }
  return {events, times, length: t + 1};
}
function cue(events, subs) { film = {events, subs, at: -1, len: 0}; show(0); }
/** Words that should be up by now and are not. */
var missing = () => made.filter(e => e.classList.contains('on')).flatMap(e => [...e.querySelectorAll('.w')]).filter(w => getComputedStyle(w).visibility === 'hidden').map(w => w.textContent);
/** Put the picture as it is t seconds in. Returns a word that changes only when the picture does. */
function seek(t) {
  const at = film.events.findLastIndex(e => e.t <= t), e = film.events[at];
  if (at !== film.at) { draw(e.n, e.pace); running.forEach(a => a.pause()); film.len = lasts(); film.at = at; }
  const now = e ? Math.min(film.len, t - e.t) : 0, words = film.subs.find(s => s[0] <= t && t < s[1])?.[2] ?? '';
  running.forEach(a => { a.currentTime = now * 1000; });
  if (sub.textContent !== words) { sub.textContent = words; sub.style.color = words.startsWith('Your turn:') ? wide ? C.lamp : C.red : wide ? '#fff' : C.ink; }
  return [at, now.toFixed(3), words].join();
}
