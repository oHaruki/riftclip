// Settings: every change is saved right away

let part = 'games';  // the part that is open
const PARTS = { games: ['Games', 'game'], recording: ['Recording', 'pc'], clips: ['Clips', 'cut'], youtube: ['YouTube', 'cloud'], app: ['App', 'gear'] };
const ABOUT = { lol: 'Full matches with kills, objectives and automatic highlights', tarkov: 'Full raids with the map', cs2: 'Full matches with kills, map and result. Restart CS2 once after switching this on', valorant: 'Full matches with map and result', fortnite: 'Full matches',
  dota2: 'Full matches with hero, kills and result. Needs -gamestateintegration in the launch options on Steam',
  deadlock: 'Full matches. Needs -condebug in the launch options on Steam',
  rocketleague: 'Full online matches with goals, arena and result. Restart the game once after switching this on',
  siege: 'Full matches. Match replays have to be on in the game',
  pubg: 'Full matches with the map. Replays have to be on in the game, otherwise from opening to closing it',
  wow: 'Raid bosses, Mythic+ and arenas with the result. Needs the combat log: type /combatlog in the chat',
  hearthstone: 'Full games with the result. Restart the game once after switching this on',
  starcraft2: 'Full matches with the races', warthunder: 'Full battles',
  tanks: 'Full battles. Battle recording has to be on in the game', warships: 'Full battles. Replays have to be on in the game',
  roblox: 'Every server you play on, without the menus' };

function settings() {
  const c = state.config, channel = state.youtube.channel;
  const gb = n => n.toLocaleString('en-GB', { maximumFractionDigits: 1 });
  const line = (label, input, hint, tag = 'label') => el(tag, { className: 'line' }, el('span', {}, label, hint ? el('small', {}, hint) : ''), input);
  const slide = (name, label, min, max, unit, hint) => {
    const out = el('output', { className: 'num' }), note = el('small'), input = el('input', { type: 'range', name, min, max, value: c[name], oninput: () => show() });
    const show = () => { out.textContent = `${input.value} ${unit}`; if (hint) note.textContent = hint(input.value); input.style.setProperty('--at', `${(input.value - min) / (max - min) * 100}%`); };
    show();
    return el('label', { className: 'line' }, el('span', {}, label, hint ? note : ''), el('span', { className: 'slide' }, input, out));
  };
  const flip = (name, label, hint) => line(label, el('input', { type: 'checkbox', className: 'switch', role: 'switch', name, checked: c[name] }), hint);
  const choice = (name, label, items, hint) => { const s = el('select', { name }, ...items.map(([v, t]) => new Option(t, v))); s.value = c[name]; return line(label, s, hint); };
  const box = (...rows) => el('div', { className: 'box' }, ...rows);
  const title = textContent => el('h3', { textContent });
  const button = (label, text, className, run, hint) => line(label, el('button', { type: 'button', className, textContent: text, onclick: act(run) }), hint, 'div');

  const parts = {
    games: () => ['Recording starts and stops by itself in the games that are switched on.',
      el('div', { className: 'gamelist' }, ...Object.entries(state.games).map(([id, name]) => flip(id === 'lol' ? 'league' : id, name, ABOUT[id] || 'From opening to closing the game')))],
    recording: () => ['Changes apply from the next recording on.', box(
      flip('record_match', 'Record everything', 'Off: only clips are saved'),
      slide('bitrate_mbps', 'Bitrate', 4, 60, 'Mbit/s', v => `30 minutes take about ${gb(v * 0.225)} GB`),
      choice('fps', 'Frames per second', [['60', '60'], ['30', '30']]),
      flip('mic', 'Record microphone'))],
    clips: () => ['Clips are saved in addition to the full recording.',
      box(choice('hotkey', 'Clip key', ['F6', 'F7', 'F8', 'F9', 'F10', 'F11'].map(k => [k, k]), 'Works in every supported game'), slide('hotkey_seconds', 'Length', 10, 90, 's')),
      title('Automatic highlights in League'),
      box(el('div', { className: 'picks' }, ...Object.entries(TRIGGERS).map(([k, t]) => el('label', {}, el('input', { type: 'checkbox', name: k, checked: c.triggers[k] }), el('span', { textContent: t })))),
        slide('seconds_before', 'Time before', 3, 40, 's'), slide('seconds_after', 'Time after', 1, 20, 's'))],
    youtube: () => ['Videos are deleted from this PC once YouTube has them.',
      box(channel ? button(channel.title, 'Disconnect', '', async () => { await post('/api/disconnect'); await refresh(); show(here()); }, 'Connected channel')
        : line('No channel connected', connectButton(), '', 'div'),
        channel ? '' : button('Guide with pictures', 'Open', '', () => go('guide'), 'Shows every step')),
      title('Uploads'),
      box(flip('auto_upload', 'Upload automatically'), flip('upload_during_game', 'Upload while playing', 'May raise your ping'),
        choice('privacy', 'Visibility of new videos', Object.entries(PRIVACY)),
        slide('max_pending_gb', 'Temporary storage limit', 1, 200, 'GB', () => `In use now: ${gb(state.pending_bytes / 1e9)} GB`))],
    app: () => ['You can close the window, recording continues.',
      box(flip('autostart', 'Start with Windows'), flip('check_updates', 'Tell me about new versions', `Asks GitHub every few hours. You have riftclip ${state.app.version}`),
        button('Quit riftclip', 'Quit', 'danger', () => post('/api/quit'), 'Stops recording and uploads completely'))],
  };
  const section = el('section'), tabs = el('div', { className: 'parts' });
  const turn = to => {
    part = to;
    const [about, ...rows] = parts[part]();
    section.replaceChildren(el('h2', { textContent: PARTS[part][0] }), el('p', { className: 'dim', textContent: about }), ...rows);
    for (const b of tabs.children) b.dataset.part === part ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current');
  };
  tabs.append(...Object.entries(PARTS).map(([id, [name, glyph]]) => el('button', { type: 'button', className: 'go', 'data-part': id, onclick: () => turn(id) }, icon(glyph), name)));
  turn(part);
  return el('form', { id: 'form', 'data-channel': channel?.id || '', onsubmit: e => e.preventDefault(), onchange: e => act(async () => {
    const i = e.target, value = i.type === 'checkbox' ? i.checked : i.type === 'range' || i.name === 'fps' ? Number(i.value) : i.value;
    try { await post('/api/config', i.name in TRIGGERS ? { triggers: { [i.name]: value } } : { [i.name]: value }); toast('Saved'); }
    catch (err) { if (i.type === 'checkbox') i.checked = !value; throw err; }
    // the other parts are built from these when they are opened
    if (i.name in TRIGGERS) c.triggers[i.name] = value; else c[i.name] = value;
    refresh();
  })() }, el('h1', { textContent: 'Settings' }), tabs, section);
}
