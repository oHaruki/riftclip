// Setting up YouTube, one step per screen. The pictures are drawn, so they show no account and stay sharp.

let stage = Number(localStorage.stage) || 0;
// pieces of a Google page; a number marks where to click and in which order
const mark = (n, e) => { if (n) { e.classList.add('here'); e.append(el('i', { textContent: n })); } return e; };
const field = (label, value, n) => mark(n, el('div', { className: 'gfield' }, el('small', { textContent: label }), value));
const press = (text, n, blue = true) => mark(n, el('div', { className: 'gbutton' + (blue ? ' blue' : '') }, text));
const tickbox = (text, n) => mark(n, el('div', { className: 'gtick' }, icon('tick'), text));
const shot = (project, ...kids) => el('div', { className: 'shot', 'aria-hidden': 'true' }, el('div', { className: 'gtop' }, 'Google Cloud', project ? el('span', { textContent: project }) : ''), ...kids);
const big = text => el('b', { className: 'gtitle', textContent: text });
const LINKS = { home: 'https://github.com/oHaruki/riftclip', privacy: 'https://github.com/oHaruki/riftclip/blob/main/docs/privacy.md' };

const STAGES = [
  { name: 'Make a project', page: 'project', copy: [['Project name', 'riftclip']],
    text: ['Open the page and log in with the Google account your YouTube channel belongs to.', 'Type riftclip as the name.', 'Click Create and wait until it is done.'],
    picture: () => shot('', big('New Project'), field('Project name', 'riftclip', 2), field('Parent resource', 'No organisation'), press('Create', 3)) },
  { name: 'Switch on YouTube', page: 'api',
    text: ['Look at the top: it has to say riftclip. If it does not, click it and pick riftclip.', 'Click Enable and wait until the page changes.'],
    picture: () => { const s = shot('riftclip', big('YouTube Data API v3'), el('p', { textContent: 'Google' }), press('Enable', 2)); mark(1, s.querySelector('.gtop span')); return s; } },
  { name: 'Fill in the form', page: 'form', copy: [['App name', 'riftclip']],
    text: ['Click Get started.', 'Type riftclip as the app name and pick your email address below it.', 'Pick External.', 'Type in your email address again.', 'Tick the box to agree and click Create.'],
    picture: () => shot('riftclip', press('Get started', 1), field('App name', 'riftclip', 2), field('User support email', 'your email address'), field('Audience', 'External', 3), field('Email addresses', 'your email address', 4), tickbox('I agree', 5), press('Create')) },
  { name: 'Paste two links', page: 'links', copy: [['Application home page', LINKS.home], ['Application privacy policy link', LINKS.privacy], ['Authorised domain', 'github.com']],
    text: ['Scroll down to App domain. Copy the first link into Application home page.', 'Copy the second one into Application privacy policy link.', 'Click Add domain and copy github.com into the new field.', 'Click Save at the bottom. Leave the rest as it is.'],
    picture: () => shot('riftclip', big('App domain'), field('Application home page', LINKS.home, 1), field('Application privacy policy link', LINKS.privacy, 2), field('Authorised domain 1', 'github.com', 3), press('Save', 4)) },
  { name: 'Publish', page: 'publish',
    text: ['Click Publish app.', 'Click Confirm. It has to say "In production" now.'], note: 'Your videos do not become public. Without this step you would have to log in again every 7 days.',
    picture: () => shot('riftclip', big('Publishing status'), el('p', { textContent: 'Testing' }), press('Publish app', 1, false), el('div', { className: 'gbox' }, el('b', { textContent: 'Push to production?' }), press('Confirm', 2, false))) },
  { name: 'Download the file', page: 'file',
    text: ['At Application type, pick Desktop app.', 'Click Create.', 'A window pops up. Click Download JSON before you close it, Google shows it only once.'],
    picture: () => shot('riftclip', big('Create OAuth client ID'), field('Application type', 'Desktop app', 1), press('Create', 2), el('div', { className: 'gbox' }, el('b', { textContent: 'OAuth client created' }), press('Download JSON', 3, false))) },
  { name: 'Give the file to riftclip', file: true,
    text: ['Click the button and pick the file you just downloaded. It is usually in Downloads.', 'Its name starts with client_secret.'], note: 'Never send this file to anyone. It belongs only to you.' },
  { name: 'Pick your channel', connect: true,
    text: ['Click Connect YouTube. Your browser opens.', 'Pick the channel your videos should go to.', 'Google warns that it has not verified the app. That is normal, the app is your own. Click Advanced, then the link below it.', 'Click Continue. If there are boxes, tick them first.'],
    picture: () => { const s = shot('', big('Choose your account or a brand account'), field('YouTube', 'Your channel', 2), el('div', { className: 'gbox' }, el('b', { textContent: 'Google hasn\u2019t verified this app' }), press('Advanced', 3, false), press('Go to riftclip (unsafe)', 3, false)), press('Continue', 4)); s.firstChild.firstChild.textContent = 'Sign in with Google'; return s; } },
];

