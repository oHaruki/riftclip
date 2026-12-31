// Sidebar, top bar and moving between pages

function put(id, key, ...kids) { const e = $(id); key = JSON.stringify(key); if (e.dataset.key !== key) { e.dataset.key = key; e.replaceChildren(...kids); } }
function frame(running) {
  const { game: g, youtube: y, config: c } = state, line = uploadLine(), busy = line !== 'All uploaded';
  $('rec').classList.toggle('live', g.active);
  if (g.active) put('rec', ['live', running], el('span', { className: 'dot' }), el('span', { className: 'num' }, `Recording ${running}`));
  else put('rec', g.busy || 'idle', icon('game'), g.busy || 'Waiting for a match');
  put('hot', [c.hotkey, c.hotkey_seconds], el('span', { className: 'key', textContent: c.hotkey }), `Clip ${c.hotkey_seconds} s`);
  put('long', c.record_match, el('span', { className: 'key' + (c.record_match ? ' on' : ''), textContent: c.record_match ? 'On' : 'Off' }), 'Full match');
  put('yt', [y.channel, y.client, line], y.channel ? el('div', { className: 'channel' }, icon(busy ? 'up' : 'cloud'), el('span', { textContent: y.channel.title }), el('span', { className: 'dim', textContent: line }))
    : connectButton());
  sidebar();
  const { version, update, updating, error } = state.app;
  put('update', [update, updating], update ? el('button', { className: 'go', disabled: !!updating, title: `riftclip ${update} is available, you have ${version}`, onclick: act(async () => { const { page } = await post('/api/update'); toast(page ? 'The download page opens in your browser' : 'riftclip restarts by itself when it is done'); refresh(); }) }, icon('down2'), el('span', { className: 'name num' }, updating || `Update to ${update}`, el('small', { textContent: updating ? `Version ${update}` : `You have ${version}` }))) : '');
  const failed = y.error || g.error || error, note = failed || (!y.client && page !== 'guide' ? 'YouTube is not set up yet. Until then your videos stay on this PC.' : '');
  $('note').hidden = !note; $('noteText').textContent = note; $('dismiss').hidden = !failed; $('how').hidden = !!failed;
  $('prev').disabled = !past.length; $('fwd').disabled = !future.length;
}
function sidebar() {
  const at = page === 'library' ? filter.who ? `who:${filter.who}` : filter.of ? `of:${filter.of}` : filter.type : page, key = [at, state.version, ddragon].join();
  if (sidebar.key === key) return;
  sidebar.key = key;
  const all = state.clips, by = name => { const m = new Map(); for (const c of all) if (name(c)) m.set(name(c), [...m.get(name(c)) || [], c]); return [...m].sort((a, b) => b[1].length - a[1].length); };
  const link = (key, symbol, name, count, onclick) => el('button', { className: 'go', 'data-go': key, title: name, onclick }, symbol, el('span', { className: 'name', textContent: name }), count == null ? '' : el('span', { className: 'count num', textContent: count }));
  const list = more => () => go('library', { filter: more });
  put('links', all.map(c => [c.kind === 'match', c.fav]), link('home', icon('home'), 'Home', null, () => go('home')), ...Object.entries(VIEWS).map(([type, [name, glyph]]) => link(type, icon(glyph), name, all.filter(c => typed(c, type)).length, list({ type }))));
  put('bottom', 1, link('settings', icon('gear'), 'Settings', null, () => go('settings')));
  const games = by(gameOf), champs = by(c => c.champion);
  put('groups', [games.map(([k, l]) => [k, l.length, l[0].id]), champs.map(([k, l]) => [k, l.length]), ddragon],
    ...games.length ? [el('h3', { textContent: 'Games' }), ...games.map(([k, l]) => link(`of:${k}`, el('img', { alt: '', src: `/thumb/${l[0].id}` }), gameName(l[0]), l.length, list({ of: k })))] : [],
    ...champs.length ? [el('h3', { textContent: 'Champions' }), ...champs.map(([k, l]) => link(`who:${k}`, face(l[0].champion_key || k) || icon('game'), k, l.length, list({ who: k })))] : []);
  for (const b of document.querySelectorAll('nav [data-go]')) b.dataset.go === at ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current');
}
function draw(force) {
  if (!state) return;
  const { game: g, youtube: y, clips } = state, running = g.active ? time(Date.now() / 1000 - g.started) : '';
  frame(running);
  // things that move all the time get updated in place, the rest is only rebuilt when it changed
  queueMicrotask(() => { if ($('liveTime')) $('liveTime').textContent = running; });
  const key = JSON.stringify([page, game, state.version, ddragon, y.channel, y.client, g.active, g.champion, g.mode, g.active && g.kda, state.config.hotkey]);
  if (!force && key === drawn) {
    for (const c of clips) {
      if (c.state !== 'uploading') continue;
      for (const e of document.querySelectorAll(`[data-prog="${c.id}"]`)) e.style.transform = `scaleX(${c.progress})`;
      for (const e of document.querySelectorAll(`[data-status="${c.id}"]`)) e.textContent = status(c);
      if (page === 'watch' && c.id === video) stateLine(c);
    }
    return;
  }
  drawn = key;
  document.body.classList.toggle('slim', page === 'watch' || innerWidth < 1100); if (page !== 'library') choosing = false;
  $('page').classList.toggle('watch', page === 'watch'); document.querySelector('main').classList.toggle('fixed', page === 'watch');
  picked();
  if (page === 'settings') { if ($('form')?.dataset.channel !== (y.channel?.id || '')) $('page').replaceChildren(settings()); return; }
  if (page === 'guide') { if ($('guide')?.dataset.key !== guideKey()) $('page').replaceChildren(guide()); return; }
  ({ watch, home, library })[page]();
}
function uploadLine() {
  const n = state.clips.filter(c => c.approved && ['ready', 'uploading'].includes(c.state)).length;
  return n ? `${words(n, 'video', 'videos')} queued` : 'All uploaded';
}
const connect = act(async () => { await post('/api/connect'); toast('Continue in your browser'); });
const here = () => ({ page, game, video, filter: { ...filter }, limit, scroll: document.querySelector('main').scrollTop });
function show(to) {
  if ($('theater')?.classList.contains('full')) fullscreen(false);
  ({ page, game = null, video = null, limit = BATCH } = to); filter = { ...PLAIN, ...to.filter };
  chosen.clear(); choosing = false; if ($('q').value !== filter.q) $('q').value = filter.q;
  const p = $('page'); p.replaceChildren(); p.classList.remove('enter'); void p.offsetWidth; p.classList.add('enter');
  draw(true);
  document.querySelector('main').scrollTop = to.scroll || 0;
}
function go(to, more = {}) {
  if (to !== page || JSON.stringify({ ...PLAIN, ...more.filter }) !== JSON.stringify(filter)) { past.push(here()); future.length = 0; }
  show({ page: to, ...more });
}
function travel(from, to) { if (from.length) { to.push(here()); position = 0; show(from.pop()); } }
function gone() { past.length ? show(past.pop()) : show({ page: 'home' }); }  // what was shown here does not exist any more
$('prev').append(icon('back')); $('fwd').append(icon('fwd')); $('find').prepend(icon('search'));
$('prev').onclick = () => travel(past, future); $('fwd').onclick = () => travel(future, past); $('brand').onclick = () => go('home');
addEventListener('mouseup', e => { if (e.button === 3) travel(past, future); if (e.button === 4) travel(future, past); });
addEventListener('resize', () => document.body.classList.toggle('slim', page === 'watch' || innerWidth < 1100));
function search() {
  const q = $('q').value;
  if (page === 'library') { filter.q = q; limit = BATCH; draw(true); document.querySelector('main').scrollTop = 0; } else if (q.trim()) go('library', { filter: { q } });
}
$('q').oninput = () => { if (page !== 'watch') search(); };  // typing must not stop a running video, Enter does
$('q').onkeydown = e => { if (e.key === 'Enter') search(); if (e.key === 'Escape') { e.target.value = ''; if (page === 'library') search(); e.target.blur(); } };
$('hot').onclick = () => { part = 'clips'; go('settings'); };
$('long').onclick = act(async () => { await post('/api/config', { record_match: !state.config.record_match }); await refresh(); toast(state.config.record_match ? 'Full matches are recorded from the next match on' : 'Only highlights are recorded from the next match on'); if (page === 'settings') show(here()); });
$('how').onclick = () => go('guide');
$('dismiss').onclick = act(async () => { await post('/api/dismiss'); refresh(); });
