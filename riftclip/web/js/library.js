// Library: everything ever recorded

const typed = (c, type) => type === 'all' || (type === 'fav' ? !!c.fav : (c.kind === 'match') === (type === 'match'));
const month = c => { const d = new Date(c.created * 1000); return `${d.getFullYear()}-${d.getMonth()}`; };
const ratio = c => { const [k, d, a] = (c.kda || '').split('/').map(Number); return a == null ? -1 : (k + a) / Math.max(1, d); };
const SORTS = { new: ['Newest first', (a, b) => b.created - a.created], old: ['Oldest first', (a, b) => a.created - b.created], long: ['Longest first', (a, b) => b.duration - a.duration], kda: ['Best KDA', (a, b) => ratio(b) - ratio(a)], views: ['Most views', (a, b) => b.views - a.views] };
const texts = new WeakMap(), made = new WeakMap();
function searchable(c) {  // what the search looks at
  const today = new Date().toDateString(); let t = texts.get(c);
  if (t?.today !== today) texts.set(c, t = { today, text: [c.title, c.champion, c.mode, c.label, c.kda, gameName(c), outcome(c.result), date(c.created), format.full(c.created)].join(' ').toLowerCase() });
  return t.text;
}
function reuse(c, short) {  // cards of finished videos are used again, the rest depends on uploads and matches
  if (c.state !== 'online') return (layout === 'list' ? row : card)(c, short);
  const key = [layout, short, siblings.get(c.game_id), ddragon, new Date().toDateString()].join(), old = made.get(c);
  if (old?.key === key) return old.node;
  const node = (layout === 'list' ? row : card)(c, short); made.set(c, { key, node }); return node;
}
const measure = grid => { const h = grid.firstElementChild?.offsetHeight; if (h) $('page').style.setProperty('--tall', `${h}px`); };  // the first card is always laid out, all are equally tall
const sizing = new ResizeObserver(([e]) => measure(e.target));
let more = null;
function library() {
  const base = state.clips.filter(c => typed(c, filter.type)), count = (list, name) => { const m = new Map(); for (const c of list) m.set(name(c), (m.get(name(c)) || 0) + 1); return m; };
  const has = filter.of ? base.filter(c => raid(c) === (filter.of === 'tarkov')) : base;
  const pick = (name, any, options, label = k => k) => {
    if (!options.has(filter[name])) filter[name] = '';
    if (options.size < 2 && !filter[name]) return '';
    const s = el('select', { 'aria-label': any, className: filter[name] ? 'set' : '', onchange() { filter[name] = this.value; limit = BATCH; draw(true); } }, new Option(any, ''), ...[...options].map(([k, n]) => new Option(`${label(k)} (${n})`, k)));
    s.value = filter[name]; return s;
  };
  const byCount = m => new Map([...m].sort((a, b) => b[1] - a[1]));
  const selects = [pick('of', 'All games', count(base, c => raid(c) ? 'tarkov' : 'lol'), k => k === 'tarkov' ? 'Escape from Tarkov' : 'League of Legends'), pick('who', filter.of === 'tarkov' ? 'All maps' : filter.of === 'lol' || !base.some(raid) ? 'All champions' : 'All champions and maps', byCount(count(has, titled))),
    filter.type === 'match' ? '' : pick('kind', 'All kinds', byCount(count(has, c => c.kind)), k => k === 'match' ? 'Full match' : KINDS[k] || k),
    pick('month', 'Any time', count(has, month), k => { const [y, m] = k.split('-'); return new Date(y, m).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' }); })];
  const terms = filter.q.toLowerCase().split(/\s+/).filter(Boolean);
  const list = has.filter(c => (!filter.who || titled(c) === filter.who) && (!filter.kind || c.kind === filter.kind) && (!filter.month || month(c) === filter.month)
    && (!terms.length || (t => terms.every(w => t.includes(w)))(searchable(c)))).sort(SORTS[filter.sort][1]);
  queue = list.map(c => c.id);
  const minutes = Math.round(list.reduce((n, c) => n + c.duration, 0) / 60), length = minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} min` : `${minutes} min`;
  const sort = el('select', { 'aria-label': 'Order', onchange() { filter.sort = this.value; limit = BATCH; draw(true); } }, ...Object.entries(SORTS).map(([k, [t]]) => new Option(t, k))); sort.value = filter.sort;
  const look = (kind, name) => el('button', { className: 'square', title: name, 'aria-label': name, 'aria-pressed': String(layout === kind), onclick: () => { localStorage.layout = layout = kind; draw(true); } }, icon(kind));
  const narrowed = filter.q || filter.of || filter.who || filter.kind || filter.month;
  const bar = el('div', { className: 'toolbar' }, el('div', { className: 'title' }, el('h1', { textContent: filter.q ? `Results for “${filter.q.trim()}”` : filter.who && filter.type === 'all' ? filter.who : filter.of && filter.type === 'all' ? gameName({ game: filter.of }) : VIEWS[filter.type][0] }), el('span', { className: 'dim num', textContent: list.length ? `${words(list.length, 'video', 'videos')}, ${length}` : '' })),
    ...selects, narrowed ? el('button', { className: 'bare', onclick: () => go('library', { filter: { type: filter.type, sort: filter.sort } }) }, icon('close'), 'Clear filters') : '', el('span', { className: 'push' }), sort, el('div', { className: 'views' }, look('grid', 'Large pictures'), look('list', 'List')));
  const box = el('div'), days = ['new', 'old'].includes(filter.sort), perDay = count(list, c => date(c.created));
  let drawnTo = 0, last = null, into = null;
  const fill = to => {
    for (const c of list.slice(drawnTo, to)) {
      const d = days ? date(c.created) : '';
      if (d !== last) { last = d; if (d) box.append(el('div', { className: 'daybar' }, el('h2', { textContent: d }), el('span', { className: 'dim num', textContent: words(perDay.get(d), 'video', 'videos') }))); box.append(into = el('div', { className: layout === 'list' ? 'rows' : 'grid' })); }
      into.append(reuse(c, days));
    }
    drawnTo = to;
  };
  fill(limit);
  const end = el('div', { style: 'height:1px' });
  redraw(bar, list.length ? box : narrowed ? el('p', { className: 'hint', textContent: 'No video matches these filters.' }) : filter.type === 'clip' ? hint() : el('p', { className: 'hint', textContent: filter.type === 'fav' ? 'Nothing here yet. The heart on a video puts it here.' : 'Nothing recorded yet. Start a match and it shows up here by itself.' }), end);
  // the next videos are added shortly before the end comes into view
  more?.disconnect();
  more = new IntersectionObserver(seen => { if (seen.at(-1).isIntersecting && limit < list.length) { limit += BATCH; fill(limit); picked(); more.unobserve(end); more.observe(end); } }, { root: document.querySelector('main'), rootMargin: '900px' });
  more.observe(end); sizing.disconnect(); const first = box.querySelector('.grid, .rows'); if (first) { measure(first); sizing.observe(first); } picked();
}
