// Start: champion names and artwork from Riot, then ask the recorder again and again

(async () => {
  const versions = await (await fetch('https://ddragon.leagueoflegends.com/api/versions.json')).json();
  const { data } = await (await fetch(`${DD}${versions[0]}/data/en_US/champion.json`)).json();
  for (const { id, name } of Object.values(data)) roster[plain(id)] = roster[plain(name)] = id;
  ddragon = versions[0];
  shownVideo = ''; draw(true);
})().catch(() => {});  // offline: thumbnails instead of artwork

refresh();
setInterval(() => document.hidden || refresh(), 1500);
document.addEventListener('visibilitychange', () => document.hidden || refresh());
