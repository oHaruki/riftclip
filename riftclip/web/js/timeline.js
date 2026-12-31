// Artwork, League symbols and the timeline

const champId = name => roster[plain(name)] || '';
function face(name) { const id = champId(name); return ddragon && id ? el('img', { alt: '', src: `${DD}${ddragon}/img/champion/${id}.png` }) : ''; }
function art(c, kind = 'centered') {
  const id = champId(c.champion_key) || champId(c.champion), thumb = c.id ? `/thumb/${c.id}` : '';
  if (!id && !thumb) return null;
  return el('img', { alt: '', src: id ? `${DD}img/champion/${kind}/${id}_0.jpg` : thumb, onerror() { const next = [`${DD}img/champion/splash/${id}_0.jpg`, thumb].slice(this.src.includes('/centered/') ? 0 : 1)[0]; if (next && !this.src.endsWith(next)) this.src = next; else this.remove(); } });
}
function symbol(kind, text = '') {
  if (kind === 'mark') return icon('flag');
  if (kind === 'objective') {
    const name = OBJECTIVES.find(([word]) => text.startsWith(word))[1], team = text.endsWith('enemy team') ? 200 : 100;  // blue is yours, red is theirs
    return el('img', { className: 'sym', alt: '', src: `${CD}rcp-fe-lol-match-history/global/default/${name}-${team}.png` });
  }
  const s = el('span', { className: `sym c-${kind}` }); s.style.webkitMaskImage = s.style.maskImage = `url("${SYMBOLS[kind]}")`; return s;
}
function chip(e, tag = 'span', props = {}) { const s = symbol(e.kind, e.text); s.classList.remove(`c-${e.kind}`); return el(tag, { className: `chip ${e.kind}`, ...props }, s, e.times ? el('b', { textContent: `${e.times}x` }) : ''); }
function score(kda, ...more) {
  const n = (kda || '').split('/');
  return el('div', { className: 'score num' }, ...n.length === 3 ? ['kill', 'death', 'assist'].map((k, i) => el('span', { title: ['Kills', 'Deaths', 'Assists'][i] }, symbol(k), n[i])) : [], ...more);
}
function about([at, kind, text]) {  // who was involved
  const who = text.match(/^(?:Kill: |Assist: |Died to |\w+ kill: )(.+)$/)?.[1] || '', times = { 'Double kill': 2, 'Triple kill': 3, 'Quadra kill': 4, 'Penta kill': 5 }[text.split(':')[0]];
  return { at, kind, who, times, text, say: { kill: 'Kill', assist: 'Assist', death: 'Death' }[kind] || text.split(':')[0] };
}
const LEAD = 8;  // seconds shown before a moment
const early = at => Math.max(0, at - LEAD);
function timeline(c, pick, ruler) {
  const events = c.events.map(about), flat = !events.length, R = ruler ? 26 : 0, reach = flat ? 14 : 36, mid = R + reach, H = mid + (flat ? 10 : reach);
  const tip = el('div', { className: 'tip num' }), ghost = el('div', { className: 'ghost' }), lines = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), ticks = el('div');
  const spot = (x, y, ...kids) => { tip.replaceChildren(...kids); tip.classList.add('on'); tip.classList.toggle('plain', kids.length === 1); const half = tip.offsetWidth / 2, w = root.clientWidth; tip.style.left = `${Math.max(half, Math.min(w - half, x))}px`; tip.style.top = `${y}px`; };
  const quiet = () => { tip.classList.remove('on'); ghost.classList.remove('on'); };
  const items = events.map(e => {
    const low = ['death', 'objective'].includes(e.kind), enter = () => { ghost.classList.remove('on'); spot(b.x, b.y - 22, face(e.who), el('div', {}, [e.say, e.who].filter(Boolean).join(' ')), el('span', { textContent: time(e.at) })); };
    const b = chip(e, 'button', { 'data-mark': e.at, 'aria-label': `${time(e.at)} ${e.text}`, onclick: ev => { ev.stopPropagation(); pick(early(e.at)); }, onpointerdown: ev => ev.stopPropagation(), onpointermove: ev => ev.stopPropagation(), onmouseenter: enter, onfocus: enter, onmouseleave: quiet, onblur: quiet });
    return Object.assign(b, { at: e.at, low, size: e.kind === 'assist' ? 22 : 28 });
  });
  const axis = el('div', { className: 'axis' }, el('div', { className: 'fill' })), root = el('div', { className: 'tl' }, ticks, lines, axis, ghost, ...items, tip);
  root.style.height = `${H}px`; axis.style.top = `${mid}px`;
  const where = e => { const r = root.getBoundingClientRect(); return Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)); };
  root.onpointerdown = e => { root.setPointerCapture(e.pointerId); pick(where(e) * c.duration); };
  root.onpointermove = e => { const at = where(e), x = at * root.clientWidth; ghost.style.left = `${x}px`; ghost.classList.add('on'); spot(x, ruler ? 2 : mid - 10, time(at * c.duration)); if (e.buttons && ruler) pick(at * c.duration); };
  root.onpointerleave = quiet;
  // symbols keep their order and slide apart; a thin line leads back to the exact second
  new ResizeObserver(() => {
    const w = root.clientWidth, made = [];
    if (!w) return;
    for (const low of [false, true]) {
      const lane = items.filter(i => i.low === low), squeeze = Math.min(1, w / lane.reduce((n, i) => n + i.size + 4, 1)), room = (a, b) => ((a.size + b.size) / 2 + 4) * squeeze;
      lane.forEach((i, n) => { i.want = i.at / c.duration * w; i.x = Math.max(i.size / 2, i.want, n ? lane[n - 1].x + room(lane[n - 1], i) : 0); });
      for (let n = lane.length - 1; n >= 0; n--) lane[n].x = Math.min(lane[n].x, n === lane.length - 1 ? w - lane[n].size / 2 : lane[n + 1].x - room(lane[n], lane[n + 1]));
      for (const i of lane) {
        i.y = low ? mid + 21 : mid - 21; i.style.left = `${i.x}px`; i.style.top = `${i.y}px`;
        const line = document.createElementNS(lines.namespaceURI, 'line');
        for (const [k, v] of Object.entries({ x1: i.want, y1: mid, x2: i.x, y2: i.y })) line.setAttribute(k, v);
        made.push(line);
      }
    }
    lines.replaceChildren(...made);
    if (ruler) {
      const step = [2, 5, 10, 30, 60, 120, 300, 600, 1200].find(s => c.duration / s * 74 < w) || 3600, marks = [];
      for (let n = 0; n * step / 4 < c.duration; n++) {
        const at = n * step / 4, x = at / c.duration * w, big = n % 4 === 0, t = el('div', { className: 'tick num' + (big ? '' : ' small'), textContent: big && w - x > 34 ? time(at) : '' });
        t.style.left = `${x}px`; marks.push(t);
      }
      ticks.replaceChildren(...marks);
    }
  }).observe(root);
  return root;
}
function redraw(...nodes) {  // keep the keyboard focus across refreshes
  const id = document.activeElement?.dataset?.id;
  $('page').replaceChildren(...nodes.flat().filter(Boolean));
  if (id) $('page').querySelector(`[data-id="${id}"]`)?.focus({ preventScroll: true });
}
const shelf = (title, ...more) => el('div', { className: 'bar' }, el('h2', { textContent: title }), ...more);
const grid = cards => el('div', { className: 'grid' }, ...cards);
