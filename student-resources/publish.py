"""TAD Hosting migration. Run this ZIP with Python 3 from your Google Cloud Shell.
Only Hosting files and releases in the two named projects are in scope.
"""
import argparse, concurrent.futures, gzip, hashlib, json, re, secrets
import subprocess, sys, time, urllib.request as http, zipfile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, quote

OLD='tad-student-resources'
NEW='bsutad'
LAB='tad-lab-manager'
SHORT='tadlabs'
API='https://firebasehosting.googleapis.com/v1beta1/'
TAG='TAD short address v1'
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
def finish(v,changes,original=None):
    blobs={}; paths={}
    for path,raw in changes.items():
        packed=gzip.compress(raw,compresslevel=9,mtime=0)
        digest=hashlib.sha256(packed).hexdigest()
        paths[path]=digest;blobs[digest]=packed
    if paths:
        resp=api(v+':populateFiles',{'files':paths})
        def upload(digest):
            require(digest in blobs,'Missing required uploaded asset.')
            request(resp['uploadUrl'].rstrip('/')+'/'+digest,'POST',blobs[digest],True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(upload,resp.get('uploadRequiredHashes',[])))
    done=api(v,{'status':'FINALIZED'},'PATCH',updateMask='status')
    require(done['status']=='FINALIZED','Could not finalize release.')
    expected={**(original or {}),**paths}
    inventory=files(v)
    require(inventory==expected,'The cloned file list or checksums differed. No traffic switched to that version.')
    print('Verified',len(expected),'files in',v,flush=True)
    return v
def readsite(site,path):
    url=base(site)+quote(path,safe='/._-')+'?tad-migration='+nonce
    raw,h=request(url)
    if h.get('Location') and path.endswith('/index.html'):raw,h=request(base(site)+path[:-10]+'?check='+nonce)
    require(not h.get('Location') and raw,'Unexpected response for '+path)
    return raw
def replace_once(text,before,after):
    require(text.count(before)==1,'Source changed: '+before[:58]+'; please review before deploying.')
    return text.replace(before,after)
def student_changes(sources,archive,use_short_lab):
    out={}
    for path,raw in sources.items():
        s=raw.decode('utf-8')
        if path=='/link-icon-state.js' or path=='/stickers.js':
            # Keep the old hash seed: Firestore stores custom icons under those keys.
            old="['tad-student-resources.web.app', 'tad-student-resources.firebaseapp.com']"
            s=replace_once(s,old,old[:-1]+", 'bsutad.web.app', 'bsutad.firebaseapp.com']")
        elif path=='/link-list.js':
            s=replace_once(s,r'/^tad-student-resources\.',r'/^(?:bsutad|tad-student-resources)\.')
        elif path=='/section-photos.js':
            s=replace_once(s,base(OLD),base(NEW))
            s=replace_once(s,'url.origin !== home',"![home, 'https://tad-student-resources.web.app'].includes(url.origin)")
        elif path=='/cloud.js':
            s=replace_once(s,base(OLD)+'/admin/',base(NEW)+'/admin/')
        elif path=='/app.js':
            shortlab="if (u.hostname === 'tad-lab-manager.web.app') u.hostname = 'tadlabs.web.app';" if use_short_lab else ''
            fix="""function setCatalog(next) {
  const localAddress = value => {
    if (typeof value !== 'string' || !/^https?:\\/\\//i.test(value)) return value;
    try {
      const u = new URL(value);
      if (['tad-student-resources.web.app','tad-student-resources.firebaseapp.com'].includes(u.hostname)) {
        u.protocol='https:'; u.hostname='bsutad.web.app';
      }
      SHORTLAB
      return u.hostname === 'bsutad.web.app' || u.hostname === 'tadlabs.web.app' ? u.href : value;
    } catch { return value; }
  };
  next = {...next, resources: next.resources.map(row => {
    const item = {...row, url: localAddress(row.url)};
    if (typeof row.source === 'string') item.source = localAddress(row.source);
    return item;
  })};""".replace('SHORTLAB',shortlab)
            s=replace_once(s,'function setCatalog(next) {',fix)
        else:
            s=s.replace(base(OLD),base(NEW))
        if use_short_lab:
            s=s.replace(base(LAB),base(SHORT))
        if path=='/data/catalog.json':
            require(len(json.loads(s)['resources'])==len(json.loads(raw)['resources']) and base(OLD) not in s,'Invalid catalog.')
        if s.encode()!=raw:out[path]=s.encode()
    out['/qr/index.html']=archive.read('qr/index.html')
    out['/qr/BSUTAD-QR-Codes.zip']=archive.read('qr/BSUTAD-QR-Codes.zip')
    out['/qr/Destinations.csv']=archive.read('qr/Destinations.csv')
    return out

def verify_page(host,path,marker,tries=15):
    url=host+path+('&' if '?' in path else '?')+'migration='+nonce
    for i in range(tries):
        try:
            raw,h=request(url,missing=True)
            if raw is not None and marker in raw: return
        except (URLError,RuntimeError,TimeoutError):
            if i==tries-1: raise
        if i+1<tries: time.sleep(3)
    raise RuntimeError('Could not verify '+host+path)