async function give(file) {
  if (!file) return;
  if (file.size > 20000) throw new Error('That is the wrong file. Its name starts with client_secret');
  await post('/api/client', { text: await file.text() });
  toast('That is the right file'); turnTo(STAGES.length - 1); await refresh();
}
function turnTo(n) { localStorage.stage = stage = Math.max(0, Math.min(STAGES.length - 1, n)); if (page === 'guide') { $('page').replaceChildren(guide()); document.querySelector('main').scrollTop = 0; } }
const guideKey = () => [state.youtube.client, state.youtube.channel?.id].join();

function guide() {
  const { channel, client } = state.youtube, root = kids => el('div', { id: 'guide', 'data-key': guideKey() }, ...kids);
  if (channel) return root([el('div', { className: 'start' }, icon('done'), el('h1', { textContent: 'YouTube is connected' }), el('p', { className: 'hint', textContent: `Your videos go to ${channel.title}. One last thing: YouTube only takes videos over 15 minutes after you confirmed your phone number.` }),
    el('button', { className: 'primary', onclick: act(() => post('/api/guide', { page: 'verify' })) }, icon('out'), 'Confirm phone number'), el('button', { textContent: 'Done', onclick: () => go('home') }))]);
  const s = STAGES[stage], last = stage === STAGES.length - 1, input = el('input', { type: 'file', accept: '.json', hidden: true, onchange: act(async () => { try { await give(input.files[0]); } finally { input.value = ''; } }) });
  const copy = ([name, value]) => el('div', { className: 'copy' }, el('span', {}, el('small', { textContent: name }), value), el('button', { type: 'button', onclick: act(async () => { await navigator.clipboard.writeText(value); toast('Copied'); }) }, 'Copy'));
  const picture = s.file ? el('button', { className: 'drop', onclick: () => input.click(), ondragover: e => { e.preventDefault(); e.currentTarget.classList.add('over'); }, ondragleave: e => e.currentTarget.classList.remove('over'), ondrop: e => { e.preventDefault(); e.currentTarget.classList.remove('over'); const f = e.dataTransfer.files[0]; act(() => give(f))(); } },
    icon(client ? 'done' : 'up'), client ? 'riftclip has the file' : 'Choose the file', el('small', { textContent: client ? 'Click to use another one' : 'or drag it here' })) : s.picture();
  return root([
    el('div', { className: 'bar' }, el('h1', { textContent: 'Set up YouTube' }), el('span', { className: 'dim push', textContent: 'Free, once, about 10 minutes' })),
    el('div', { className: 'steps' }, ...STAGES.map((t, i) => el('button', { title: t.name, 'aria-label': `Step ${i + 1}: ${t.name}`, className: i < stage ? 'past' : '', ...(i === stage ? { 'aria-current': 'step' } : {}), onclick: () => turnTo(i) }))),
    el('div', { className: 'stage' },
      el('div', {}, el('p', { className: 'dim', textContent: `Step ${stage + 1} of ${STAGES.length}` }), el('h2', { textContent: s.name }),
        s.page ? el('button', { className: 'primary', onclick: act(async () => { await post('/api/guide', { page: s.page }); toast('The page opens in your browser'); }) }, icon('out'), 'Open the page') : '',
        s.connect ? el('button', { className: 'primary', onclick: client ? connect : () => turnTo(STAGES.length - 2) }, client ? 'Connect YouTube' : 'The file is still missing') : '',
        el('ol', {}, ...s.text.map(t => el('li', { textContent: t }))), ...(s.copy || []).map(copy), s.note ? el('p', { className: 'hint', textContent: s.note }) : ''),
      picture, input),
    el('div', { className: 'bar turn' }, el('button', { disabled: !stage, onclick: () => turnTo(stage - 1) }, icon('back'), 'Back'), last ? '' : el('button', { className: 'push' + (s.page || client ? ' primary' : ''), onclick: () => turnTo(stage + 1) }, 'Next', icon('fwd')))]);
}
const connectButton = () => el('button', { type: 'button', className: 'primary', textContent: state.youtube.client ? 'Connect YouTube' : 'Set up YouTube', onclick: () => state.youtube.client ? connect() : go('guide') });
