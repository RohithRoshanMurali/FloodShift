"""No network by default. Only the pinned index and explicitly bound member ranges."""
import gzip, hashlib, http.client, io, json, re, time, ssl
from urllib.parse import urlsplit, urljoin
from scope_v1 import (P, BASE, REG, REV, RUN, FILES, CAT, check, sha, digest,
                      encode, manifest, verify_files)
from index_v1 import select

ROOT=P('00_project_management')
GRANT=ROOT/'decision_logs/FloodShift_Stage_03B3_Development_Grant_001.json'
CFG2=P('05_configs/stage03b3_v2.json')
CONFIG=json.loads(CFG2.read_bytes())
PREFIX='365f391901e73f3dba2118751977ca4e5adbf22a77c0789486e6b5c2a518421f'
PARENT='20261228T133647Z_0d7e5e69ab'
PINS={
 'master_charter/FloodShift_Master_Record_012.md':'1bc544d9bf1ed4e2ed252fbf3d9376dd6597072450a167d2224e44a3badd2409',
 'decision_logs/FloodShift_Scientific_Decisions_012.md':'4cc432812b185684a77b23168e70dbe68df955065b80edb18e5522f87fc3ef63',
 'stage_reports/FloodShift_Stage_03B3_Master_Review.md':'a48f05d3ef0def871412dc20dec611034867f2d5226251e5862fb971de2c7448',
 'execution_prompts/FloodShift_Stage_03B3_Prompt.txt':'2922099bf531ba5d9f65019558639857bb395939097aa48bea6198b8e5da78c8',
 'execution_prompts/FloodShift_Stage_03B3_Continuation.txt':'5fc2d43530892fb6f2dae34db3f9c25639d4c17392debade3d0b69c002a45884'}
BASE_URL=f'https://huggingface.co/datasets/links-ads/geoid-flood/resolve/{REV}/'
INDEX='shard_index.json.gz'
LAYERS=('s1grd_pre','s1grd_post','dem','label','validity')

def key(t):
    return f"{t['event_id']}-{t['tile_id']}-{t['bbox_id']}"

def current():
    for pattern in ('master_charter/*Record_*.md','decision_logs/*Decisions_*.md'):
        for p in ROOT.glob(pattern):
            suffix=p.stem.rsplit('_',1)[1]
            check(not suffix.isdecimal() or int(suffix)<=12,'review new master or decisions')
    check(list(GRANT.parent.glob('*03B3*Grant*'))==[GRANT],'grant conflict')
    check(not any('revok' in p.name.lower() and '03b3' in p.name.lower()
                  for p in GRANT.parent.iterdir()),'revocation')
    grant=GRANT.read_bytes()
    master=(ROOT/next(iter(PINS))).read_bytes()
    check(digest(master)==next(iter(PINS.values())) and digest(grant).encode() in master,'grant changed')
    return digest(grant)

def authorize(owner_digest):
    check(isinstance(owner_digest,str) and re.fullmatch('[a-f0-9]{64}',owner_digest)
          and current()==owner_digest,'owner reference or current grant mismatch')

def baseline():
    verify_files(FILES)
    verify_files({str(ROOT/p):v for p,v in PINS.items()})
    current()
    g=json.loads(GRANT.read_bytes())
    raw=REG.read_bytes()
    lines=raw.splitlines(True)
    check(digest(b''.join(lines[:55]))==PREFIX==g['registry_sha256'] and raw.endswith(b'\n'),'prefix')
    rows=list(map(json.loads,lines))
    check(len(set(r['run_id'] for r in rows))==len(rows) and rows[54]['run_id']==PARENT==g['parent'],'IDs')
    for i,r in enumerate(rows[52:],52):
        if i>52:
            check(r['parent']==rows[i-1]['run_id'],'parent')
        check(r['registry_before']==digest(b''.join(lines[:i])) and r['dataset_revision']==REV,'chain')
        if i>=55:
            check(r['stage']=='03B3' and r['scope']=='FS-03B3-DEV-001' and
                  r['status']=='PARTIAL' and re.fullmatch(r'\d{8}T\d{6}Z_[a-f0-9]{10}',r['run_id'])
                  and r['phase'] in ('pilot','resume','scale','verify'),'unknown successor')
        path=BASE/r['run_id']/'receipt.json'
        if i>=55:
            check(set(r['artifacts'])=={str(path)} and not r['source_sha256'],'successor files')
        verify_files(r['artifacts']|r['source_sha256'])
        rec=json.loads(path.read_bytes())
        rec['artifacts'][str(path)]=sha(path)
        check(rec==r,'receipt')
    verify_files(json.loads((BASE/RUN/'inputs.json').read_bytes()))
    roles,plan=manifest()
    tiles=roles['tiles'][:407]
    check(g['id']=='FS-03B3-DEV-001' and g['revision']==REV and g['plan_sha256']==digest(encode(plan))
          and g['pilot']==list(map(key,tiles[:2])) and not g['test_access'] and not g['model_access'],'fields')
    for row in rows[53:55]:
        base=BASE/row['run_id']
        check((base/'development_plan_v1.json').read_bytes()==encode(plan)
              and (base/'roles_v1.json').read_bytes()==encode(roles),'plan')
    return tiles,plan,rows

