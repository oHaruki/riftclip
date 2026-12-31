// Match page and player controls

let shownVideo = '', position = 0, playing = false, fightsOnly = false, settle = 0, fresh = false, rate = 1, tab = 'moments';
let volume = Number(localStorage.volume ?? 100), muted = localStorage.muted === '1';
async function copyLink(c) { await navigator.clipboard.writeText(`https://youtu.be/${c.youtube_id}`); toast('Link copied'); }
function open(gameId, videoId, at = 0) {
  if (page !== 'library' && page !== 'watch') { const full = state.clips.find(c => c.id === videoId)?.kind === 'match'; queue = state.clips.filter(c => (c.kind === 'match') === full).map(c => c.id); }
  position = at; playing = true; rate = 1; shownVideo = '';
  if (page === 'watch' && game === gameId) { video = videoId; $('player').dataset.source = ''; draw(true); }
  else { tab = 'moments'; go('watch', { game: gameId, video: videoId }); }
}
function step(dir) {  // the next video of the list this one was opened from
  const list = queue.filter(id => state.clips.some(c => c.id === id)), next = state.clips.find(c => c.id === list[list.indexOf(video) + dir]);
  if (!next || !list.includes(video)) return;
  position = 0; playing = true; rate = 1; shownVideo = ''; tab = 'moments'; show({ page: 'watch', game: next.game_id, video: next.id, filter });
}
const current = () => state.clips.find(c => c.id === video);
function stateLine(c) { $('state').textContent = [day(c.created), status(c)].join(', '); $('state').className = bad(c) ? 'bad' : ''; }

function watch() {
  const g = games().find(g => g.id === game);
  if (!g) return gone();
  const c = [g.match, ...g.clips].find(c => c?.id === video) || g.info;
  if (video !== c.id) { video = c.id; shownVideo = ''; }
  if (!$('player')) { shownVideo = ''; buildWatch(g); }
  const source = `${c.id} ${c.state === 'online' ? 'yt' : c.state === 'missing' ? 'none' : 'local'}`;
  if (source !== shownVideo) { const again = shownVideo === '' && $('player').dataset.source === source; shownVideo = source; load(c, again); $('player').dataset.source = source; }
  stateLine(c);
  $('copy').hidden = $('onYt').hidden = !online(c);
  $('upload').hidden = !(c.state === 'error' || (c.state === 'ready' && !c.approved));
  $('fav').replaceChildren(icon(c.fav ? 'loved' : 'heart')); $('fav').classList.toggle('loved', !!c.fav);
  const n = queue.indexOf(c.id); $('newer').disabled = n < 1; $('older').disabled = n < 0 || n === queue.length - 1;
  side(g, c);
}
function side(g, c) {
  if (!g.match) tab = 'videos';
  $('tabs').replaceChildren(...[['moments', 'Moments', g.match], ['videos', g.clips.length ? `Highlights ${g.clips.length}` : 'Highlights', true]].filter(t => t[2]).map(([k, t]) => el('button', { 'aria-pressed': String(tab === k), textContent: t, onclick: () => { tab = k; side(g, current()); } })));
  const m = g.match, all = [m, ...g.clips].filter(Boolean);
  $('list').replaceChildren(...(tab === 'videos' ? g.clips.length ? all.map(c => card(c)) : [el('p', { className: 'hint', textContent: `No highlights from this match. Press ${state.config.hotkey} in game to save one yourself.` })]
    : m.events.length ? m.events.map(about).map(e => el('button', { className: 'ev', 'data-at': e.at, onclick: () => c.id === m.id ? seek(early(e.at)) : open(g.id, m.id, early(e.at)) },
      el('span', { className: 't num', textContent: time(e.at) }), chip(e), e.who ? face(e.who) : '', e.who ? el('span', { className: 'word' }, el('b', { textContent: e.who })) : el('span', { className: 'word wide' }, el('b', { textContent: e.text }))))
      : [el('p', { className: 'hint', textContent: league(m) ? 'Nothing happened in this match.' : `No markers in this video. Press ${state.config.hotkey} after a fight to set one.` })]));
  lit = null; head(position);
}

