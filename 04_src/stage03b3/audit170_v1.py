"""Read-only ledger and remote checksum reconciliation. No registration or raster reader."""
import json
from live_v4 import (BASE,REG,baseline,source,key,check,encode,digest,sha,
                     ledger_progress,reconcile,LAYERS,REV)
from drive_v4 import Remote,check_chain

PREFIX='fad1c03d33cd60d9a13d3604570f21974700d2b0a765c46e7f6c2bd06c987fa8'
HEAD='e4590efd019a47f94c4254662f26b455fb2e1166383bebe83f322cafe45008ef'
OPEN='d27ae0dc29ceedc3c355a48f0647f4c6082c88f367511b6c73861226db092113'
FAIL='20261229T150955Z_1d6ec2cbe1'
ROOT=BASE/'FS-03B3-DEV-001'

def inventory(db):
    token=None
    found={}
    while True:
        page=db.call(db.f.list(q=f"'{db.folder}' in parents and trashed=false",
            fields='nextPageToken,incompleteSearch,files(id,name,size,sha256Checksum)',
            pageSize=1000,pageToken=token))
        check(not page.get('incompleteSearch'),'incomplete Drive listing')
        for item in page['files']:
            name=item['name']
            check(name not in found and '/' not in name,'duplicate or unexpected name')
            found[name]=item
        token=page.get('nextPageToken')
        if not token:
            return found

def compare(item,ref):
    check(item['id']==ref['id'] and item['name']==ref['name'] and
          int(item['size'])==ref['size'] and item.get('sha256Checksum')==ref['sha256'],
          'Drive object mismatch '+str(ref['name']))

def audit(api):
    db=Remote(api)
    check(db.folder and sha(REG)==PREFIX and digest(db.get(db.registry))==PREFIX,'registry')
    tiles,plan,rows=baseline()
    check(len(rows)==226 and key(tiles[169])=='EMSR577-4-19','scope')
    files=inventory(db)
    def metadata(name):
        item=files[name]
        raw=(ROOT/name).read_bytes()
        check(digest(raw)==item.get('sha256Checksum'),'mounted metadata mismatch '+name)
        return json.loads(raw)
    names=sorted(n for n in files if n.startswith('ledger-'))
    check(names==[f'ledger-{i:07}.json' for i in range(2238)],'unexpected ledger')
    events=[]
    for i,name in enumerate(names):
        events.append(metadata(name))
        if (i+1)%250==0:
            print('Ledger metadata verified',i+1,flush=True)
    check(digest(encode(events[59]))==OPEN and events[59]['info']['release']['sources']==source(),'opening release')
    head,_=check_chain([(files[n]['id'],e) for n,e in zip(names,events)],
         metadata('genesis.json')['first'],events[59]['release'],events[59])
    check(head==HEAD,'unexpected head')
    missing=reconcile(rows,events)
    check(missing==[events[-1]] and events[-1]['attempt']==FAIL and events[-1]['kind']=='failed','failure boundary')
    done,_,pending,ready,_=ledger_progress(events[:-1],tiles)
    check(len(done)==169 and pending['attempt']==FAIL and ready,'progress')
    mapping=metadata('mapping.json')
    check(digest(encode(mapping))==events[59]['info']['release']['mapping'] and
          [m['request'] for m in mapping]==plan,'mapping')
    allowed={tuple(m['request']):m for m in mapping}
    freezes={}
    requested=None
    count=0
    for event in events:
        info=event['info']
        attempt=event['attempt']
        kind=event['kind']
        if kind=='freeze':
            freezes[attempt]=info
        if kind in ('intent','reuse_intent'):
            q=tuple(info['member']['request'] if kind=='intent' else info['request'])
            m=allowed[q]
            check(requested is None and (q[-1]=='input' or attempt in freezes),'target or order')
            if kind=='intent':
                check(info['member']==m,'request drift')
            requested=(attempt,m)
        if kind in ('result','reuse_result'):
            check(requested and requested[0]==attempt,'unmatched transfer')
            m=requested[1]
            check(info['request']==m['request'] and info['actual']==m['size'] and
                  info.get('status','verified')=='verified' and
                  info.get('accumulated_sha256',info.get('sha256'))==m['published'],'transfer mismatch')
            requested=None
            count+=1
    check(requested is None,'outstanding transfer')
    refs=0
    for i,e in enumerate(done):
        rid=e['attempt']
        ref=e['info']['receipt']
        check(ref['name']==rid+'-complete.json','receipt name')
        compare(files[ref['name']],ref)
        r=metadata(ref['name'])
        check(r['tile']==tiles[i] and r['attempt']==rid and r['release']==e['release'] and
              r['revision']==REV and r['windows']==16 and len(r['files'])==22 and
              r['freeze']==freezes[rid]['digest'],'receipt contents')
        for l,m in zip(LAYERS,mapping[i*5:i*5+5]):
            check(r['files'][l+'.tif']['sha256']==m['published'],'raw binding')
        for name,obj in r['files'].items():
            check(obj['name']==rid+'-'+name,'artifact binding')
            compare(files[obj['name']],obj)
            refs+=1
        if (i+1)%50==0:
            print('Tile receipts verified',i+1,flush=True)
    check({n for n in files if n.startswith(FAIL+'-')}=={FAIL+'-s1grd_'+x+'.tif' for x in ('pre','post')},'partial members')
    for m in mapping[845:847]:
        f=files[FAIL+'-'+m['request'][4]+'.tif']
        check(int(f['size'])==m['size'] and f['sha256Checksum']==m['published'],'partial raw')
    check(not db.find(db.audit,FAIL,True) and sha(REG)==PREFIX and digest(db.get(db.registry))==PREFIX,'registry changed')
    check(files==inventory(db),'Drive contents changed')
    print(dict(verified_completions=len(done),artifact_checksums=refs,transfer_results=count,
               ledger_head=head,failed_unregistered=FAIL,next_key=key(tiles[169]),raster_reads=0))
    print('Read-only reconciliation complete. No live restart.')