def trusted(url,commit=None,linked=None):
    try:
        u=urlsplit(url)
        host=u.hostname or ''
        valid=(u.scheme=='https' and u.port in (None,443) and u.username is None
               and u.password is None and not u.fragment and chr(92) not in u.netloc
               and not any(ord(c)<33 for c in url))
    except ValueError:
        raise ValueError('invalid redirect authority') from None
    check(valid,'invalid HTTPS redirect authority')
    if host=='huggingface.co':
        return u
    # No generic hf.co suffix, third-party hosting, or user Space origins.
    delivery=re.fullmatch(
        r'(?:cas-bridge(?:-direct)?\.xethub\.hf\.co'
        r'|(?:[a-z0-9-]{1,30}\.){0,2}cdn\.hf\.co'
        r'|cdn-lfs(?:-[a-z0-9-]{1,24})?\.(?:hf\.co|huggingface\.co))',host)
    if not delivery:
        safe=host if re.fullmatch(r'[a-z0-9.-]{1,90}',host) else '[redacted]'
        raise ValueError('blocked redirect host '+safe)
    check(commit==REV,'redirect missing pinned X-Repo-Commit')
    check(re.fullmatch(r'[0-9a-f]{64}',(linked or '').strip('"')),
          'redirect missing publisher SHA-256 (X-Linked-Etag)')
    return u

def stream(path,headers,token,consume,guard):
    url=BASE_URL+path
    commit=None
    linked=None
    for _ in range(6):
        u=trusted(url,commit,linked)
        conn=http.client.HTTPSConnection(u.hostname,timeout=75,context=ssl.create_default_context())
        h={'Accept-Encoding':'identity',**headers}
        if token and url==BASE_URL+path:
            h['Authorization']='Bearer '+token
        try:
            guard()
            conn.request('GET',u.path+('?'+u.query if u.query else ''),headers=h)
            r=conn.getresponse()
            if u.hostname=='huggingface.co':
                commit=r.getheader('X-Repo-Commit',commit)
                linked=r.getheader('X-Linked-Etag',linked)
            if r.status in (301,302,303,307,308):
                location=r.getheader('Location')
                check(location,'empty redirect')
                nxt=urljoin(url,location)
                target=trusted(nxt,commit,linked)
                if target.hostname=='huggingface.co':
                    check(target.path in (urlsplit(BASE_URL+path).path,
                          f'/api/resolve-cache/datasets/links-ads/geoid-flood/{REV}/{path}'),
                          'unexpected Hub path')
                url=nxt
                continue
            if r.status in (429,500,502,503,504):
                raise TimeoutError('temporary source error')
            check(r.status not in (401,403),'official access denied, check HF_TOKEN')
            check(commit==REV,'missing or mismatched X-Repo-Commit (HTTP %d)'%r.status)
            check(r.getheader('Content-Encoding','identity').lower()=='identity','encoding')
            return consume(r,linked)
        finally:
            conn.close()
    raise ValueError('redirect limit')

