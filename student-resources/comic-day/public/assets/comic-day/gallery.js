import {escapeHTML as esc} from '../../link-list.js?v=20261208-contact-icons';

// Small web copies load in the grid. The viewer requests larger files on demand.
const photos = [
  ['2026-banner', 3200, 647,
    'TAD artists line up behind sketchbooks and drawing supplies under the Comic Book in a Day 2026 title.',
    'The 2026 crew at Bemidji State.'],
  ['2025-banner', 3300, 553,
    'Two rows of artists gather around a blue Comic Book in a Day sign, some holding up their artwork.',
    'Artists and their drawings at BSU in 2025.'],
  ['2025-awards', 2900, 967,
    'Four portraits on a red comic strip: Jesus Reyes, Best Overall; Mallory Benda, Best Art; Brigid Baier, Best Page; and Iris Furuseth, Judge’s Choice.',
    '2025 award winners in the online and youth divisions.'],
  ['2024-group', 2400, 1177,
    'Six participants stand in front of a projection of the illustrated Comic Book in a Day poster.',
    'The 2024 group with the event poster.'],
  ['2024-poster', 2200, 2047,
    'A four-panel comic follows an artist from Bridgeman Hall through drawing, submitting a page and holding the printed anthology.',
    'Original 2024 event poster.'],
  ['2023-group', 2400, 1411,
    'A group of artists poses beside a screen with the words Cool, Zap and Pow and a column of online participants.',
    'The 2023 group joins the online challenge from BSU.'],
  ['2023-covers', 1080, 1169,
    'Brigid Baier’s blue and gold underwater scene beside Brett Wallin’s black, white and pink illustration of a seated figure.',
    'Winning covers by Brigid Baier and Brett Wallin.']
].map(([key,width,height,alt,caption])=>({
  src:'album/'+key+'.webp', thumb:'album/'+key+'-small.webp',
  year:key.slice(0,4), wide:width/height>2.5, width,height,alt,caption
}));

const collections = [
  {year:'2026', source:'https://noblesvillecreates.org/uncategorized/heroic-success-comic-book-in-a-day-2026-crowns-winners-and-celebrates-community-support/',
   albums:['1425810336074246','1425810676074212','1426711112650835']},
  {year:'2025', source:'https://noblesvillecreates.org/stories/fishers-was-home-to-unbridled-creativity-during-a-record-breaking-comic-book-in-a-day-event/',
   albums:['1125768332745116','1123717289616887','1123675252954424']}
];

