// Home page

function home() {
  const g = state.game, matches = state.clips.filter(c => c.kind === 'match'), clips = state.clips.filter(c => c.kind !== 'match');
  if (!state.clips.length && !g.active) return redraw(start());
  const champs = new Map();
  for (const c of matches) if (c.champion) champs.set(c.champion, [...champs.get(c.champion) || [], c]);
  const all = (type, list, some) => list.length > some ? el('button', { className: 'push', textContent: `See all ${list.length}`, onclick: () => go('library', { filter: { type } }) }) : '';
  redraw([shelf('Latest matches', all('match', matches, 8)), grid([...g.active ? [liveCard(g)] : [], ...matches.slice(0, g.active ? 7 : 8).map(c => card(c))])],
    [shelf('Latest highlights', all('clip', clips, 4)), clips.length ? grid(clips.slice(0, 4).map(c => card(c))) : hint()],
    champs.size > 1 ? [shelf('Your champions'), el('div', { className: 'covers' }, ...[...champs].map(([name, ms]) => cover(name, ms)))] : null);
}
function liveCard(g) {
  return el('article', { className: 'card' },
    el('div', { className: 'pic' }, art(g), el('span', { className: 'tag live' }, el('span', { className: 'dot' }), 'Recording'), raid(g) ? '' : score(g.kda || '0/0/0'), el('span', { className: 'len num', id: 'liveTime' })),
    el('div', { className: 'body' }, el('h3', {}, face(g.champion_key || g.champion), el('span', { textContent: (raid(g) ? g.mode : g.champion) || 'Match running' })),
      el('div', { className: 'meta', style: 'padding-bottom:8px' }, el('span', {}, el('span', { className: 'key', textContent: state.config.hotkey }), `saves the last ${state.config.hotkey_seconds} seconds`))));
}
function cover(name, ms) {
  const id = champId(ms[0].champion_key) || champId(name);
  return el('button', { className: 'cover', 'data-id': name, onclick: () => go('library', { filter: { type: 'match', who: name } }) }, el('div', {}, id ? el('img', { alt: '', loading: 'lazy', src: `${DD}img/champion/loading/${id}_0.jpg` }) : ''), name, el('small', { className: 'dim', textContent: words(ms.length, 'match', 'matches') }));
}