def canonical(index,tiles,plan):
    check(isinstance(index.get('shards'),list) and len({s['path'] for s in index['shards']})==len(index['shards']),'shards')
    shards={}
    for s in index['shards']:
        if not re.fullmatch(r'geoid-flood/shards/(train|val|test)/(s1grd|dem|label|validity)/[^/]+\.tar',s['path']):
            continue
        check('member_index' in s,'member_index missing')
        check(isinstance(s.get('size'),int) and re.fullmatch('[a-f0-9]{64}',str(s.get('sha256'))),'shard size or sha256 missing')
        shards[s['path']]=s['sha256']
    check(shards,'unexpected tree, split or layer naming')
    check(len(tiles)==407 and len(plan)==2035 and all(t['role'] in ('train','validation') for t in tiles),'scope size')
    found=select(index,REV,tiles)
    by={}
    for r in found:
        name=r['member'].split('/')[-1]
        k,tail=name.split('_',1)
        layer=tail.rsplit('_',1)[0] if tail.startswith('s1grd_') else tail[:-4]
        check((k,layer) not in by,'duplicate member')
        by[k,layer]=dict(r,object_sha256=shards[r['shard']])
    out=[]
    for q in plan:
        role,e,a,b,l,op=q
        r=by.pop((f'{e}-{a}-{b}',l))
        check(r['role']==role and r['operation']==op and 0<r['size']<=CONFIG['member_cap'],'mapping')
        out.append(dict(r,request=q))
    check(not by and len(out)==2035,'exact coverage')
    return out

def metadata(token=None):
    tiles,plan,rows=baseline()
    def parse(r,linked):
        check(r.status==200,'index HTTP %d'%r.status)
        body=r.read(CONFIG['index_cap']+1)
        check(len(body)<=CONFIG['index_cap'] and len(body)==int(r.getheader('Content-Length',len(body))),'index size')
        if linked and len(linked.strip('"'))==64:
            check(digest(body)==linked.strip('"'),'index hash')
        data=gzip.GzipFile(fileobj=io.BytesIO(body)).read(CONFIG['expanded_cap']+1)
        check(len(data)<=CONFIG['expanded_cap'],'expanded index size')
        index=json.loads(data)
        mapping=canonical(index,tiles,plan)
        return dict(revision=REV,index_sha256=digest(body),mapping_sha256=digest(encode(mapping)),
                    mapping=mapping,bytes=sum(m['size'] for m in mapping))
    return stream(INDEX,{},token,parse,current)

def headers_ok(r,linked,m,start,end):
    check(r.status==206,'expected HTTP 206, got %s'%r.status)
    check(r.getheader('Content-Range')==f"bytes {start}-{end}/{m['total']}"
          and r.getheader('Content-Length')==str(end-start+1)
          and r.getheader('Content-Encoding','identity')=='identity'
          and not r.getheader('Content-Type','').lower().startswith('multipart')
          and not r.getheader('Transfer-Encoding'),'range response')
    etag=(linked or r.getheader('ETag','')).strip('"')
    check(etag==m['object_sha256'],'object identity')

def validate(m,expected,tile,layer,frozen):
    q=[tile['role'],tile['event_id'],tile['tile_id'],tile['bbox_id'],layer,
       'input' if layer in LAYERS[:3] else 'target']
    check(m==expected and m['request']==q and tile['role'] in ('train','validation')
          and layer in LAYERS and (q[-1]=='input' or frozen) and m['revision']==REV
          and m['operation']==q[-1] and m['role']==q[0] and 0<m['size']<=32000000
          and m['offset']>=512 and m['offset']+m['size']<=m['total'],'request boundary')

def acquire(m,expected,tile,layer,frozen,guard,log,token):
    result=bytearray()
    for retry in range(3):
        validate(m,expected,tile,layer,frozen)
        start=m['offset']+len(result)
        end=m['offset']+m['size']-1
        before=len(result)
        ticket=dict(stage='03B3',member=m,start=start,end=end,expected=end-start+1,retry=retry)
        guard()
        log('intent',ticket)
        clock=time.monotonic()
        def read(r,linked):
            headers_ok(r,linked,m,start,end)
            while len(result)<m['size']:
                chunk=r.read(min(65536,m['size']-len(result)))
                if not chunk:
                    raise ConnectionError('truncated')
                result.extend(chunk)
            check(digest(result)==m['published'],'member digest')
        def boundary():
            validate(m,expected,tile,layer,frozen)
            guard()
        status='failed'
        try:
            stream(m['shard'],{'Range':f'bytes={start}-{end}'},token,read,boundary)
            status='verified'
            return bytes(result)
        except (TimeoutError,ConnectionError,http.client.IncompleteRead):
            status='interrupted'
            if retry==2:
                raise
        finally:
            log('result',dict(status=status,actual=len(result)-before,seconds=time.monotonic()-clock,
                              accumulated_sha256=digest(result),request=m['request']))
        time.sleep(2**retry)
