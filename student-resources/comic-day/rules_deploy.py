"""Preserve current Firestore rules, adding only the 2027 Comic Day RSVP block."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

PROJECT = 'projects/tad-student-resources'
NUMBER = 'projects/367360856916'
DB = PROJECT + '/databases/default'  # literal name, distinct from (default)
ATTACHMENT = 'firestore.googleapis.com/' + NUMBER + '/databases/default'
RELEASE = PROJECT + '/releases/cloud.firestore/default'
COLLECTION = 'comicDay2027Rsvps'
RULES = 'https://firebaserules.googleapis.com/v1/'
FIRESTORE = 'https://firestore.googleapis.com/v1/'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def call(token, path, data=None, method=None):
    method = method or ('GET' if data is None else 'POST')
    endpoint = FIRESTORE if path == DB else RULES
    req = Request(endpoint + path, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'
    }, data=None if data is None else json.dumps(data).encode())
    try:
        with build_opener(NoRedirect()).open(req, timeout=40) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f'Firestore {method} {path}: HTTP {exc.code}. '
                           'Check access to the named database and Firebase Rules.') from None
    except (URLError, TimeoutError, ValueError):
        raise RuntimeError(f'Could not verify Firestore {method} {path}. Check the Firebase console.') from None


# Mask strings/comments without shifting offsets. Never guess where to insert a
# block in an unfamiliar layout or permit an overlapping wildcard to grant access.
MASK = re.compile(r"""//[^\r\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*" """, re.S | re.X)
ROOT = re.compile(r'\s*(?:rules_version\s*=\s*\?+\s*;\s*)?service\s+cloud\.firestore\s*\{'
                  r'\s*match\s+/databases/\{\w+\}/documents\s*\{')
MATCH = re.compile(r'match\s+(/(?:[\w.-]+|\{\w+(?:=\*\*)?\})(?:/(?:[\w.-]+|\{\w+(?:=\*\*)?\}))*)\s*\{')
DENY = re.compile(r'(?:\s*allow\s+[\w,\s]+:\s*if\s+false\s*;?)*\s*')


def close_brace(code, start):
    depth = 1
    for m in re.finditer(r'[{}]', code[start:]):
        depth += 1 if m[0] == '{' else -1
        if depth == 0:
            return start + m.start()
    raise RuntimeError('Unrecognized Firestore rule boundaries. No automatic change.')


def merge(content, snippet):
    snippet = snippet.strip()
    invisible = lambda m: (' ' if m[0].startswith('/') else '?') * len(m[0])
    block = MASK.sub(invisible, snippet)
    offset = len(block) - len(block.lstrip())
    start_match = MATCH.match(block, offset)
    require(start_match and start_match[1].startswith('/' + COLLECTION + '/{')
            and close_brace(block, start_match.end()) == len(snippet) - 1,
            'Unexpected attendance rules snippet.')
    code = MASK.sub(invisible, content)
    root = ROOT.match(code)
    require(root, 'Expected a single Firestore documents block. Review rules before deploying.')
    end = close_brace(code, root.end())
    require(code[end+1:].strip() == '}', 'Unexpected extra Firestore rules scope.')
    cursor, present = root.end(), False
    while cursor < end:
        if code[cursor].isspace():
            cursor += 1
            continue
        func = re.compile(r'function\s+\w+\s*\([^)]*\)\s*\{').match(code, cursor)
        match = MATCH.match(code, cursor)
        require(func or match, 'Unrecognized top-level Firestore rule. Manual review required.')
        start = (match or func).end()
        stop = close_brace(code, start)
        require(stop < end, 'Unexpected Firestore rule nesting.')
        if match:
            key = match[1].split('/')[1]
            if key.startswith('{'):
                require(DENY.fullmatch(code[start:stop]), 'Overlapping Firestore wildcard. Manual review required.')
            if key == COLLECTION:
                require(not present and content[cursor:stop+1] == snippet[offset:],
                        'Different attendance rules already exist. No automatic change.')
                present = True
        cursor = stop + 1
    return content if present else content[:root.end()] + '\n    ' + snippet + '\n' + content[root.end():]


def valid_ruleset(name):
    require(re.fullmatch(r'projects/(?:tad-student-resources|367360856916)/rulesets/[\w-]+', name),
            'Unexpected Firebase ruleset name.')
    return name


def install_rules(access_token, snippet, check_only=False):
    """Return a conditional rollback function. check_only compiles without publishing."""
    def api(*args):
        return call(access_token, *args)

    def current():
        release = api(RELEASE)
        require(release['name'] in (RELEASE, RELEASE.replace(PROJECT, NUMBER)) and release.get('updateTime'),
                'Could not confirm the current Firestore release.')
        return valid_ruleset(release['rulesetName']), release['updateTime']

    def switch(expected, target):
        # Rules releases have no etag precondition. Compare name AND updateTime
        # immediately before a patch; never force a rollback over a later edit.
        require(current() == expected, 'Firestore rules changed during deployment. No overwrite attempted.')
        try:
            api(RELEASE, {'release': {'name': RELEASE, 'rulesetName': target}}, 'PATCH')
        except RuntimeError:
            if current()[0] != target:
                raise
        result = current()
        require(result[0] == target, 'Could not verify the Firestore release. Review rules in Firebase.')
        return result

    db = api(DB)
    require(db.get('name') in (DB, DB.replace(PROJECT, NUMBER)) and db.get('databaseEdition') == 'ENTERPRISE'
            and db.get('type') == 'FIRESTORE_NATIVE', 'Expected Enterprise Firestore Native database named default.')
    previous = current()
    active = api(previous[0])
    require(active.get('attachmentPoint') == ATTACHMENT, 'Could not confirm the ruleset attachment for default.')
    files = active['source']['files']
    require(len(files) == 1, 'Multiple Firestore rule files require manual review.')
    original = files[0]['content']
    updated = merge(original, snippet)
    if updated == original:
        print('The event attendance rules are already installed.', flush=True)
        return lambda: None
    source = {'files': [{'name': files[0]['name'], 'content': updated}]}
    test = api(PROJECT + ':test', {'source': source})
    errors = [x.get('sourcePosition', {}).get('line', '?') for x in test.get('issues', []) if x.get('severity') != 'WARNING']
    require(not errors, 'Firebase rejected the merged rules at line(s): ' + str(errors))
    if check_only:
        print('Attendance rules compiled. No rules published.', flush=True)
        return lambda: None
    created = api(PROJECT + '/rulesets', {'source': source, 'attachmentPoint': ATTACHMENT})
    new = valid_ruleset(created['name'])
    require(created.get('attachmentPoint') == ATTACHMENT and new != previous[0],
            'Could not confirm the new ruleset attachment.')
    print('Previous attendance database ruleset:', previous[0], flush=True)
    installed = switch(previous, new)
    print('Installed event rules on Firestore database default.', flush=True)

    def rollback():
        switch(installed, previous[0])
        print('Restored the previous Firestore rules.', flush=True)
    return rollback
