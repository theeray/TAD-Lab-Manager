"""Publish the TAD Connect social links to bsutad.web.app. Hosting only."""


import argparse
import concurrent.futures
import gzip
import hashlib
import json
import re
import secrets
import subprocess
import sys
import time
import urllib.request as http
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit

PROJECT = 'tad-student-resources'
SITE = 'sites/bsutad'
HOST = 'https://bsutad.web.app'
CONNECT = '/connect/'
API = 'https://firebasehosting.googleapis.com/v1beta1/'
UPLOAD = 'https://upload-firebasehosting.googleapis.com/upload/' + SITE + '/versions/'
CHANNEL = SITE + '/channels/live'


access = None


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


opener = http.build_opener(NoRedirect())


def request(url, method='GET', data=None, authenticated=False):
    headers = {'Cache-Control': 'no-cache', 'Accept-Encoding': 'identity',
               'User-Agent': 'TAD-Connect-Hosting/1.0'}
    if authenticated:
        require(url.startswith((API, UPLOAD)), 'Unexpected authenticated endpoint.')
        headers['Authorization'] = 'Bearer ' + access
    if isinstance(data, dict):
        headers['Content-Type'] = 'application/json'
        data = json.dumps(data).encode()
    elif data is not None:
        headers['Content-Type'] = 'application/octet-stream'
    req = http.Request(url, method=method, headers=headers, data=data)
    for attempt in range(4):
        try:
            with opener.open(req, timeout=75) as response:
                content = response.read()
                return gzip.decompress(content) if response.headers.get('Content-Encoding') == 'gzip' else content
        except HTTPError as exc:
            if method != 'GET' or attempt == 3 or exc.code not in (429, 500, 502, 503, 504):
                try:
                    why = json.loads(exc.read())['error']['message'][:300]
                except Exception:
                    why = exc.reason
                raise RuntimeError(f'{method} {urlsplit(url).path}: HTTP {exc.code} {why}') from None
        except (URLError, TimeoutError):
            if attempt == 3 or method != 'GET':
                raise
        time.sleep(2 ** attempt)


def api(path, body=None, method=None, **params):
    require('..' not in path and not path.startswith('/'), 'Invalid Hosting resource.')
    url = API + path + ('?' + urlencode(params) if params else '')
    raw = request(url, method or ('POST' if body is not None else 'GET'), body, True)
    return json.loads(raw or b'{}')


def valid_version(name):
    require(re.fullmatch(SITE + '/versions/[A-Za-z0-9_-]+', name), 'Unexpected Hosting site or version.')
    return name


def current():
    release = api(CHANNEL)['release']
    return (valid_version(release['version']['name']), release['name'].rsplit('/', 1)[-1])


def publish(version, message):
    return api(CHANNEL + '/releases', {'message': message}, versionName=valid_version(version))


def inventory(version):
    found = {}
    params = {'pageSize': 1000}
    while True:
        page = api(valid_version(version) + '/files', **params)
        for item in page.get('files', []):
            found['/' + item['path'].lstrip('/')] = item['hash']
        if not page.get('nextPageToken'):
            return found
        params['pageToken'] = page['nextPageToken']


def read(path):
    if path.endswith('/index.html'):
        path = path[:-10]
    return request(HOST + quote(path, safe='/._-') + '?tad-connect-check=' + secrets.token_hex(8))


def clone(source, skip):
    body = {'sourceVersion': valid_version(source), 'finalize': False}
    if skip:
        escaped = [re.escape(p[1:]).replace(r'\-', '-') for p in sorted(skip)]
        body['exclude'] = {'regexes': ['^/?(' + '|'.join(escaped) + ')$']}
    op = api(SITE + '/versions:clone', body)
    for _ in range(150):
        if op.get('done'):
            break
        time.sleep(2)
        op = api(op['name'])
    require(op.get('done') and 'response' in op, 'Clone failed: ' + str(op.get('error', 'timeout')))
    name = valid_version(op['response']['name'])
    require(name != source, 'Firebase did not create a separate version.')
    return name


def stage(source, original, changes):
    version = clone(source, original.keys() & changes.keys())
    blobs, paths = {}, {}
    for path, data in changes.items():
        packed = gzip.compress(data, compresslevel=9, mtime=0)
        digest = sha(packed)
        blobs[digest] = packed
        paths[path] = digest
    response = api(version + ':populateFiles', {'files': paths})

    def upload(digest):
        require(digest in blobs, 'Unexpected Hosting upload request.')
        endpoint = response['uploadUrl'].rstrip('/')
        require(endpoint == UPLOAD + version.rsplit('/', 1)[-1] + '/files', 'Unexpected upload destination.')
        request(endpoint + '/' + digest, 'POST', blobs[digest], True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(upload, response.get('uploadRequiredHashes', [])))
    final = api(version, {'status': 'FINALIZED'}, 'PATCH', updateMask='status')
    require(final.get('status') == 'FINALIZED', 'The new version did not finalize.')
    require(api(version).get('config', {}) == api(source).get('config', {}),
            'Hosting configuration differs. No release was made.')
    expected = {**original, **paths}
    for attempt in range(7):
        actual = inventory(version)
        if expected == actual:
            print('Verified Hosting settings and all', len(expected), 'files.', flush=True)
            return version
        if attempt < 6:
            time.sleep(2)
    different = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
    raise RuntimeError('Staged files differ: ' + ', '.join(different[:5]) + '. No release was made.')


