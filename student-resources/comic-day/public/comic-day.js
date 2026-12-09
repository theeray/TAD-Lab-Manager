import {linkButton, linkGroup, outwardLink} from './link-list.js?v=20261208-contact-icons';
import {renderAttendance} from './comic-attendance.js?v=20261209';

export const route = '/events/comic-book-in-a-day/';
const params = new URLSearchParams(location.search);
const roster = params.get('roster') === '1';
const signup = params.get('attend') === '1';
export const canRefresh = !roster && !signup;
const icons = {
  pencil:'<path d="m5 16-1 5 5-1L21 8l-4-4L5 16Zm9-9 4 4M5 16l4 4M4 4h6M4 8h3"/>',
  star:'<path d="m12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1Z"/>',
  book:'<path d="M12 6C8 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2Zm0 0v15M5 8l4 1m-4 3 4 1m6-4 4-1m-4 5 4-1"/>',
  web:'<circle cx="12" cy="12" r="9.5"/><ellipse cx="12" cy="12" rx="4" ry="9.5"/><path d="M3 9h18M3 15h18"/>',
  map:'<path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
  picture:'<rect x="2" y="4" width="20" height="16" rx="2"/><circle cx="8" cy="9" r="2"/><path d="m3 18 6-5 3 3 5-6 5 5"/>',
  date:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v5m10-5v5M3 11h18m-13 5 2 2 5-5"/>',
  scan:'<path d="M3 8V4h5m8 0h5v4m0 8v4h-5m-8 0H3v-4M2 12h20M7 8h10M7 16h10"/>',
  paper:'<path d="M5 2h10l4 4v16H5zM14 2v5h5M8 11h8m-8 4h8m-8 4h5"/>'
};
const art = name => '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">'+icons[name]+'</svg>';
const order = [
  ['resource-8f31db65c54bdb46','pencil'],
  ['comic-day-register-2027','star'],
  ['resource-c531199a3b06d70b','book'],
  ['resource-e703462b4d376d3d','web'],
  ['resource-ca847fa2d8c079ef','map'],
  ['resource-f7970e6608bcf9e4','picture'],
  ['resource-bb760fdb1855f868','date'],
  ['resource-00b35a785c82dcb5','scan'],
  ['resource-fe8138def159751a','paper']
];
const mast = `<div class="cb-mark"><div class="list-avatar"><img src="/assets/tad-logo.svg" width="110" height="34" alt="TAD"></div></div>`;

export function renderEvent(main, resources) {
  document.body.dataset.theme = 'comic-day';
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content','#fff9e9');
  document.title = 'Comic Book in a Day! | BSU TAD';
  if (roster) {
    main.innerHTML = '<p class="loading" role="status">Checking roster access…</p>';
    import('./assets/comic-day/roster.js?v=20261209').then(m=>m.renderRoster(main))
      .catch(()=>{main.innerHTML='<p class="loading">Roster unavailable. <a href="/admin/">Return to sign-in</a>.</p>';});
    return;
  }
  if (signup) { renderAttendance(main, mast, route); return; }
  const byId = new Map(resources.map(r=>[r.id,r]));
  const buttons = order.map(([id,icon],i) => {
    const row = byId.get(id);
    if (!row) return '';
    byId.delete(id);
    const html = i === 0 ? linkButton({title:row.title,href:route+'?attend=1',description:row.description,resourceId:id}) :
      outwardLink(row,{description:i===1?'Online $60 · In person from $40':i===2?'PDF':undefined});
    return html.replace(/<svg [^>]*>[\s\S]*?<\/svg>/,art(icon));
  });
  const contact = linkButton({title:'Call Eric Carlson',description:'218-556-1842',image:'/assets/link-lists/eric-carlson-2.webp',href:'tel:+12185561842'});
  main.innerHTML = `<article class="link-page cb-event">
    <header class="list-masthead">
      ${mast}
      <h1>Comic Book in a Day!</h1>
      <p class="cb-date">January 15–16, 2027</p>
      <figure class="cb-photo"><img src="/assets/comic-day/group.jpg" width="1280" height="208" alt="Students and artists at a previous Comic Book in a Day gathering at BSU" fetchpriority="high"></figure>
    </header>
    ${linkGroup('Get involved',buttons.slice(0,4).join(''),'participate')}
    ${linkGroup('Find us at BSU',buttons.slice(4,6).join(''),'directions')}
    ${linkGroup('Workshops & artwork',buttons.slice(6).join('') + [...byId.values()].map(r=>outwardLink(r)).join(''),'artwork')}
    ${linkGroup('Questions?',contact,'contact')}
    <img class="cb-school" src="/assets/comic-day/school.jpg" width="1280" height="460" alt="School of Technology, Art &amp; Design, Bemidji State University">
  </article>`;
  main.querySelector('#participate h2')?.insertAdjacentHTML('afterend',
    '<p class="cb-schedule"><b>Friday, Jan. 15</b> · Online competition<br><b>Saturday, Jan. 16</b> · In person in Fishers, Indiana</p>');
}
