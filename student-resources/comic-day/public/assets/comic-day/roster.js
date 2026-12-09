import {watchEditor, isEditor} from '/cloud.js?v=20261206-icon-editor';

const endpoint = 'https://firestore.googleapis.com/v1/projects/tad-student-resources/databases/default/documents/comicDay2027Rsvps';
const columns = [
  ['name', 'Name'], ['email', 'Email'], ['age', 'Age'], ['school', 'School'],
  ['artPass', 'Art Pass'], ['emergencyName', 'Emergency contact'],
  ['emergencyPhone', 'Emergency phone'], ['submittedAt', 'Submitted (Central)']
];
const dateFormat = new Intl.DateTimeFormat('en-US', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Chicago'
});
const authorized = user => user?.emailVerified === true &&
  user.email?.toLowerCase() === 'eric.carlson.2@bemidjistate.edu' && isEditor(user) &&
  (!user.auth || user.auth.currentUser === user);

function toRow({fields}) {
  const row = {};
  for (const [key] of columns) row[key] = fields[key]?.stringValue || '';
  row.submittedAt = fields.submittedAt.timestampValue;
  row.artPass = {yes: 'Yes', no: 'No'}[row.artPass] || '';
  return row;
}

function value(row, key) {
  return key === 'submittedAt' ? dateFormat.format(new Date(row[key])) : row[key];
}

function csvCell(text) {
  // Treat formulas, including those hidden behind whitespace, as literal text in Excel.
  const safe = /^[\s\p{Cf}]*[=+@\-＝＋＠－]/u.test(text) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}

function download(rows) {
  const csv = [columns.map(([, label]) => label), ...rows.map(row => columns.map(([key]) => value(row, key)))]
    .map(line => line.map(csvCell).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob(['\uFEFF', csv, '\r\n'], {type: 'text/csv;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'comic-book-in-a-day-2027-rsvps.csv';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function card(row) {
  const item = document.createElement('li');
  const name = document.createElement('h2');
  name.textContent = row.name;
  const details = document.createElement('dl');
  for (const [key, label] of columns.slice(1)) {
    const field = document.createElement('div');
    const term = document.createElement('dt');
    const answer = document.createElement('dd');
    term.textContent = label;
    answer.textContent = value(row, key) || '—';
    field.append(term, answer);
    details.append(field);
  }
  item.append(name, details);
  return item;
}

let stopPrevious;

export async function renderRoster(main) {
  stopPrevious?.();
  if (!document.getElementById('cb-roster-css')) {
    const css = document.createElement('link');
    css.rel = 'stylesheet';
    css.id = 'cb-roster-css';
    css.href = '/assets/comic-day/roster.css?v=20261209';
    document.head.append(css);
  }
  document.title = 'Private RSVP roster | Comic Book in a Day | TAD';
  const root = document.createElement('section');
  root.className = 'cb-roster';
  root.innerHTML = `
    <nav aria-label="Event navigation">
      <a href="/events/comic-book-in-a-day/">← Event page</a>
      <a href="/admin/">TAD admin</a>
    </nav>
    <p class="cb-roster-tag">Comic Book in a Day · 2027</p>
    <h1>Private RSVP roster</h1>
    <div class="cb-roster-tools">
      <p role="status" aria-live="polite">Checking access…</p>
      <button type="button" data-refresh hidden>Refresh</button>
      <button type="button" data-csv hidden>Download CSV</button>
    </div>
    <ul aria-label="RSVPs, newest first"></ul>`;
  main.replaceChildren(root);
  const status = root.querySelector('[role="status"]');
  const refresh = root.querySelector('[data-refresh]');
  const csv = root.querySelector('[data-csv]');
  const list = root.querySelector('ul');
  let user, active, unsubscribe, stopped = false, rows = [];

  function clear(message) {
    active?.abort();
    active = null;
    rows = [];
    list.replaceChildren();
    csv.hidden = refresh.hidden = true;
    status.textContent = message;
  }

  async function load(next) {
    if (stopped || !root.isConnected) return;
    clear('Loading RSVPs…');
    user = next;
    if (!authorized(user)) {
      status.textContent = user
        ? 'Only the verified event organizer can open this roster. Switch accounts in TAD admin.'
        : 'Sign in through TAD admin with the organizer account, then return to this page.';
      return;
    }
    const controller = active = new AbortController();
    const current = () => active === controller && root.isConnected && authorized(next);
    try {
      const result = [];
      let pageToken;
      do {
        const token = await next.getIdToken();
        if (!current()) return;
        const url = new URL(endpoint);
        url.searchParams.set('pageSize', '200');
        if (pageToken) url.searchParams.set('pageToken', pageToken);
        const response = await fetch(url, {
          signal: controller.signal, headers: {Authorization: 'Bearer ' + token},
          cache: 'no-store', credentials: 'omit', redirect: 'error', referrerPolicy: 'no-referrer'
        });
        if (!current()) return;
        if (response.status === 401 || response.status === 403) {
          clear('Access was denied. Sign in again with the verified organizer account in TAD admin.');
          refresh.hidden = false;
          return;
        }
        if (!response.ok) throw new Error('Roster unavailable');
        const page = await response.json();
        if (!current()) return;
        for (const doc of page.documents || []) result.push(toRow(doc));
        pageToken = page.nextPageToken;
      } while (pageToken);

      rows = result.sort((a, b) => Date.parse(b.submittedAt) - Date.parse(a.submittedAt));
      list.replaceChildren(...rows.map(card));
      status.textContent = rows.length ? rows.length + (rows.length === 1 ? ' RSVP' : ' RSVPs') : 'No RSVPs yet.';
      csv.hidden = !rows.length;
      refresh.hidden = false;
    } catch {
      if (!current()) return;
      clear('Could not load the roster. Check your connection and try again.');
      refresh.hidden = false;
    }
  }

  refresh.onclick = () => load(user);
  csv.onclick = () => {
    if (!authorized(user) || !root.isConnected) return clear('Please sign in again through TAD admin.');
    if (rows.length) download(rows);
  };

  function stop(event) {
    stopped = true;
    clear('Checking access…');
    user = null;
    unsubscribe?.();
    window.removeEventListener('pagehide', stop);
    observer.disconnect();
    if (event?.persisted) window.addEventListener('pageshow', () => {
      if (root.isConnected) renderRoster(main);
    }, {once: true});
  }
  const observer = new MutationObserver(() => { if (!root.isConnected) stop(); });
  observer.observe(main, {childList: true});
  stopPrevious = stop;
  window.addEventListener('pagehide', stop, {once: true});
  try {
    unsubscribe = await watchEditor(load);
    if (stopped) unsubscribe?.();
  } catch {
    if (!stopped) clear('Could not check access. Reload this page or sign in through TAD admin.');
  }
}
