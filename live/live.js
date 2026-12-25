// The page Alex presents from: Next draws the next step, and the pen draws on top of it.
{
  const $ = id => document.getElementById(id), ink = $('ink'), names = GROUPS.flatMap(g => g.visuals);
  const PACE = {slow: 1.8, normal: 1, fast: .5, instant: 0};
  const scribbles = {};                           // every picture keeps its own, for as long as the page is open
  let name = names[0], shape = innerWidth < innerHeight ? 'tall' : 'wide', at = 0, colour = C.biro, stroke = null, touches = 0;

  const saved = window.claude?.hot?.data;           // on claude.ai: keep the place and the pen marks when the page is updated
  if (saved?.name in VISUALS) { ({name, shape, at} = saved); Object.assign(scribbles, saved.scribbles); }
  window.claude?.hot?.snapshot?.(() => ({name, shape, at, scribbles}));

  const KEPT = 'pen:' + SHOW.id;                     // and on this computer: they are still there when the page is opened again
  try { if (!saved) Object.assign(scribbles, JSON.parse(localStorage.getItem(KEPT) ?? '{}')); } catch {}
  const remember = () => { try { localStorage.setItem(KEPT, JSON.stringify(scribbles)); } catch {} };

  const says = GROUPS.flatMap(g => g.says);         // [picture, first step, last step, words]
  const words_at = n => says.find(s => s[0] === name && s[1] <= n && n <= s[2])?.[3] ?? '';
  const mine = () => scribbles[name + shape] ??= [];
  const path = pts => pts.length < 2 ? `M${pts[0]}l.1 0` : 'M' + pts[0] + pts.slice(1).map((p, i) => {
    const q = pts[i]; return `Q${q[0]} ${q[1]} ${(q[0] + p[0]) / 2} ${(q[1] + p[1]) / 2}`; }).join('') + 'L' + pts.at(-1);
  function line(s) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    for (const [k, v] of Object.entries({d: path(s.pts), fill: 'none', stroke: s.colour, 'stroke-width': 7, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'})) el.setAttribute(k, v);
    ink.append(el); return el;
  }
  function status() {
    const now = words_at(at), next = at < steps() ? words_at(at + 1) : '';
    const turn = says.filter(s => s[4] && s[0] === name && s[2] === at).map(s => ` Your turn: ${s[3]}`).join('');
    $('line').textContent = now + turn; $('after').textContent = next === now ? '' : next;
    ink.replaceChildren(); mine().forEach(line);
    $('where').textContent = at ? `Step ${at} of ${steps()}` : 'Blank paper';
    $('undo').disabled = $('clear').disabled = !mine().length;
    $('back').disabled = at === 0 && names.indexOf(name) === 0;
    $('next').disabled = at === steps() && name === names.at(-1);
    $('pick').value = name;
  }
  function fit() {
    const bar = document.body.classList.contains('bare') ? 0 : $('bar').offsetHeight, h = innerHeight - bar, k = Math.min(innerWidth / W, h / H);
    stage.style.transform = `translate(${(innerWidth - W * k) / 2}px,${(h - H * k) / 2}px) scale(${k})`;
  }
  function open_(n, step = 0) { name = n; build(name, shape); ink.setAttribute('viewBox', `0 0 ${W} ${H}`); at = Math.min(step, steps()); show(at); fit(); status(); }
  function ahead() { PACE[$('pace').value] ? draw(at, PACE[$('pace').value]) : show(at); status(); }
  const act = {
    next() {
      if (finish()) return;                       // still drawing: the first press finishes it
      if (at < steps()) { at++; ahead(); }
      else if (name !== names.at(-1)) open_(names[names.indexOf(name) + 1]);
    },
    back() {
      if (at) { at--; show(at); status(); }
      else if (names.indexOf(name)) open_(names[names.indexOf(name) - 1], 99);
    },
    again() { if (at) ahead(); },
    undo() { mine().pop(); remember(); status(); },
    clear() { mine().length = 0; remember(); status(); },
    save() {
      const pictures = {};
      for (const n of names) for (const shape of ['wide', 'tall']) if (scribbles[n + shape]?.length)
        (pictures[n] ??= {})[shape] = scribbles[n + shape].map(s => ({step: s.step ?? 99, secs: s.secs ?? 1, colour: s.colour, d: path(s.pts)}));
      const a = Object.assign(document.createElement('a'), {download: SHOW.id + '-pen.json', href: URL.createObjectURL(new Blob([JSON.stringify({pictures})], {type: 'application/json'}))});
      a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    },
    turn() { shape = shape === 'wide' ? 'tall' : 'wide'; open_(name, at); },
    hide() {
      const bare = document.body.classList.toggle('bare');
      $('hint').classList.toggle('on', bare); clearTimeout(act.t); act.t = setTimeout(() => $('hint').classList.remove('on'), 2500);
      fit();
    },
    full() { (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => {}); }
  };
  const keys = {' ': 'next', ArrowRight: 'next', PageDown: 'next', ArrowLeft: 'back', PageUp: 'back', r: 'again', z: 'undo', c: 'clear', s: 'save', t: 'turn', h: 'hide', f: 'full'};

  if (location.hash === '#still') document.body.className = 'still';
  else {
    $('pick').append(...GROUPS.map((g, i) => {
      const group = Object.assign(document.createElement('optgroup'), {label: `${i + 1}. ${g.title}`});
      group.append(...g.visuals.map(v => new Option(g.titles[v], v))); return group;
    }));
    for (const id in act) $(id)?.addEventListener('click', e => { if (e.detail) e.currentTarget.blur(); act[id](); });     // so Space means Next again after a click
    $('pick').onchange = e => { open_(e.target.value); e.target.blur(); };
    $('pace').onchange = e => e.target.blur();
    document.querySelectorAll('[name=pen]').forEach(r => r.onchange = () => { colour = C[r.value]; r.blur(); });
    addEventListener('keydown', e => {
      if (e.ctrlKey && e.key.toLowerCase() === 'z') { e.preventDefault(); return act.undo(); }
      const k = keys[e.key.length > 1 ? e.key : e.key.toLowerCase()];
      if (!k || e.ctrlKey || e.metaKey || e.altKey || e.target.matches('select,input') || (e.repeat && k !== 'undo')) return;
      if (e.key === ' ' && e.target.matches('button:focus-visible')) return;      // a focused button still works by keyboard
      e.preventDefault(); act[k]();
    });

    // The pen. Drag to draw. A second finger brings hidden controls back.
    const point = e => { const b = stage.getBoundingClientRect(), k = b.width / W; return [+((e.clientX - b.left) / k).toFixed(1), +((e.clientY - b.top) / k).toFixed(1)]; };
    ink.addEventListener('pointerdown', e => {
      if (e.button) return;
      if (e.pointerType === 'touch' && ++touches > 1) {
        stroke?.el.remove(); stroke = null;
        if (document.body.classList.contains('bare')) act.hide();
        return;
      }
      if (stroke) return;
      ink.setPointerCapture(e.pointerId);
      stroke = {id: e.pointerId, colour, pts: [point(e)], began: e.timeStamp}; stroke.el = line(stroke);
    });
    ink.addEventListener('pointermove', e => {
      if (e.pointerId !== stroke?.id) return;
      for (const p of (e.getCoalescedEvents?.().length ? e.getCoalescedEvents() : [e]).map(point))
        if (Math.hypot(p[0] - stroke.pts.at(-1)[0], p[1] - stroke.pts.at(-1)[1]) > 2) stroke.pts.push(p);
      stroke.el.setAttribute('d', path(stroke.pts));
    });
    const up = e => {
      if (e.pointerType === 'touch') touches = Math.max(0, touches - 1);
      if (e.pointerId !== stroke?.id) return;
      mine().push({colour: stroke.colour, pts: stroke.pts, step: at, secs: +((e.timeStamp - stroke.began) / 1000).toFixed(2)}); stroke = null; remember(); status();
    };
    ink.addEventListener('pointerup', up); ink.addEventListener('pointercancel', up);
    addEventListener('resize', fit);
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) $('pace').value = 'instant';
    const look = SHOW.watch && JSON.parse(sessionStorage.getItem('look') ?? 'null');      // --watch: the picture that changed, finished
    if (look) { shape = look.shape; name = VISUALS[look.name] ? look.name : name; at = 99; }
    document.fonts.ready.then(() => { open_(name, at); if (SHOW.watch) watch(); });
    function watch() {
      const wrong = say => { $('hint').textContent = say; $('hint').classList.toggle('on', !!say); };
      const bad = faults_here(); wrong(bad.join('. '));
      window.changed = ({stamp, picture, error}) => {
        if (error) return wrong(error);
        if (stamp !== SHOW.watch) { sessionStorage.setItem('look', JSON.stringify({name: picture || name, shape})); location.reload(); }
        else wrong(bad.join('. '));
      };
      setInterval(() => { const s = Object.assign(document.createElement('script'), {src: 'changed.js?' + Date.now()}); s.onload = s.onerror = () => s.remove(); document.head.append(s); }, 700);
    }
    /** faults() measures the page at full size, so lay it out that way for a moment. */
    function faults_here() { const was = stage.style.transform; stage.style.transform = 'none'; const out = faults(); stage.style.transform = was; return out; }
  }
}
