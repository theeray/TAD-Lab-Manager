"""Publish Comic Book in a Day and its private attendance inbox to BSU TAD."""
import argparse
import concurrent.futures
import gzip
import hashlib
import json
import re
import secrets
import socket
import subprocess
import sys
import time
import urllib.request as http
import zipfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit

PROJECT = 'tad-student-resources'
SITE = 'sites/bsutad'
HOST = 'https://bsutad.web.app'
EVENT = '/events/comic-book-in-a-day/'
API = 'https://firebasehosting.googleapis.com/v1beta1/'
UPLOAD = 'https://upload-firebasehosting.googleapis.com/upload/' + SITE + '/versions/'
CHANNEL = SITE + '/channels/live'
SHARED = {'/app.js', '/index.html', '/collections.js', '/link-lists.css', '/data/collections.json', '/data/catalog.json',
          '/comic-day.css', '/comic-day.js', '/comic-attendance.js',
          '/comic-book-in-a-day.js', '/comic-book-in-a-day.css'}
access = None
ALBUM_PAGE = 'bae81ba873f46a9b96635f3b832d078a843072500ff40cb5ffc71be92f15e1f4'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def allowed_before(value):
    # A scalar is the unmodified site's checksum (or absent). A pair also
    # accepts that path's exact bytes from the previous Comic Day release.
    return value if isinstance(value, list) else [value]


def validate(before, payload):
    require(isinstance(before, dict) and before and before.keys() == payload.keys(),
            'The package must include one before-checksum for each target file.')
    for path, value in before.items():
        require(re.fullmatch(r'/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*', path)
                and '..' not in path and
                (path in SHARED or path.startswith((EVENT, '/assets/comic-book-in-a-day/', '/assets/comic-day/'))),
                'Unexpected path in the Comic Book in a Day package: ' + path)
        hashes = allowed_before(value)
        require((not isinstance(value, list) or len(hashes) == 2
                 or (path in ('/comic-day.css', '/comic-day.js') and len(hashes) == 3)
                 or (path == '/comic-day.js' and len(hashes) == 4 and hashes[-1] == ALBUM_PAGE)
                 or (path in ('/app.js', '/index.html') and len(hashes) in (5, 6)))
                and all((i == 0 and digest is None) or
                        (isinstance(digest, str) and re.fullmatch('[0-9a-f]{64}', digest))
                        for i, digest in enumerate(hashes)),
                'Invalid previous SHA-256 for ' + path)
        require(payload[path], 'Empty file: ' + path)


def package(archive):
    names = archive.namelist()
    require(len(names) == len(set(names)), 'Duplicate entries in the release ZIP.')
    before = json.loads(archive.read('before.json'))
    payload = {p[6:]: archive.read(p) for p in names if p.startswith('public/') and not p.endswith('/')}
    validate(before, payload)
    return before, payload


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


opener = http.build_opener(NoRedirect())


def request(url, method='GET', data=None, authenticated=False):
    headers = {'Cache-Control': 'no-cache', 'Accept-Encoding': 'identity',
               'User-Agent': 'TAD-Comic-Book-Hosting/1.0'}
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
        except (URLError, TimeoutError, socket.gaierror) as exc:
            reason = getattr(exc, 'reason', exc)
            # DNS resolution failed before connecting. Never replay a write
            # after an ambiguous timeout or a server response.
            if isinstance(reason, socket.gaierror) and reason.errno == socket.EAI_AGAIN:
                host = urlsplit(url).hostname
                if attempt == 3:
                    raise RuntimeError(f'Could not resolve {host} for {method} after four tries.') from None
                print(f'DNS lookup for {host} failed temporarily. Retrying…', flush=True)
            elif attempt == 3 or method != 'GET':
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
    return request(HOST + quote(path, safe='/._-') + '?tad-comic-check=' + secrets.token_hex(8))


def changes_for(before, payload, original):
    # Firebase lists hashes of compressed blobs. The before manifest is based on
    # actual file bytes so it works with any Hosting gzip implementation.
    def check(path):
        allowed = allowed_before(before[path])
        if path in original:
            data = read(path)
            if data == payload[path]:
                return None
            require(sha(data) in allowed,
                    'This file has changed since the package was prepared: ' + path + '. No release was made.')
        else:
            require(allowed[0] is None, 'A file to update is missing: ' + path + '. No release was made.')
        return path
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        return {p: payload[p] for p in pool.map(check, sorted(payload)) if p is not None}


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

    for digest in response.get('uploadRequiredHashes', []):
        upload(digest)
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