const file = name => '/assets/comic-day/'+name;
const external = (url, label) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} <span aria-hidden="true">↗︎</span><span class="sr-only"> (opens a new tab)</span></a>`;

function card(p, index) {
  return `<button type="button" class="cb-print${p.wide?' cb-wide':''}" data-index="${index}" aria-haspopup="dialog">
    <img src="${file(p.thumb || p.src)}" width="${p.width}" height="${p.height}" loading="${index<2?'eager':'lazy'}" decoding="async" alt="${esc(p.alt)}">
    <span>${esc(p.caption)} <b aria-hidden="true"><svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9V3h6m2 0h6v6m0 2v6h-6m-2 0H3v-6"/></svg></b></span>
  </button>`;
}

function collection(year) {
  const grid = photos.map((p,i)=> p.year===year ? card(p,i) : '').join('');
  return `<section class="list-group" id="year-${year}"><h2>BSU · ${year}</h2><div class="cb-grid">${grid}</div></section>`;
}

function archives() {
  const labels = ['Online', 'Adult & teen', 'Youth'];
  const years = collections.map(({year,source,albums})=>`<div class="cb-archive">
    <h3>${external(source,year+' competition')}</h3>
    <div>${albums.map((id,i)=>external(year==='2026'
      ? 'https://www.facebook.com/media/set/?set=a.'+id+'&type=3'
      : 'https://www.facebook.com/media/set/?vanity=NoblesvilleCreates&set=a.'+id,labels[i])).join('')}</div>
  </div>`).join('');
  return `<section class="list-group"><h2>Competition archives</h2>
    <p>Browse comics from all participating locations in the Facebook albums from Noblesville Creates.</p>
    ${years}
    <p class="cb-more-photos">${external('https://hamiltoneastpl.org/comic-book-in-a-day-2026/','Artists at work · Hamilton East Public Library')}</p>
    <p class="cb-more-photos">${external('https://readthereporter.com/heroic-success-comic-book-in-a-day-2026-crowns-winners-celebrates-community-support/','2026 winners · Hamilton County Reporter')}</p>
  </section>`;
}

export function renderGallery(main, mast, route) {
  document.title = 'Photo album | Comic Book in a Day! | BSU TAD';
  const years = [...new Set(photos.map(p=>p.year))].sort().reverse();
  main.innerHTML = `<article class="link-page cb-event cb-gallery">
    <a class="cb-back" href="${route}">← Comic Book in a Day!</a>
    <header class="list-masthead">${mast}<h1>Photo album</h1><p class="cb-date">Comic Book in a Day</p></header>
    <nav class="cb-years" aria-label="Jump to a year">${years.map(year=>`<a href="#year-${year}">${year}</a>`).join('')}</nav>
    ${years.map(collection).join('')}${archives()}
    <dialog class="cb-viewer" aria-label="Photo viewer">
      <div class="cb-bar"><span aria-live="polite"></span><button type="button" data-zoom aria-pressed="false">Zoom in</button><button type="button" data-close autofocus>Close ×</button></div>
      <div class="cb-stage" tabindex="0" role="region" aria-label="Enlarged photo"><img alt=""></div>
      <p class="cb-caption"></p>
      <div class="cb-arrows" ${photos.length<2?'hidden':''}><button data-step="-1" type="button">← Previous</button><button data-step="1" type="button">Next →</button></div>
    </dialog>
  </article>`;
  const viewer=main.querySelector('dialog'), img=viewer.querySelector('img'), stage=viewer.querySelector('.cb-stage');
  const zoom=viewer.querySelector('[data-zoom]');
  function setZoom(on) {
    stage.classList.toggle('cb-zoom',on);
    zoom.textContent=on?'Fit photo':'Zoom in';
    zoom.setAttribute('aria-pressed',String(on));
    stage.scrollTo(0,0);
  }
  zoom.addEventListener('click',()=>setZoom(!stage.classList.contains('cb-zoom')));
  let index=0;
  function show(n) {
    index=(n+photos.length)%photos.length;
    const p=photos[index];
    img.alt=p.alt;
    img.src=file(p.src);
    img.width=p.width; img.height=p.height;
    stage.style.setProperty('--natural',p.width+'px');
    viewer.querySelector('.cb-caption').textContent=p.caption;
    viewer.querySelector('.cb-bar span').textContent=(index+1)+' / '+photos.length;
    if (!viewer.open) viewer.showModal();
    setZoom(false);
  }
  const target=years.find(y=>location.hash==='#year-'+y);
  if(target) main.querySelector('#year-'+target).scrollIntoView();
  main.querySelectorAll('[data-index]').forEach(b=>b.addEventListener('click',()=>show(Number(b.dataset.index))));
  viewer.querySelectorAll('[data-step]').forEach(b=>b.addEventListener('click',()=>show(index+Number(b.dataset.step))));
  viewer.querySelector('[data-close]').addEventListener('click',()=>viewer.close());
  viewer.addEventListener('click',e=>{if(e.target===viewer) viewer.close();});
  viewer.addEventListener('keydown',e=>{
    if(e.target===stage && stage.classList.contains('cb-zoom'))return;
    if(photos.length>1 && ['ArrowRight','ArrowLeft'].includes(e.key)){
      e.preventDefault();
      show(index+(e.key==='ArrowRight'?1:-1));
    }
  });
}