function buildWatch(g) {
  const c = g.info;
  let armed = 0;
  const changed = () => { const v = current(); $('save').hidden = !$('title').value.trim() || ($('title').value === v.title && $('privacy').value === v.privacy); };
  const knob = (id, name, title, onclick, ...more) => el('button', { id, className: 'square', title, 'aria-label': title, onclick }, icon(name), ...more);
  $('page').replaceChildren(
    el('div', { className: 'left' },
      el('div', { className: 'top' }, el('button', { className: 'bare', onclick: () => past.length ? travel(past, future) : go('home') }, icon('back'), 'Back'),
        el('button', { id: 'newer', className: 'square bare', title: 'Previous video in the list (Shift+P)', 'aria-label': 'Previous video', onclick: () => step(-1) }, icon('up2')), el('button', { id: 'older', className: 'square bare', title: 'Next video in the list (Shift+N)', 'aria-label': 'Next video', onclick: () => step(1) }, icon('down')),
        el('input', { type: 'text', id: 'title', maxLength: 100, 'aria-label': 'Title', title: 'Click to rename', spellcheck: false, oninput: changed }),
        el('button', { id: 'save', className: 'primary', textContent: 'Save', hidden: true, onclick: act(async () => { await post(`/api/clip/${video}/edit`, { title: $('title').value, privacy: $('privacy').value }); $('save').hidden = true; toast('Saved'); refresh(); }) }),
        el('select', { id: 'privacy', 'aria-label': 'Visibility', onchange: changed }, ...Object.entries(PRIVACY).map(([v, t]) => new Option(t, v))),
        knob('fav', 'heart', 'Favourite', act(() => love([current()], !current().fav))),
        knob('onYt', 'out', 'Open on YouTube', act(() => post(`/api/clip/${video}/open`))),
        el('button', { id: 'del', className: 'danger', title: 'Delete', 'aria-label': 'Delete', onclick: act(async () => {  // second click confirms
          const b = $('del'), c = current(), reset = () => { armed = 0; b.classList.remove('armed'); b.replaceChildren(icon('bin')); };
          if (armed !== c.id) { armed = c.id; b.classList.add('armed'); b.replaceChildren(icon('bin'), online(c) ? 'Delete on YouTube too?' : 'Really delete?'); setTimeout(reset, 4000); return; }
          reset(); $('player').replaceChildren(); shownVideo = '';  // lets go of the local file
          await post(`/api/clip/${c.id}/delete`); toast('Deleted'); refresh();
        }) }, icon('bin')),
        el('button', { id: 'upload', className: 'primary', onclick: act(async () => { await post(`/api/clip/${video}/upload`); refresh(); }) }, icon('up'), 'Upload'),
        el('button', { id: 'copy', className: 'primary', onclick: act(() => copyLink(current())) }, icon('link'), 'Copy link')),
      el('div', { id: 'theater', onpointermove: awake }, el('div', { id: 'player' }), el('div', { id: 'shield', hidden: true, onclick: toggle, ondblclick: () => fullscreen() }), el('div', { className: 'deck', id: 'deck', onfocusin: awake },
        el('div', { id: 'seek' }),
        el('div', { className: 'controls' },
          knob('play', 'play', 'Play / pause (space)', toggle), knob('before', 'prev', 'Previous moment (P)', () => moment(-1)), knob('after', 'next', 'Next moment (N)', () => moment(1)),
          el('span', { className: 'num', id: 'now' }), el('span', { className: 'push' }),
          el('button', { id: 'fights', title: 'Skips everything between the fights', onclick: () => { fightsOnly = !fightsOnly; settle = 0; buttons(); if (fightsOnly) { play(true); head(position); } } }, league(c) ? symbol('kill') : icon('flag'), 'Fights only'),
          el('select', { id: 'rate', 'aria-label': 'Speed', onchange() { rate = Number(this.value); tell('setPlaybackRate', rate); } }, ...[0.25, 0.5, 1, 1.5, 2].map(r => new Option(`${r}x`, r))),
          knob('mute', 'sound', 'Sound on / off (M)', () => { muted = !muted; sound(); }),
          el('input', { type: 'range', id: 'volume', min: 0, max: 100, 'aria-label': 'Volume', oninput() { volume = Number(this.value); muted = !volume; sound(); } }),
          knob('full', 'full', 'Full screen (F)', () => fullscreen()))))),
    el('aside', {}, el('div', { className: 'who' }, art(c), el('h2', { textContent: titled(c) }),
      score(c.kda, g.match?.result ? el('span', { className: g.match.result, textContent: outcome(g.match.result) }) : '', el('span', { className: 'dim', textContent: league(c) ? c.mode : c.mode && gameName(c) }))),
      el('div', { className: 'tabs', id: 'tabs' }), el('div', { id: 'list' }), el('div', { id: 'state' })));
}
// the controls lie on the video and fade out while it plays
let idle = 0;
function awake() {
  clearTimeout(idle); $('theater')?.classList.remove('idle');
  idle = setTimeout(() => {
    if (!$('theater')) return;
    if (!playing || $('deck').matches(':hover, :has(:focus-visible)')) awake(); else $('theater').classList.add('idle');
  }, 2500);
}
// YouTube picks the resolution by the size of its player (480p in a normal window), so it is always laid out 2560 wide and shrunk to fit
function fit() {
  const p = $('player'), f = p?.querySelector('iframe'); if (!f || !p.clientHeight) return;
  const k = Math.min(p.clientWidth, p.clientHeight * 16 / 9) / 2560;
  Object.assign(f.style, { width: '2560px', height: `${Math.max(p.clientHeight / k, 1440) + 400}px`, transform: `translate(-50%, -50%) scale(${k})` });
}
const fitting = new ResizeObserver(fit);
function load(c, keepPlayer) {
  const p = $('player');
  if (!keepPlayer || !p.firstElementChild) {
    fresh = true; settle = 0; $('shield').hidden = true;
    // YouTube's own bar is off, ours below controls the video
    const options = { autoplay: Number(playing), controls: 0, disablekb: 1, fs: 0, rel: 0, iv_load_policy: 3, playsinline: 1, enablejsapi: 1, start: Math.floor(position), origin: location.origin };
    if (c.state === 'online') { p.replaceChildren(el('iframe', { src: `https://www.youtube.com/embed/${c.youtube_id}?${new URLSearchParams(options)}`, allow: 'autoplay; encrypted-media; picture-in-picture', referrerPolicy: 'strict-origin-when-cross-origin', title: c.title, onload() { this.contentWindow.postMessage(JSON.stringify({ event: 'listening', id: 1 }), 'https://www.youtube.com'); } })); fitting.disconnect(); fitting.observe(p); fit(); }
    else if (c.state === 'missing') { playing = false; p.replaceChildren('This video was deleted on YouTube.'); }
    else {
      const v = el('video', { src: `/local/${c.id}`, onclick: toggle, ontimeupdate() { head(this.currentTime); }, onplay() { playing = true; buttons(); }, onpause() { playing = false; buttons(); } });
      v.currentTime = position; p.replaceChildren(v); sound(); if (playing) v.play().catch(() => { playing = false; buttons(); });
    }
  }
  $('title').value = c.title; $('privacy').value = c.privacy; $('save').hidden = true;
  $('title').disabled = $('privacy').disabled = c.state === 'missing';
  $('deck').hidden = c.state === 'missing'; $('before').hidden = $('after').hidden = $('fights').hidden = !c.events.length; $('rate').value = rate;
  const bar = timeline(c, seek); bar.append(el('div', { className: 'pin' })); $('seek').replaceChildren(bar);
  buttons(); head(position); awake();
}
let lit = null;
function head(t) {
  if (Date.now() < settle && Math.abs(t - position) > 3) return;  // still reporting from before the jump
  position = t;
  const c = current(), bar = $('seek')?.firstElementChild;
  if (!bar || !c) return;
  const part = Math.min(1, t / c.duration);
  bar.querySelector('.fill').style.transform = `scaleX(${part})`; bar.querySelector('.pin').style.left = `${part * 100}%`;
  $('now').replaceChildren(time(t), el('span', { textContent: ` / ${time(c.duration)}` }));
  const tail = e => e[1] === 'mark' ? state.config.hotkey_seconds - LEAD + 2 : 4;  // a marker covers its whole clip
  if (fightsOnly && playing && Date.now() > settle && c.events.length) {
    const fights = c.events.filter(e => e[1] !== 'objective');
    if (!fights.some(e => early(e[0]) - .5 <= t && t <= e[0] + tail(e))) { const next = fights.find(e => early(e[0]) > t)?.[0]; return next == null ? play(false) : seek(early(next)); }
  }
  const at = c.events.findLast(e => early(e[0]) - .5 <= t && t < e[0] + 15)?.[0] ?? '';
  if (lit === video + at) return;
  lit = video + at;
  for (const e of document.querySelectorAll('.ev[aria-current], .tl .chip[aria-current]')) e.removeAttribute('aria-current');
  bar.querySelector(`[data-mark="${at}"]`)?.setAttribute('aria-current', 'true');
  const row = document.querySelector(`.ev[data-at="${at}"]`), box = $('list');
  if (row) { row.setAttribute('aria-current', 'true'); box.scrollTo({ top: row.offsetTop - box.offsetTop - box.clientHeight / 2 + 20, behavior: 'smooth' }); }
}
function tell(func, ...args) {
  const v = $('player')?.firstElementChild;
  if (v?.tagName === 'IFRAME') v.contentWindow.postMessage(JSON.stringify({ event: 'command', func, args }), 'https://www.youtube.com');
  else if (v?.tagName === 'VIDEO') ({ playVideo: () => v.play().catch(() => {}), pauseVideo: () => v.pause(), seekTo: () => v.currentTime = args[0], setPlaybackRate: () => v.playbackRate = args[0], setVolume: () => v.volume = args[0] / 100, mute: () => v.muted = true, unMute: () => v.muted = false })[func]?.();
}
function buttons() {
  if (!$('play')) return;
  if (!playing) awake();
  $('play').replaceChildren(icon(playing ? 'pause' : 'play')); $('mute').replaceChildren(icon(muted ? 'mute' : 'sound'));
  $('volume').value = muted ? 0 : volume; $('full').replaceChildren(icon($('theater').classList.contains('full') ? 'small' : 'full')); $('fights').setAttribute('aria-pressed', String(fightsOnly));
}
function play(on) { playing = on; tell(on ? 'playVideo' : 'pauseVideo'); buttons(); }
function toggle() { play(!playing); }
function sound() { localStorage.volume = volume; localStorage.muted = muted ? '1' : '0'; tell('setVolume', volume); tell(muted ? 'mute' : 'unMute'); buttons(); }
function seek(t) { settle = Date.now() + 1200; position = t; tell('seekTo', t, true); play(true); head(t); }
function moment(dir) {
  const at = current().events.map(e => early(e[0])), to = dir > 0 ? at.find(t => t > position + 2) : at.findLast(t => t < position - 3);
  if (to != null) seek(to);
}
async function fullscreen(on = !$('theater').classList.contains('full')) {
  $('theater').classList.toggle('full', on); buttons();
  if (window.pywebview) await window.pywebview.api.fullscreen(on);
  else if (on) document.documentElement.requestFullscreen().catch(() => {});
  else if (document.fullscreenElement) document.exitFullscreen();
}
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement) { $('theater')?.classList.remove('full'); buttons(); } });
addEventListener('keydown', e => {
  if (page !== 'watch' || e.ctrlKey || e.altKey || e.metaKey || $('deck').hidden || e.target.matches('input:not([type=range]), select')) return;
  if (e.key === ' ' && e.target.matches('button')) return;
  if (e.shiftKey && 'NP'.includes(e.key)) { e.preventDefault(); return step(e.key === 'N' ? 1 : -1); }
  const run = { ' ': toggle, k: toggle, ArrowLeft: () => seek(early(position + LEAD - 5)), ArrowRight: () => seek(Math.min(current().duration - 1, position + 5)), n: () => moment(1), p: () => moment(-1), m: () => $('mute').click(), f: () => fullscreen(), Escape: () => $('theater').classList.contains('full') && fullscreen(false) }[e.key.length === 1 ? e.key.toLowerCase() : e.key];
  if (!run || (e.key.startsWith('Arrow') && e.target.type === 'range')) return;
  e.preventDefault(); awake(); run();
});
addEventListener('keydown', e => {
  if ((e.ctrlKey && e.key === 'f') || (e.key === '/' && !e.target.matches('input, select'))) { e.preventDefault(); $('q').focus(); $('q').select(); }
  if (page === 'library' && choosing && e.key === 'Escape') unpick();
  if (page === 'library' && choosing && e.ctrlKey && e.key === 'a' && !e.target.matches('input')) { e.preventDefault(); for (const id of queue) chosen.add(id); picked(); }
});
// a click into the YouTube video takes the keyboard with it; get it back
addEventListener('blur', () => setTimeout(() => { if (page === 'watch' && document.activeElement?.tagName === 'IFRAME') document.activeElement.blur(), window.focus(); }, 150));
addEventListener('message', e => {
  if (e.origin !== 'https://www.youtube.com' || page !== 'watch' || e.source !== $('player')?.firstElementChild?.contentWindow) return;
  let info; try { info = JSON.parse(e.data).info; } catch { return; }
  if (!info || typeof info !== 'object') return;
  if (fresh) { fresh = false; sound(); }
  if (info.playerState === 1) $('shield').hidden = false;  // the video swallows the mouse; before it plays YouTube may have something to click
  if (info.playerState === 1) tell('unloadModule', 'captions');  // YouTube switches its automatic subtitles on otherwise
  if (typeof info.playerState === 'number') { const on = [1, 3].includes(info.playerState); if (on !== playing && Date.now() > settle) { playing = on; buttons(); } }
  if (typeof info.currentTime === 'number') head(info.currentTime);
});