PATHS = ('/app.js', '/index.html')
KNOWN = {
    ('8a7ff9f50e78ea9ef9847b1f8858b17a2d5fceed548656ce878cc5d25ce7741d', '1bfaecea20ff1334544bb34a3d45a4f0c0450929b4271ee46ec52af7a5f4f56f'):
        ('204e13bca4270780ffb276f6c8c5107cd9d9fbfb6d56dc37cfd30fb34a5c21ad', 'd66f289949088b6cc0b6892d2a0df8a90a75fde52c6e323818c07404e5f13ad1'),
    ('d465e9166e9f96045d399962e6adfdb6122e38084262c4504f43b94ec1c3df04', '639200ba87fe9e15aff68d5817c9aa7d88bfb5abd47d791f2815dfc542673987'):
        ('6c1c0ab6e5787314661d6864497b0641504060325838c9dd4627e773f520bbdb', 'd7bad397b029acbc0faaf40892b50a9c62447fac632b71104a0051a6a31518af'),
    ('97c11e5d913eeaa24de9cb1415c7ebe51f9aa238714283ac9c912a9466e187dc', '5c3b039e3936b1da0ce69c8832ee3010384008b7ac6389957f32e10be0e1a7b6'):
        ('3f118c0b93ffb98251bb652b49a2643437609a7edb9139adddd87dbaffb7f2c9', '8c8adc49464189defa3e9d3775ebeb427f47ef132aa753f75c8c0a22a436a3d3'),
}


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


def fingerprints(pair):
    return tuple(sha(pair[path]) for path in PATHS)


def prepare(live):
    original = fingerprints(live)
    if original in KNOWN.values():
        return live
    require(original in KNOWN, 'The live app and homepage do not match a reviewed version. No release was made.')
    result = {path: patch(path, live[path]) for path in PATHS}
    require(fingerprints(result) == KNOWN[original], 'The Connect patch did not match the reviewed result.')
    return result


def verify(payload):
    for attempt in range(10):
        try:
            for path in PATHS:
                require(read(path) == payload[path], 'Public file did not verify: ' + path)
            require(read(CONNECT) == payload['/index.html'], 'Connect did not return the updated app.')
            return
        except (RuntimeError, URLError, TimeoutError):
            if attempt == 9:
                raise
            if attempt == 1:
                print('Waiting for Firebase Hosting to refresh…', flush=True)
            time.sleep(3)


def run(check_only=False):
    meta = api('projects/' + PROJECT + '/' + SITE)
    require(meta.get('defaultUrl', '').rstrip('/') == HOST, 'Unexpected Hosting project or address.')
    snapshot = current()
    source = snapshot[0]
    original = inventory(source)
    require(set(PATHS) <= original.keys(), 'The app or homepage is missing. No release was made.')
    print('Current version:', source, 'with', len(original), 'files.', flush=True)
    live = {path: read(path) for path in PATHS}
    payload = prepare(live)
    changes = {path: data for path, data in payload.items() if data != live[path]}
    require(current() == snapshot, 'The site changed during preflight. Run this command again.')
    if not changes:
        verify(payload)
        print('Already live and verified:', HOST + CONNECT)
        return
    print('Updating only:', ', '.join(sorted(changes)), flush=True)
    if check_only:
        print('Preflight passed. No files or releases changed.')
        return
    staged = stage(source, original, changes)
    require(current() == snapshot, 'A newer release was published. No traffic switched. Run this command again.')
    release = publish(staged, 'TAD Connect social links; previous version: ' + source)
    expected = staged, release['name'].rsplit('/', 1)[-1]
    try:
        verify(payload)
    except Exception:
        if current() == expected:
            publish(source, 'Restore Student Resources after Connect verification failed')
            require(current()[0] == source, 'Check Hosting release history to confirm rollback: ' + source)
            print('Restored the prior release:', source, flush=True)
        else:
            print('A different release is now live. It was left untouched.', flush=True)
        raise
    require(current() == expected, 'Another release has replaced this one. Review the live site.')
    print('COMPLETE: live and verified:', HOST + CONNECT)


def main():
    global access
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Check the live app without making changes.')
    args = parser.parse_args()
    print('Firebase Hosting only:', HOST + CONNECT, flush=True)
    access = subprocess.check_output(['gcloud', 'auth', 'print-access-token'], text=True).strip()
    require(access, 'Please authorize Cloud Shell first.')
    run(args.check)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('STOPPED:', str(exc)[:500], file=sys.stderr)
        sys.exit(1)
