// What can be done with a video, one or many

async function love(list, on) { for (const c of list) await post(`/api/clip/${c.id}/fav`, { on }); await refresh(); }
function confirmed(b, name, ask, run) {  // second click confirms
  let armed = 0;
  b.replaceChildren(icon('bin'), name);
  b.onclick = act(async () => {
    if (!armed) { armed = setTimeout(() => { armed = 0; b.classList.remove('armed'); b.replaceChildren(icon('bin'), name); }, 4000); b.classList.add('armed'); b.replaceChildren(icon('bin'), ask); return; }
    clearTimeout(armed); armed = 0; await run();
  });
  return b;
}
function menu(c, x, y) {
  const m = $('menu'), item = (glyph, text, run) => el('button', { role: 'menuitem', onclick: () => { m.hidePopover(); run(); } }, icon(glyph), text);
  m.replaceChildren(...[item('play', 'Watch', () => open(c.game_id, c.id)), item(c.fav ? 'loved' : 'heart', c.fav ? 'Remove from favourites' : 'Add to favourites', act(() => love([c], !c.fav))),
    online(c) && item('link', 'Copy link', act(() => copyLink(c))), online(c) && item('out', 'Open on YouTube', act(() => post(`/api/clip/${c.id}/open`))),
    (c.state === 'error' || (c.state === 'ready' && !c.approved)) && item('up', c.state === 'error' ? 'Upload again' : 'Upload', act(async () => { await post(`/api/clip/${c.id}/upload`); refresh(); })),
    page === 'library' && item('tick', 'Select', () => choose(c)),
    confirmed(el('button', { className: 'danger', role: 'menuitem' }), 'Delete', online(c) ? 'Delete on YouTube too?' : 'Really delete?', async () => { m.hidePopover(); await post(`/api/clip/${c.id}/delete`); toast('Deleted'); refresh(); })].filter(Boolean));
  m.showPopover();
  m.style.left = `${Math.max(8, Math.min(x, innerWidth - m.offsetWidth - 8))}px`; m.style.top = `${Math.max(8, Math.min(y, innerHeight - m.offsetHeight - 8))}px`;
}
const chosen = new Set(); let choosing = false, anchor = null;
function choose(c, range) {
  const a = queue.indexOf(anchor), b = queue.indexOf(c.id);
  if (range && a >= 0 && b >= 0) for (const id of queue.slice(Math.min(a, b), Math.max(a, b) + 1)) chosen.add(id);
  else if (!chosen.delete(c.id)) chosen.add(c.id);
  anchor = c.id; choosing = chosen.size > 0; picked();
}
function unpick() { chosen.clear(); choosing = false; picked(); }
function picked() {
  const list = state.clips.filter(c => chosen.has(c.id)), n = list.length, bar = $('picked');
  for (const id of chosen) if (!list.some(c => c.id === id)) chosen.delete(id);
  if (!n) choosing = false;
  $('page').classList.toggle('choosing', choosing);
  for (const e of document.querySelectorAll('[data-card]')) e.classList.toggle('chosen', chosen.has(e.dataset.card));
  bar.hidden = !choosing; if (!choosing) { delete bar.dataset.key; return; }
  const loved = list.every(c => c.fav), links = list.filter(online);
  put('picked', list.map(c => [c.id, c.fav, c.state]), el('span', { className: 'num', textContent: `${n} selected` }),
    el('button', { onclick: () => { for (const id of queue) chosen.add(id); picked(); }, hidden: n >= queue.length }, `Select all ${queue.length}`),
    el('button', { onclick: act(() => love(list, !loved)) }, icon(loved ? 'loved' : 'heart'), loved ? 'Unfavourite' : 'Favourite'),
    el('button', { hidden: !links.length, onclick: act(async () => { await navigator.clipboard.writeText(links.map(c => `https://youtu.be/${c.youtube_id}`).join('\n')); toast(`${words(links.length, 'link', 'links')} copied`); }) }, icon('link'), 'Copy links'),
    confirmed(el('button', { className: 'danger' }), 'Delete', links.length ? `Delete ${n}, on YouTube too?` : `Really delete ${n}?`, async () => {
      let done = 0;
      try { for (const c of list) { toast(`Deleting ${done + 1} of ${n}`); await post(`/api/clip/${c.id}/delete`); chosen.delete(c.id); done++; } toast(`${words(done, 'video', 'videos')} deleted`); } finally { await refresh(); picked(); }
    }),
    el('button', { className: 'square', title: 'Cancel (Esc)', 'aria-label': 'Cancel selection', onclick: unpick }, icon('close')));
}
function hint() {
  const on = Object.entries(TRIGGERS).filter(([k]) => state.config.triggers[k]).map(([, t]) => t);
  return el('p', { className: 'hint' }, 'No highlights yet. ', on.length ? `riftclip cuts these by itself: ${on.join(', ')}. ` : '', 'Press ', el('span', { className: 'key', textContent: state.config.hotkey }), ` during a match to save the last ${state.config.hotkey_seconds} seconds.`);
}
function start() {
  return el('div', { className: 'start' }, icon('game'), el('h1', { textContent: 'Start a match' }), el('p', { className: 'hint' }, 'riftclip records by itself and uploads everything to your YouTube channel afterwards. Press ', el('span', { className: 'key', textContent: state.config.hotkey }), ` to save the last ${state.config.hotkey_seconds} seconds.`),
    state.youtube.channel ? '' : el('button', { className: 'primary', textContent: 'Connect YouTube', disabled: !state.youtube.client, onclick: connect }));
}