def verify_new(site,changes):
    if site==NEW:
        verify_page(base(NEW),'/',b'TAD Student Resources')
        verify_page(base(NEW),'/faculty/?person=andrew-graham',b'TAD Student Resources')
        verify_page(base(NEW),'/labs/?view=tutorials&equipment=HP',b'TAD Student Resources')
        verify_page(base(NEW),'/qr/',b'bsutad.web.app')
        verify_page(base(NEW),'/data/catalog.json',b'https://bsutad.web.app/')
        verify_page(base(NEW),'/cloud.js',b'https://bsutad.web.app/admin/')
    else:
        verify_page(base(SHORT),'/',b'TAD Lab Manager')
        verify_page(base(SHORT),'/machine.html?id=3dp-ultimaker-s5-01',b'canonical-redirect.js')
        verify_page(base(SHORT),'/canonical-redirect.js',b'https://tadlabs.web.app/')
    for path,data in changes.items():
        require(readsite(site,path)==data,'New file did not verify: '+path)

def legacy_version(direct):
    # Use HTTP routing if this Hosting backend retains query strings. Otherwise
    # use a fixed-origin browser redirect for routes with filters and fragments.
    conf={'headers':[{'glob':'**','headers':{'Cache-Control':'no-store, max-age=0'}}]}
    root=base(NEW)
    if direct:
        conf['redirects']=[{'glob':'/','statusCode':302,'location':root+'/'},
                           {'glob':'/:path*','statusCode':302,'location':root+'/:path'}]
        changes={'/index.html':b'<!doctype html><title>TAD Student Resources</title><a href="https://bsutad.web.app/">Student Resources</a>'}
    else:
        conf['redirects']=[{'regex':r'^/(?P<file>.*\.[A-Za-z0-9]{1,12})$','statusCode':302,'location':root+'/:file'}]
        conf['rewrites']=[{'glob':'**','path':'/index.html'}]
        changes={'/index.html':b'''<!doctype html><html lang="en"><meta charset="utf-8"><title>TAD Student Resources</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>location.replace("https://bsutad.web.app"+location.pathname+location.search+location.hash);</script>
<a href="https://bsutad.web.app/">Continue to TAD Student Resources</a></html>'''}
    v=api('sites/'+OLD+'/versions',{'config':conf})['name']
    return finish(v,changes)

def check_forward(host,direct):
    for path in ('/','/faculty/?person=andrew-graham','/labs/?view=tutorials&equipment=HP','/r/resource-abc/','/policies/','/data/catalog.json'):
        # Do not mistake a cached pre-migration page for an unsuccessful release.
        query=path+('&' if '?' in path else '?')+'route-check='+secrets.token_hex(5)
        raw,h=request(host+query)
        if direct or path.endswith('.json'):
            valid={base(NEW)+query}
            if path.endswith('.json') and not direct: valid.add(base(NEW)+path)
            require(h.get('Location') in valid,'Redirect mismatch on '+path)
        else:
            require(b'location.replace("https://bsutad.web.app"+location.pathname+location.search+location.hash)' in raw,
                    'Missing route forwarding on '+path)

def preview_forwarding():
    channel='bsu-check-'+nonce
    info=api('sites/'+OLD+'/channels',{'ttl':'3600s'},channelId=channel)
    host=info['url'].rstrip('/')
    require(re.fullmatch(r'https://tad-student-resources--[a-z0-9-]+\.web\.app',host),'Unexpected preview host.')
    for direct in [True,False]:
        v=legacy_version(direct)
        publish(OLD,v,TAG+' forwarding verification',channel)
        for i in range(6):
            try:
                check_forward(host,direct)
                print('Preview verified:', 'HTTP redirects including query strings.' if direct else 'Browser redirects for filtered pages and HTTP forwarding for files.')
                return v,direct
            except (RuntimeError,URLError,TimeoutError) as exc:
                if i==5 and not direct:raise
                if 'mismatch' in str(exc) and i>=2 and direct:break
                time.sleep(3)
    raise RuntimeError('Forwarding preview did not pass.')

def same_project(old,new):
    current=api('projects/'+old+'/sites/'+old)
    require(current['defaultUrl'].rstrip('/')==base(old),'Wrong project.')
    items=[];params={}
    while True:
        page=api('projects/'+old+'/sites',**params)
        items.extend(page.get('sites',[]))
        if not page.get('nextPageToken'): break
        params['pageToken']=page['nextPageToken']
    require(any(s['name'].endswith('/sites/'+new) for s in items),'bsutad is not listed under Student Resources. Check the Google account.')
    site=api('projects/'+old+'/sites/'+new)
    require(site['defaultUrl'].rstrip('/')==base(new),'Wrong destination.')

