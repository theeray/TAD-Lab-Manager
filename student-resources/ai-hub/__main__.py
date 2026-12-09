"""Update the BSU TAD AI Resource Hub on Firebase Hosting only."""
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
HUB = '/r/ai-resource-hub/'
API = 'https://firebasehosting.googleapis.com/v1beta1/'
UPLOAD = 'https://upload-firebasehosting.googleapis.com/upload/' + SITE + '/versions/'
CHANNEL = SITE + '/channels/live'
FILES = {
    '/collections.js': '5a81adf16cd40d6ad3556778c9012b19b292858810a88879ff321e144aac8d03',
    '/assets/ai/tad-ai-procedural-guidelines.pdf': None,
    '/assets/ai/tad-ai-indicators.pdf': None,
    '/assets/ai/school-of-abstractions.webp': None,
}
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
    return request(HOST + quote(path, safe='/._-') + '?ai-hub-check=' + secrets.token_hex(8))


def changes_for(before, payload, original):
    # Firebase lists hashes of compressed blobs. The before manifest is based on
    # actual file bytes so it works with any Hosting gzip implementation.
    def check(path):
        allowed = [before[path]]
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
            require(b'TAD Student Resources' in read(HUB), 'The AI Hub did not return the TAD app.')
            return
        except (RuntimeError, URLError, TimeoutError):
            if attempt == 9:
                raise
            if attempt == 1:
                print('Waiting for the updated files to reach the public site…', flush=True)
            time.sleep(3)


def run(before, payload, check_only=False):
    require(before == FILES and set(payload) == set(FILES), 'Unexpected upload list.')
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
        print('Already live and verified:', HOST + HUB)
        return
    print('Updating only:', ', '.join(sorted(changes)), flush=True)
    if check_only:
        print('Preflight passed. No files or releases changed.')
        return
    staged = stage(source, original, changes)
    require(current() == snapshot, 'A newer release was published. No traffic switched. Run this command again.')
    release = publish(staged, 'TAD AI Resource Hub; previous version: ' + source)
    expected = (staged, release['name'].rsplit('/', 1)[-1])
    try:
        verify(payload)
    except Exception:
        if current() == expected:
            publish(source, 'Restore Student Resources after TAD AI Resource Hub verification failed')
            require(current()[0] == source, 'Check Hosting release history to confirm rollback: ' + source)
            print('Verification failed. Restored the prior release:', source, flush=True)
        else:
            print('A different release is now live. It was left untouched.', flush=True)
        raise
    require(current() == expected, 'Another release has replaced this one. Review the live site.')
    print('COMPLETE: live and verified:', HOST + HUB)



def main():
    global access
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Check Hosting without publishing.')
    args = parser.parse_args()
    with zipfile.ZipFile(sys.argv[0]) as archive:
        payload = {path: archive.read('site' + path) for path in FILES}
    for path, data in payload.items():
        require(data and (not path.endswith('.pdf') or data.startswith(b'%PDF-')), 'Invalid file: '+path)
    print('Hosting only: AI resources and AI exploration at', HOST + HUB, flush=True)
    access = subprocess.check_output(['gcloud', 'auth', 'print-access-token'], text=True).strip()
    require(access, 'Authorize the Google account managing tad-student-resources.')
    run(FILES, payload, args.check)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('STOPPED:', str(exc)[:500], file=sys.stderr)
        sys.exit(1)
