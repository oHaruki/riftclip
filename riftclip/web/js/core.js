// Constants, helpers and the state that is polled from the recorder

const $ = id => document.getElementById(id);
const TRIGGERS = { kill: 'Every kill', double: 'Double kill', triple: 'Triple kill', quadra: 'Quadra kill', penta: 'Penta kill', steal: 'Objective steal', ace: 'Ace' };
const KINDS = { ...TRIGGERS, kill: 'Kill', manual: 'Manual' };
const PRIVACY = { unlisted: 'Unlisted', private: 'Private', public: 'Public' };
// Windows' own icon font for the controls
const GLYPH = { home: 0xE80F, library: 0xE8F1, heart: 0xEB51, loved: 0xEB52, search: 0xE721, more: 0xE712, grid: 0xF0E2, list: 0xE8FD, tick: 0xE73E, up2: 0xE70E, down: 0xE70D, down2: 0xE896, close: 0xE711, cut: 0xE8C6, gear: 0xE713, back: 0xE72B, fwd: 0xE72A, game: 0xE7FC, play: 0xF5B0, pause: 0xF8AE, prev: 0xE892, next: 0xE893, sound: 0xE767, mute: 0xE74F, full: 0xE740, small: 0xE73F, link: 0xE71B, out: 0xE8A7, bin: 0xE74D, up: 0xE898, cloud: 0xE753, eye: 0xE7B3, clock: 0xE823, done: 0xE8FB, warn: 0xE7BA, flag: 0xE7C1, pc: 0xE977 };
const DD = 'https://ddragon.leagueoflegends.com/cdn/', CD = 'https://raw.communitydragon.org/latest/plugins/';
const SKULL = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath fill-rule='evenodd' d='M8 1 3.500 2.500 2 6v3.500L4.500 11v3.500h1.700V13h1.100v1.500h1.400V13h1.100v1.500h1.700V11L14 9.500V6l-1.500-3.500zM4 6.500l3 .8v2L5 10 4 8.800zM12 6.500l-3 .8v2l2 .7 1-1.200zM8 9.700l.8 1.600H7.200z'/%3E%3C/svg%3E";
const SYMBOLS = { kill: CD + 'rcp-fe-lol-postgame/global/default/scoreboard-kda-icon.svg', assist: CD + 'rcp-fe-lol-postgame/global/default/scoreboard-sword-icon.svg', death: SKULL };
SYMBOLS.multi = SYMBOLS.kill;
const OBJECTIVES = [['Infernal', 'fire'], ['Ocean', 'water'], ['Mountain', 'earth'], ['Cloud', 'air'], ['Elder', 'elder'], ['Baron', 'baron'], ['Rift', 'herald'], ['', 'dragon']];
let state = null, page = 'home', game = null, video = null, drawn = '', ddragon = '', roster = {};
// type: all, match, clip or fav; of: game; who: champion or map
const PLAIN = { type: 'all', q: '', of: '', who: '', kind: '', month: '', sort: 'new' }, BATCH = 60;
const VIEWS = { all: ['Library', 'library'], match: ['Matches', 'game'], clip: ['Highlights', 'cut'], fav: ['Favourites', 'heart'] };
let filter = { ...PLAIN }, limit = BATCH, queue = [], layout = localStorage.layout === 'list' ? 'list' : 'grid';
const past = [], future = [];