def run(mode,archive):
    global access,nonce
    require(mode=="student","This installer is for Student Resources only.")
    old,new=OLD,NEW
    nonce=secrets.token_hex(4)
    print('Hosting only:',base(old),'to',base(new),flush=True)
    access=subprocess.check_output(['gcloud','auth','print-access-token'],text=True).strip()
    require(bool(access),'Sign in to Google Cloud Shell first.')
    same_project(old,new)
    src=release(old);dest=release(new);sv=version(src);dv=version(dest)
    require(sv.startswith('sites/'+old+'/versions/'),'No active source version found.')
    if src.get('message','').startswith(TAG+' legacy'):
        require(dv,'No short release. Use the Hosting console to roll back the old release.')
        verify_new(new,{})
        if mode=='student':check_forward(base(old),'HTTP' in src['message'])
        else:verify_page(base(old),'/canonical-redirect.js',base(new).encode())
        print('Already live and checked:',base(new));return
    note=TAG+' from '+sv
    require(not dv or dest.get('message')==note,'The short site has its own live release. Stopping to protect newer work.')
    inventory=files(sv)
    print('Source:',sv,'with',len(inventory),'files. Keep this version for rollback.',flush=True)
    require('/index.html' in inventory,'Missing home page.')
    if mode=='student':
        names={'/index.html','/app.js','/cloud.js','/link-icon-state.js','/link-list.js','/section-photos.js','/stickers.js','/data/catalog.json'}
        require(names<=set(inventory),'Student Resources files changed. No release made.')
        # Include any other published code pages or data lists using the old address.
        names.update(p for p in inventory if (p.endswith(('.js','.json','.html','.csv','.webmanifest','.xml','.txt')) and not p.startswith('/assets/') and p!='/404.html' and (p.count('/')==1 or p.startswith('/data/'))))
        require(not any(p.startswith('/qr/') for p in inventory),'An existing /qr/ folder needs review first.')
        try:
            # Only link to the shorter lab address after verifying the real project.
            labready=json.loads(request(base(SHORT)+'/__/firebase/init.json')[0]).get('projectId')==LAB
            if labready:verify_page(base(SHORT),'/',b'TAD Lab Manager',2)
        except Exception:labready=False
        print('Lab links:',base(SHORT if labready else LAB))
    else:
        names=set(json.loads(archive.read('labs.json')))&set(inventory)
        require({'/canonical-redirect.js','/app.js','/404.html'}<=names,'Lab Manager build changed. No release made.')
    def read(path):return path,readsite(old,path)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        sources=dict(pool.map(read,sorted(names)))
    if mode=='student':
        changes=student_changes(sources,archive,labready)
    else:
        hashes=json.loads(archive.read('labs.json'))
        changes={}
        for path,raw in sources.items():
            require(hashlib.sha256(raw.replace(b'\r\n',b'\n')).hexdigest()==hashes[path],'The lab site has changed: '+path+'. Please review.')
            changes[path]=archive.read('labs'+path)
    print('Preparing',len(changes),'updated files. Existing media and configuration will be cloned.',flush=True)
    require(version(release(old))==sv and version(release(new))==dv,'The site changed during preparation.')
    if not dv:
        v=clone(sv,new,set(changes)&set(inventory))
        finish(v,changes,inventory)
        require(version(release(old))==sv and not version(release(new)),'Another release was published. Stopping.')
        publish(new,v,note)
        dv=v
    verify_new(new,changes)
    print('New site verified:',base(new),flush=True)
    if mode=='student':
        legacy,direct=preview_forwarding()
        label='HTTP' if direct else 'browser'
    else:
        legacy=finish(clone(sv,old,set(changes)),changes,inventory)
        label='browser'
    require(version(release(old))==sv and version(release(new))==dv,'A release changed during validation. Old site not switched.')
    print('Switching old links to',base(new),flush=True)
    publish(old,legacy,TAG+' legacy '+label+'; previous: '+sv)
    try:
        if mode=='student':
            for i in range(8):
                try:check_forward(base(old),direct);break
                except Exception:
                    if i==7:raise
                    time.sleep(3)
        else: verify_page(base(old),'/canonical-redirect.js',base(new).encode())
    except Exception:
        if version(release(old))==legacy:
            publish(old,sv,'Restore previous release after unverified redirect')
            print('Restored original release.',flush=True)
        raise
    print('COMPLETE:',base(new),'is live. Old links forward to it.')
    if mode=='student': print('QR library:',base(NEW)+'/qr/')
    else: print('Existing local estimates: https://tad-lab-manager.web.app/projects/index.html?recover=1')


if __name__=='__main__':
    # Only Student Resources; the separate Lab Manager site is already deployed.
    import io
    class Pack:
        def __init__(self):
            with zipfile.ZipFile(sys.argv[0]) as z:
                self.encoded=z.read("qr/BSUTAD-QR-Codes.zip")
            self.qr=zipfile.ZipFile(io.BytesIO(self.encoded))
        def read(self,path):
            if path=="qr/BSUTAD-QR-Codes.zip": return self.encoded
            return self.qr.read("QR-Codes/"+path[3:])
    try:
        run("student",Pack())
    except Exception as exc:
        print("STOPPED:",str(exc)[:550],file=sys.stderr)
        print("For a permission error, use the Google account that manages tad-student-resources.",file=sys.stderr)
        sys.exit(1)
