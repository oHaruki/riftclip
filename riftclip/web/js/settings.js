// Settings: every change is saved right away

function settings() {
  const c = state.config;
  const line = (label, input, hint) => el('label', { className: 'line' }, el('span', {}, label, hint ? el('small', {}, hint) : ''), input);
  const slide = (name, label, min, max, unit, hint) => {
    const out = el('output', { className: 'num', textContent: `${c[name]} ${unit}` }), note = el('small', { textContent: hint ? hint(c[name]) : '' });
    return el('label', { className: 'line' }, el('span', {}, label, note), el('span', { className: 'slide' }, el('input', { type: 'range', name, min, max, value: c[name], oninput() { out.textContent = `${this.value} ${unit}`; if (hint) note.textContent = hint(this.value); } }), out));
  };
  const flip = (name, label, hint) => line(label, el('input', { type: 'checkbox', className: 'switch', role: 'switch', name, checked: c[name] }), hint);
  const choice = (name, label, items, hint) => { const s = el('select', { name }, ...items.map(([v, t]) => new Option(t, v))); s.value = c[name]; return line(label, s, hint); };
  const part = (title, about, ...rows) => el('section', {}, el('h2', { textContent: title }), el('p', { className: 'dim', textContent: about }), ...rows.filter(Boolean));
  return el('form', { id: 'form', onsubmit: e => e.preventDefault(), onchange: e => act(async () => {
    const i = e.target, value = i.type === 'checkbox' ? i.checked : i.type === 'range' || i.name === 'fps' ? Number(i.value) : i.value;
    try { await post('/api/config', i.name in TRIGGERS ? { triggers: { [i.name]: value } } : { [i.name]: value }); toast('Saved'); }
    catch (err) { if (i.type === 'checkbox') i.checked = !value; throw err; }
    refresh();
  })() }, el('h1', { textContent: 'Settings' }),
    part('Games', 'Recording starts and stops by itself.',
      flip('league', 'League of Legends', 'With kills, deaths, objectives and automatic highlights'),
      flip('tarkov', 'Escape from Tarkov', `Whole raids; ${c.hotkey} saves a clip and sets a marker`)),
    part('Recording', 'Applies from the next match on.',
      flip('record_match', 'Record full matches', 'Off: only highlights are saved'),
      choice('fps', 'Frames per second', [['60', '60'], ['30', '30']]),
      slide('bitrate_mbps', 'Bitrate', 4, 60, 'Mbit/s', v => `A 30 minute match takes about ${(v * 0.225).toLocaleString('en-GB', { maximumFractionDigits: 1 })} GB`),
      flip('mic', 'Record microphone')),
    part('Highlights', 'What riftclip cuts by itself in League.',
      el('div', { className: 'picks' }, ...Object.entries(TRIGGERS).map(([k, t]) => el('label', {}, el('input', { type: 'checkbox', name: k, checked: c.triggers[k] }), el('span', { textContent: t })))),
      slide('seconds_before', 'Time before', 3, 40, 's'), slide('seconds_after', 'Time after', 1, 20, 's'),
      choice('hotkey', 'Key for your own highlights', ['F6', 'F7', 'F8', 'F9', 'F10', 'F11'].map(k => [k, k])),
      slide('hotkey_seconds', 'Length per key press', 10, 90, 's')),
    part('YouTube', state.youtube.channel ? `Connected to ${state.youtube.channel.title}.` : 'Not connected.',
      flip('auto_upload', 'Upload automatically'),
      flip('upload_during_game', 'Upload during matches too', 'May raise your ping'),
      choice('privacy', 'Visibility of new videos', Object.entries(PRIVACY)),
      slide('max_pending_gb', 'Temporary storage limit', 1, 200, 'GB', () => `In use now: ${(state.pending_bytes / 1e9).toLocaleString('en-GB', { maximumFractionDigits: 1 })} GB`),
      state.youtube.channel ? el('div', { className: 'line' }, 'Change channel', el('button', { type: 'button', textContent: 'Disconnect', onclick: act(async () => { await post('/api/disconnect'); await refresh(); show(here()); }) })) : null),
    part('App', 'You can close the window, recording continues.',
      flip('autostart', 'Start with Windows'),
      flip('check_updates', 'Tell me about new versions', `Asks GitHub every few hours. You have riftclip ${state.app.version}`),
      el('div', { className: 'line' }, 'Stop recording and uploads completely', el('button', { type: 'button', className: 'danger', textContent: 'Quit riftclip', onclick: act(() => post('/api/quit')) }))));
}