def verify(payload):
    def check(path):
        require(read(path) == payload[path], 'Public file did not verify: ' + path)
    for attempt in range(10):
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                list(pool.map(check, payload))
            if EVENT + 'index.html' not in payload:
                require(b'TAD Student Resources' in read(EVENT), 'Event route did not return the TAD app.')
            return
        except (RuntimeError, URLError, TimeoutError):
            if attempt == 9:
                raise
            if attempt == 1:
                print('Waiting for the updated files to reach the public site…', flush=True)
            time.sleep(3)


def run(before, payload, check_only=False, configure=None):
    validate(before, payload)
    meta = api('projects/' + PROJECT + '/' + SITE)
    require(meta.get('defaultUrl', '').rstrip('/') == HOST, 'Unexpected Hosting project or address.')
    snapshot = current()
    source = snapshot[0]
    original = inventory(source)
    require('/index.html' in original, 'The Student Resources homepage could not be located.')
    print('Current live version:', source, 'with', len(original), 'files.', flush=True)
    changes = changes_for(before, payload, original)
    require(current() == snapshot, 'A new release appeared during checks. Run this command again.')
    if not changes:
        verify(payload)
        if configure:
            configure(check_only)
        print('Already live and verified:', HOST + EVENT)
        return
    print('Updating only:', ', '.join(sorted(changes)), flush=True)
    if check_only:
        if configure:
            configure(True)
        print('Preflight passed. No files or releases changed.')
        return
    staged = stage(source, original, changes)
    require(current() == snapshot, 'A newer release was published. No traffic switched. Run this command again.')
    revert = configure(False) if configure else lambda: None
    try:
        require(current() == snapshot, 'Hosting changed while updating rules. No traffic switched.')
        release = publish(staged, 'Comic Book in a Day; previous version: ' + source)
    except Exception:
        # A timed-out release may have succeeded. Never undo rules under a new site.
        if current() == snapshot:
            revert()
        raise
    expected = (staged, release['name'].rsplit('/', 1)[-1])
    try:
        verify(payload)
    except Exception:
        if current() == expected:
            publish(source, 'Restore Student Resources after Comic Book in a Day verification failed')
            require(current()[0] == source, 'Check Hosting release history to confirm rollback: ' + source)
            print('Verification failed. Restored the prior release:', source, flush=True)
            revert()
        else:
            print('A different release is now live. It was left untouched.', flush=True)
        raise
    require(current() == expected, 'Another release has replaced this one. Review the live site.')
    print('COMPLETE: live and verified:', HOST + EVENT)


def main():
    global access
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify the existing site without deploying.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--cover-only', action='store_true',
                      help='Restore the undated group cover on the existing album-enabled event page.')
    mode.add_argument('--layout-only', action='store_true',
                        help='Update just the event album, dots and Connect link placement on the existing site.')
    args = parser.parse_args()
    with zipfile.ZipFile(sys.argv[0]) as archive:
        before, payload = package(archive)
        snippet = archive.read('comic-day.rules').decode('utf-8')
    if args.cover_only:
        print('Hosting only: restore the undated cover on the event homepage.', flush=True)
        require(sha(read('/assets/comic-day/group.jpg')) == 'a64d8ab705c79f132944d5fb10efbe3200d2db0bb77394983ee2c2176c56a312',
                'The original undated cover is missing or has changed. No release was made.')
        before = {'/comic-day.js': ALBUM_PAGE}
        payload = {'/comic-day.js': payload['/comic-day.js']}
        configure = None
    elif args.layout_only:
        print('Hosting only: Comic Day album, dots and Connect links.', flush=True)
        before = {'/app.js': '37a79753252d500e8349cd2eaed3449a97d233b9407bdcf968f73b74c9e40f26',
                  '/comic-day.css': '17a5993928a23f09636f36d8378c0defd3c57a2d654a56d5b2170bcc4de02a30',
                  '/comic-day.js': ['a32ab18e3c52a70c26a7c4a9c2de6aa8dda1879321ccdf4b174aa397fc52f2ae', ALBUM_PAGE],
                  '/assets/comic-day/gallery.js': None}
        before.update({p: None for p in payload if p.startswith('/assets/comic-day/album/')})
        payload = {p: payload[p] for p in before}
        configure = None
    else:
        from rules_deploy import install_rules
        print('Student Resources: event page and private attendance rules:', HOST + EVENT, flush=True)
        configure = lambda check: install_rules(access, snippet, check_only=check)
    access = subprocess.check_output(['gcloud', 'auth', 'print-access-token'], text=True).strip()
    require(access, 'Please authorize Cloud Shell first.')
    run(before, payload, args.check, configure)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('STOPPED:', str(exc)[:500], file=sys.stderr)
        sys.exit(1)
