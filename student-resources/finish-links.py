"""Finish TAD Student Resources forwarding only. Verify the original and destination releases first."""
import concurrent.futures, gzip, hashlib, json, re, secrets
import subprocess, sys, time, urllib.request as http
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, quote

OLD='tad-student-resources'
NEW='bsutad'
API='https://firebasehosting.googleapis.com/v1beta1/'
TAG='TAD Student Resources link forwarding'
def base(site):
    return 'https://'+site+'.web.app'
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self,*a): return None
opener=http.build_opener(NoRedirect())
def request(url,method='GET',data=None,authorized=False,missing=False):
    headers={'Cache-Control':'no-cache','User-Agent':'TAD-Hosting-Migration/1.0'}
    if authorized:
        require(url.startswith(API) or url.startswith('https://upload-firebasehosting.googleapis.com/upload/sites/'),'Unexpected API endpoint.')
        headers['Authorization']='Bearer '+access
    if isinstance(data,dict):
        data=json.dumps(data).encode()
        headers['Content-Type']='application/json'
    elif data is not None:
        headers['Content-Type']='application/octet-stream'
    req=http.Request(url,method=method,data=data,headers=headers)
    for attempt in range(4):
        try:
            with opener.open(req,timeout=90) as response:
                return response.read(),response.headers
        except HTTPError as ex:
            if ex.code==404 and missing: return None,None
            if not authorized and ex.code in (301,302,303,307,308): return b'',ex.headers
            if method=='GET' and ex.code in (429,500,502,503,504) and attempt<3:
                time.sleep(2**attempt);continue
            try: why=json.loads(ex.read())['error']['message'][:440]
            except Exception: why=ex.reason
            raise RuntimeError(f'{method} {urlsplit(url).path}: HTTP {ex.code} {why}') from None
        except (URLError,TimeoutError):
            if attempt==3 or method!='GET': raise
            time.sleep(2**attempt)
def api(path,body=None,method=None,missing=False,**params):
    require('..' not in path and not path.startswith('/'),'Invalid resource.')
    raw,_=request(API+path+('?' + urlencode(params) if params else ''),method or ('POST' if body is not None else 'GET'),body,True,missing)
    return None if raw is None else json.loads(raw or b'{}')
def files(version):
    result={}; params={'pageSize':1000}
    while True:
        page=api(version+'/files',**params)
        for item in page.get('files',[]):
            result['/'+item['path'].lstrip('/')]=item['hash']
        if not page.get('nextPageToken'): return result
        params['pageToken']=page['nextPageToken']
def release(site):
    return (api('sites/'+site+'/channels/live',missing=True) or {}).get('release') or {}
def version(rel):
    return (rel.get('version') or {}).get('name','')
def publish(site,v,description,channel='live'):
    require(v.startswith('sites/'+site+'/versions/'),'Unexpected release target.')
    return api('sites/'+site+'/channels/'+channel+'/releases',{'message':description},versionName=v)
def clone(src,site,skip):
    data={'sourceVersion':src,'finalize':False}
    if skip:
        data['exclude']={'regexes':['^/?('+ '|'.join(re.escape(p[1:]).replace(r'\-', '-') for p in skip) +')$']}
    op=api('sites/'+site+'/versions:clone',data)
    for _ in range(150):
        if op.get('done'): break
        time.sleep(2);op=api(op['name'])
    require(op.get('done') and 'response' in op,'Clone failed: '+str(op.get('error','timeout')))
    v=op['response']['name']
    require(v.startswith('sites/'+site+'/versions/'),'Unexpected clone result.')
    return v

