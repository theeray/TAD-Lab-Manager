def patch(path, data):
    """Use the public catalog's enabled school profiles and the site's existing icons."""
    import re
    if path == '/index.html':
        pattern = rb'(<script type="module" src="/app[.]js[?]v=[a-z0-9-]+)("></script>)'
        updated, count = re.subn(pattern, rb'\1-connect-social\2', data)
        if count != 1 or b'-connect-social' in data:
            raise ValueError('Unexpected Student Resources script version.')
        return updated
    if path != '/app.js':
        raise ValueError('Not a Connect target.')
    app = data.decode('utf-8')
    old = """  const socialMarks = {
    'external-tad-instagram': '/assets/external-links/instagram.svg',
    'external-tad-facebook': '/assets/external-links/facebook.svg'
  };
"""
    browse = """  } else if (['explore', 'prepare', 'connect'].includes(section) && !slug) renderBrowse(main, section);"""
    if app.count(old) != 1 or app.count(browse) != 1 or app.count('function renderExternalLinks() {') != 1:
        raise ValueError('Unexpected browsing code.')
    social = """const socialMarks = {
  'external-tad-instagram': '/assets/external-links/instagram.svg',
  'external-tad-facebook': '/assets/external-links/facebook.svg'
};

function renderConnectSocial() {
  const official = by('pathways', 'Official TAD links');
  const buttons = Object.entries(socialMarks).map(([id, art]) => {
    const profile = official.find(row => row.id === id);
    if (!profile) return '';
    const title = id === 'external-tad-instagram' ? 'Instagram' : 'Facebook';
    return outwardLink(profile, {title, art});
  }).join('');
  if (buttons) main.querySelector('.link-page > .link-stack').insertAdjacentHTML('afterbegin',
    `<section class="link-stack" id="social-media" aria-label="Social Media">${buttons}</section>`);
}

"""
    app = app.replace(old, '').replace('function renderExternalLinks() {', social + 'function renderExternalLinks() {')
    return app.replace(browse, """  } else if (['explore', 'prepare', 'connect'].includes(section) && !slug) {
    renderBrowse(main, section);
    if (section === 'connect') renderConnectSocial();
  }""").encode('utf-8')
