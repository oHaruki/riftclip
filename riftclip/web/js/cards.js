// A video as a card or as a row of the list

const online = c => c.youtube_id && c.state !== 'missing';
function badge(c) { return ['online', 'processing'].includes(c.state) ? '' : el('span', { className: 'tag' + (bad(c) ? ' bad' : ''), 'data-status': c.id, textContent: c.state === 'error' ? 'Upload failed' : status(c) }); }
function progress(c) { if (c.state !== 'uploading') return ''; const b = el('div', { className: 'prog', 'data-prog': c.id }); b.style.transform = `scaleX(${c.progress})`; return b; }
// a renamed match shows its new name, the automatic one would only repeat what the card says anyway
const automatic = c => c.kind === 'match' && c.title.startsWith(league(c) ? `${c.champion} ${c.mode}` : `${titled(c)},`);
const named = c => automatic(c) ? titled(c) : c.title;
const picture = c => el('img', { src: `/thumb/${c.id}`, alt: '', loading: 'lazy', onerror() { const a = c.kind === 'match' && art(c); a ? this.replaceWith(a) : this.remove(); } });
function hover(c, pic) {  // highlights play while the mouse is on them
  if (c.kind === 'match') return {};
  let wait;
  const leave = () => { clearTimeout(wait); pic.querySelector('video')?.remove(); };
  return { onmouseleave: leave, onmouseenter() { leave(); wait = setTimeout(() => pic.querySelector('img')?.after(el('video', { src: `/preview/${c.id}`, muted: true, loop: true, autoplay: true, onerror() { this.remove(); } })), 150); } };
}
function controls(c) {
  return [el('button', { className: 'hit', 'data-id': c.id, 'aria-label': `Watch ${named(c)}`, onclick: e => choosing || ((e.ctrlKey || e.shiftKey) && page === 'library') ? choose(c, e.shiftKey) : open(c.game_id, c.id) }),
    page === 'library' ? el('button', { className: 'pick', 'aria-label': `Select ${named(c)}`, onclick: e => choose(c, e.shiftKey) }, icon('tick')) : '',
    el('div', { className: 'tools' }, el('button', { title: 'More', 'aria-label': 'More', 'aria-haspopup': 'menu', onclick: e => { const r = e.currentTarget.getBoundingClientRect(); menu(c, r.right, r.bottom + 4); } }, icon('more')),
      el('button', { className: c.fav ? 'loved' : '', title: c.fav ? 'Remove from favourites' : 'Add to favourites', 'aria-label': 'Favourite', 'aria-pressed': String(!!c.fav), onclick: act(() => love([c], !c.fav)) }, icon(c.fav ? 'loved' : 'heart')))];
}
function frameOf(c, tag, className, pic, ...kids) {
  const e = el(tag, { className: className + (chosen.has(c.id) ? ' chosen' : ''), 'data-card': c.id, oncontextmenu: ev => { ev.preventDefault(); if (!choosing) menu(c, ev.clientX, ev.clientY); }, ...hover(c, pic) }, ...kids);
  if (page === 'watch' && video === c.id) e.setAttribute('aria-current', 'true');
  return e;
}
const extras = c => { const n = c.kind === 'match' ? siblings.get(c.game_id) : 0; return n ? words(n, 'highlight', 'highlights') : ''; };
function card(c, short) {  // short: the day is already in the heading above
  const pic = el('div', { className: 'pic' }, picture(c), badge(c), c.kind === 'match' && league(c) ? score(c.kda) : '', el('span', { className: 'len num', textContent: time(c.duration) }), progress(c));
  const facts = [short ? clock(c.created) : day(c.created), titled(c) !== c.mode && c.mode, extras(c), c.views && words(c.views, 'view', 'views')].filter(Boolean);
  return frameOf(c, 'article', 'card', pic, pic, el('div', { className: 'body' }, el('h3', {}, face(c.champion_key || c.champion), el('span', { textContent: named(c), title: c.title }), c.result ? el('b', { className: c.result, textContent: outcome(c.result) }) : ''),
    el('div', { className: 'meta' }, ...facts.map(f => el('span', { className: 'num', textContent: f })))), ...controls(c));
}
function row(c, short) {
  const pic = el('div', { className: 'pic' }, picture(c), progress(c));
  return frameOf(c, 'div', 'row', pic, pic, el('div', { style: 'min-width:0' }, el('h3', {}, face(c.champion_key || c.champion), el('span', { textContent: named(c), title: c.title }), c.result ? el('b', { className: c.result, textContent: outcome(c.result) }) : ''), el('small', { textContent: [c.kind === 'match' ? '' : c.label, titled(c) !== c.mode || c.kind !== 'match' ? c.mode : '', extras(c)].filter(Boolean).join(', ') })),
    league(c) ? score(c.kda) : el('span'), el('span', { className: 'cell num', textContent: time(c.duration) }), el('span', { className: 'cell num seen' + (bad(c) ? ' bad' : ''), 'data-status': c.id, title: status(c), textContent: status(c) }), el('span', { className: 'cell num', textContent: short ? clock(c.created) : format.short(c.created) }), ...controls(c));
}