SOURCE='sites/tad-student-resources/versions/104143707a2907bb'
TARGET='sites/bsutad/versions/3ba24ea63ef7309b'
PAGE=b'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TAD Student Resources | Bemidji State University</title>
<script>location.replace("https://bsutad.web.app"+location.pathname+location.search+location.hash);</script>
</head><body><p><a href="https://bsutad.web.app/">Continue to TAD Student Resources</a></p></body></html>'''
def cachebust(path):
    return path+('&' if '?' in path else '?')+'tadcheck='+secrets.token_hex(5)

def verify_target():
    require(version(release(NEW))==TARGET,'The short site changed. Check its release before switching.')
    for path,marker in [('/',b'TAD Student Resources'),('/qr/',b'QR code library'),
             ('/faculty/?person=andrew-graham',b'TAD Student Resources'),
             ('/labs/?view=tutorials&equipment=HP',b'TAD Student Resources'),
             ('/data/catalog.json',b'https://bsutad.web.app/')]:
        raw,_=request(base(NEW)+cachebust(path))
        require(marker in raw,'Cannot verify the short site: '+path)

def stage():
    inventory=files(SOURCE)
    require(len(inventory)==318 and '/index.html' in inventory,'Source inventory changed. Stopping.')
    # Keep the original inventory intact except for the page entry points.
    pages={p for p in inventory if p.endswith('/index.html') or p=='/404.html'}
    v=clone(SOURCE,OLD,pages)
    print('Preparing forwarding release:',v,flush=True)
    raw=gzip.compress(PAGE,compresslevel=9,mtime=0)
    digest=hashlib.sha256(raw).hexdigest()
    replacements={p:digest for p in pages}
    resp=api(v+':populateFiles',{'files':replacements})
    for key in resp.get('uploadRequiredHashes',[]):
        require(key==digest,'Unexpected upload request.')
        request(resp['uploadUrl'].rstrip('/')+'/'+key,'POST',raw,True)
    # Forward navigations in the browser so query strings and fragments survive.
    # Real downloads and data files use HTTP redirects, never an HTML interstitial.
    config={'headers':[{'glob':'**','headers':{'Cache-Control':'no-store, max-age=0'}}],
            'rewrites':[{'glob':'**','path':'/index.html'}],
            'redirects':[{'glob':'/'+d+'/:rest*','location':base(NEW)+'/'+d+'/:rest','statusCode':302}
                         for d in ('assets','data')]}
    final=api(v,{'status':'FINALIZED','config':config},'PATCH',updateMask='status,config')
    require(final['status']=='FINALIZED','Preview did not finalize.')
    expected={**inventory,**replacements}
    for i in range(7):
        actual=files(v)
        if actual==expected:
            print('Verified all',len(actual),'files, including the new forwarding page.',flush=True)
            return v
        if i<6:time.sleep(2)
    different=sorted(k for k in expected.keys() & actual.keys() if actual[k]!=expected[k])
    raise RuntimeError('Preview differs. Missing: %s; extra: %s; different: %s' %
        (sorted(expected.keys()-actual.keys())[:4],sorted(actual.keys()-expected.keys())[:4],different[:4]))

def confirm(host):
    for path in ['/','/faculty/?person=andrew-graham','/labs/?view=tutorials&equipment=HP',
                 '/policies/','/r/resource-abc/']:
        raw,_=request(host+cachebust(path))
        require(raw==PAGE,'Forwarding page unavailable at '+path)
    for path in ['/data/catalog.json','/assets/galleries/gallery-x-use-contract.pdf']:
        q=cachebust(path)
        _,h=request(host+q)
        require(h.get('Location') in (base(NEW)+path,base(NEW)+q),'File did not redirect: '+path)

def confirm_retry(host):
    for i in range(10):
        try:
            confirm(host)
            return
        except (RuntimeError,URLError,TimeoutError) as exc:
            if i==9:raise
            if i==2:print('Waiting for Hosting to refresh:',str(exc)[:140],flush=True)
            time.sleep(3)

def main():
    global access
    access=subprocess.check_output(['gcloud','auth','print-access-token'],text=True).strip()
    require(access,'Please authorize Cloud Shell.')
    for site in (OLD,NEW):
        meta=api('projects/'+OLD+'/sites/'+site)
        require(meta.get('defaultUrl','').rstrip('/')==base(site),'Unexpected Hosting project or site.')
    verify_target()
    src=release(OLD)
    if src.get('message','').startswith(TAG):
        confirm_retry(base(OLD))
        print('COMPLETE: old links are already forwarding to https://bsutad.web.app/')
        return
    require(version(src)==SOURCE,'The original site changed. No release was made.')
    print('Verified the new site. Only the old address will change.',flush=True)
    v=stage()
    channel='links-'+secrets.token_hex(4)
    info=api('sites/'+OLD+'/channels',{'ttl':'3600s'},channelId=channel)
    publish(OLD,v,TAG+' preview',channel)
    host=info.get('url','').rstrip('/')
    if not host:host=api('sites/'+OLD+'/channels/'+channel)['url'].rstrip('/')
    require(re.fullmatch(r'https://tad-student-resources--[a-z0-9-]+\.web\.app',host),'Unexpected preview URL.')
    print('Checking preview:',host,flush=True)
    confirm_retry(host)
    require(version(release(OLD))==SOURCE and version(release(NEW))==TARGET,'A live site changed during verification.')
    print('Preview passed. Switching the original address.',flush=True)
    publish(OLD,v,TAG+' to bsutad.web.app')
    try:
        confirm_retry(base(OLD))
    except Exception:
        if version(release(OLD))==v:
            publish(OLD,SOURCE,'Restore original Student Resources after failed link checks')
            print('Restored the original site.',flush=True)
        raise
    print('COMPLETE: old links forward to https://bsutad.web.app/ including page filters and section anchors.')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('STOPPED:',str(exc)[:480],file=sys.stderr)
        sys.exit(1)