function plain(s) { return (s || '').toLowerCase().replace(/[^a-z]/g, ''); }
function el(tag, props = {}, ...kids) { const e = document.createElement(tag); for (const [k, v] of Object.entries(props)) k.includes('-') ? e.setAttribute(k, v) : e[k] = v; e.append(...kids.filter(k => k != null && k !== '')); return e; }
function icon(name) { return el('span', { className: 'i', 'aria-hidden': 'true', textContent: String.fromCharCode(GLYPH[name]) }); }
function toast(text) { const t = $('toast'); t.textContent = text; t.hidePopover(); t.showPopover(); clearTimeout(toast.t); toast.t = setTimeout(() => t.hidePopover(), 3000); }
async function post(path, body = {}) {
  let r;
  try { r = await fetch(path, { method: 'POST', headers: { 'X-Riftclip': '1' }, body: JSON.stringify(body) }); }
  catch { throw new Error('riftclip is not running any more'); }
  const data = await r.json();
  if (!r.ok) throw new Error(data.error);
  return data;
}
const act = fn => async () => { try { await fn(); } catch (e) { toast(e.message); } };
const time = s => { s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = String(s % 60).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`; };
// making a formatter costs far more than using it
const format = Object.fromEntries(Object.entries({ clock: { hour: '2-digit', minute: '2-digit' }, day: { weekday: 'long', day: 'numeric', month: 'long' }, full: { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }, short: { day: 'numeric', month: 'short', year: '2-digit' } }).map(([k, o]) => { const f = new Intl.DateTimeFormat('en-GB', o); return [k, t => f.format(t * 1000)]; }));
const clock = format.clock;
const date = t => { const d = new Date(t * 1000), now = new Date(), gap = Math.round((now.setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5); return gap === 0 ? 'Today' : gap === 1 ? 'Yesterday' : d.getFullYear() === now.getFullYear() ? format.day(t) : format.full(t); };
const day = t => `${date(t)}, ${clock(t)}`;
const gameOf = c => c.game || 'lol';  // empty in lists from before Tarkov
const league = c => gameOf(c) === 'lol';  // the only one with champions and kills
const gameName = c => state.games[gameOf(c)] || 'Unknown game';
const titled = c => (league(c) ? c.champion : c.mode) || gameName(c);
const outcome = r => r === 'win' ? 'Victory' : r === 'loss' ? 'Defeat' : '';
const words = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function status(c) {
  const blocked = state.game.active && !state.config.upload_during_game;
  switch (c.state) {
    case 'ready': return !c.approved ? 'Only on this PC' : !state.youtube.channel ? 'Waiting for YouTube login' : blocked ? 'Uploads after the match' : 'Waiting to upload';
    case 'uploading': return blocked ? 'Upload paused until the match ends' : `Uploading, ${Math.round(c.progress * 100)}%`;
    case 'processing': return 'YouTube is processing';
    case 'online': return PRIVACY[c.privacy] + (c.views ? `, ${c.views} ${c.views === 1 ? 'view' : 'views'}` : '');
    case 'missing': return 'Deleted on YouTube';
    default: return c.error || 'Error';
  }
}
const bad = c => ['error', 'missing'].includes(c.state);

function games() {
  const map = new Map();
  for (const c of state.clips) {
    const g = map.get(c.game_id) || map.set(c.game_id, { id: c.game_id, match: null, clips: [] }).get(c.game_id);
    c.kind === 'match' ? g.match = c : g.clips.push(c);
  }
  return [...map.values()].map(g => ({ ...g, info: g.match || g.clips[0] }));
}

let siblings = new Map();  // game -> number of highlights
async function refresh() {
  try {
    const next = await (await fetch(`/api/state?since=${state?.version ?? ''}`)).json();
    if (next.clips) {  // unchanged videos stay the same objects, so what was made for them can be kept
      const old = new Map(state?.clips.map(c => [c.id, c]));
      next.clips = next.clips.map(c => { const o = old.get(c.id); return o && JSON.stringify(o) === JSON.stringify(c) ? o : c; });
      siblings = new Map(); for (const c of next.clips) if (c.kind !== 'match') siblings.set(c.game_id, (siblings.get(c.game_id) || 0) + 1);
    } else next.clips = state.clips;
    for (const c of next.clips) if (c.id in next.progress) c.progress = next.progress[c.id];
    state = next;
  }
  catch { $('rec').replaceChildren(icon('warn'), 'riftclip is not running any more'); return; }
  draw();
}
