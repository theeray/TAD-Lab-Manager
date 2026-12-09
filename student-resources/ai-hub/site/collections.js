import {videoPlayer} from './media.js?v=20261206';
import {stickerDownloads} from './stickers.js?v=20261206-monsters';
import {escapeHTML as esc, linkButton, linkGroup, linkStack, listPage, outwardLink, sections} from './link-list.js?v=20261208-contact-icons';
import {destinationPhoto, resourcePhoto, storytellingPhoto} from './section-photos.js?v=20261208-contact-icons';
import {aiHubCircle, destinationMark} from './icon-art.js?v=20261206-print-checks';

const storytellingLook = {theme: 'storytelling', image: storytellingPhoto, photo: true};
const resourceLooks = {
  'ai-resource-hub': {theme: 'ai-hub', image: aiHubCircle, photo: true},
  'quinn-digital-composition': {theme: 'quinn-timelapse'},
  'ogimaa-digital-composition': {theme: 'ogimaa-timelapse'},
  'david-coffin-storytelling': storytellingLook
};

export function collectionRoute(path, collections) {
  const [section, slug, ...rest] = path.split('/').filter(Boolean);
  const config = collections[section];
  if (!config?.groups || rest.length) return null;
  const group = slug ? config.groups.find(entry => entry.slug === slug && !entry.navigationOnly) : null;
  return slug && !group ? null : {section, config, group};
}

export function renderCollection(main, route, resources) {
  const {section, config, group} = route;
  const groups = config.groups.filter(entry => !entry.navigationOnly);
  const name = group?.label || group?.title || sections[section]?.title || config.title;
  const groupPath = group ? `/${section}/${group.slug}/` : section === 'galleries' ? '/galleries/start/' : '';
  const links = resources.filter(resource => resource.section === section);
  const entriesFor = entry => links.filter(resource => resource.group === entry.title);
  const groupLinks = entry => entriesFor(entry).map(resource => outwardLink(resource)).join('');
  const jumpLinks = groups.slice(1).filter(entry => !entry.parent).map(entry => linkButton({
    title: entry.label || entry.title,
    href: `/${section}/${entry.slug}/`,
    art: entry.logo
  })).join('');
  let content;
  if (group?.profiles) {
    const personId = new URLSearchParams(location.search).get('person');
    const profile = group.profiles.find(entry => entry.id === personId);
    if (profile) {
      const related = profile.related.map(link => linkButton(link)).join('');
      listPage(main, {key: section, title: profile.name, image: profile.photo, photo: true,
        intro: profile.bio, content: linkStack(related + linkButton({title: 'All Student Contributors', href: groupPath}))});
      return;
    }
    content = linkStack(group.profiles.map(person => linkButton({title: person.name,
      href: `${groupPath}?person=${encodeURIComponent(person.id)}`, image: person.photo, description: person.role})).join(''));
  } else if (section === 'pathways' && group?.slug === 'skills-stickers') content = stickerDownloads(links, outwardLink);
  else if (group?.inlineVideos) {
    const items = entriesFor(group).map(resource => {
      const player = videoPlayer(resource, esc, resourcePhoto(resource));
      if (!player) return outwardLink(resource);
      const fallback = outwardLink({...resource, _direct: true, title: 'Open Video'});
      return linkGroup(resource.title, player + fallback);
    });
    content = linkStack(items.join(''), group.slug);
  } else if (group) content = linkStack(groupLinks(group) || '<p>Contact TAD faculty for current guidance.</p>', group.slug);
  else {
    const start = groups[0];
    const startLinks = start ? groupLinks(start) : '';
    content = linkStack(section === 'clubs' ? jumpLinks + startLinks : startLinks + jumpLinks, start?.slug);
  }
  const mark = group?.logo || destinationMark(groupPath);
  const isStudentPublications = section === 'publications' && (!group || group.slug === 'student-media');
  const image = group?.headerPhoto ?? (isStudentPublications ? '/assets/section-photos/student-publications-readers.webp' :
    mark || destinationPhoto(groupPath));
  if (group?.electives?.length) {
    const courses = group.electives.map(course => `<li>${esc(course)}</li>`).join('');
    content += `<section class="list-group"><h2>BFA Electives</h2><ul class="course-list">${courses}</ul></section>`;
  }
  listPage(main, {
    key: section, title: name, theme: group?.theme, intro: group?.intro ?? config.intro,
    ...(image || group?.headerPhoto === '' ? {image, photo: Boolean(group?.headerPhoto) || !mark} : {}),
    ...(groupPath === '/pathways/illustration-process/' ? storytellingLook : {}),
    content: `${config.notice ? `<p class="list-note">${esc(config.notice)}</p>` : ''}${content}`
  });
}

function aiResourceLinks(resource) {
  const hub = outwardLink({...resource, _direct: true});
  const guidelines = linkButton({
    title: 'Current TAD AI Procedural Guidelines',
    href: '/assets/ai/tad-ai-procedural-guidelines.pdf', description: 'PDF · 2 pages',
    art: '/assets/ai/centaur.webp', external: true, resourceId: 'policy-ai-guidelines'
  });
  const indicators = linkButton({
    title: 'TAD AI Indicators', href: '/assets/ai/tad-ai-indicators.pdf', description: 'PDF · 1 page',
    art: '/assets/ai/ai-indicators-t.svg', external: true, resourceId: 'policy-ai-indicators'
  });
  const exhibition = linkButton({
    title: 'The School of Abstractions', href: 'https://school-of-abstractions.web.app/',
    image: '/assets/ai/school-of-abstractions.webp', external: true, resourceId: 'school-of-abstractions'
  });
  return linkGroup('AI resources', hub + guidelines + indicators, 'ai-resources') +
    linkGroup('AI exploration', exhibition, 'ai-exploration');
}

export function renderResource(main, resource) {
  if (!resource) {
    listPage(main, {title: 'Resource unavailable', intro: 'Browse the other TAD link lists for related resources.', content: ''});
    return;
  }
  const isAiHub = resource.id === 'ai-resource-hub';
  const image = resourcePhoto(resource);
  listPage(main, {
    key: resource.group === 'Official TAD links' ? 'external-links' : resource.section,
    title: resource.title,
    intro: resource.description,
    ...(image ? {image, photo: true} : {}),
    ...(Object.hasOwn(resourceLooks, resource.id) ? resourceLooks[resource.id] : {}),
    content: isAiHub ? aiResourceLinks(resource) : videoPlayer(resource, esc) +
      linkGroup('', outwardLink({...resource, _direct: true, title: 'Open resource'}))
  });
}
