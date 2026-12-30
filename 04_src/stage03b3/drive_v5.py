"""Restore the audited v4 prefix and append through the existing single writer."""
import json
import drive_v4 as old
from access_v2 import check, digest, encode
from audit170_v1 import inventory, compare, ROOT, HEAD, OPEN, FAIL, PREFIX

FOURTH='702114cc8c9b2019348aad1519862ed03f5d291145a0ded59a09cd9491f80722'
CUT=2238
KEY='EMSR577-4-19'

def metadata(files,name,ref=None):
    check('/' not in name and name.endswith('.json'),'metadata only')
    item=files[name]
    if ref is not None:
        compare(item,ref)
    raw=(ROOT/name).read_bytes()
    check(len(raw)==int(item['size']) and digest(raw)==item['sha256Checksum'],'mounted metadata drift')
    return json.loads(raw)

def audited_failure(e):
    return (e['seq']==CUT-1 and e['kind']=='failed' and e['attempt']==FAIL
            and e['info']==dict(error='ValueError',key=KEY) and digest(encode(e))==HEAD)

def partial(files,mapping):
    members=mapping[845:847]
    check([m['request'] for m in members]==[['train','EMSR577',4,19,l,'input']
          for l in ('s1grd_pre','s1grd_post')],'partial scope')
    expected={FAIL+'-'+m['request'][4]+'.tif':m for m in members}
    check({n for n in files if n.startswith(FAIL+'-')}==set(expected),'partial coverage')
    for name,m in expected.items():
        item=files[name]
        check(int(item['size'])==m['size'] and item['sha256Checksum']==m['published'],'partial digest')
    return sum(m['size'] for m in members)

def extension(items,head,nxt,release,external,sessions,saved):
    for i,(fid,e) in enumerate(items,CUT):
        check(fid==nxt and e['seq']==i and e['prev']==head and e['release']==release,'v5 chain')
        check(e['kind'] in ('open','skip','begin','intent','result','freeze','complete',
              'freeze_training','abandoned','close'),'unexpected or held event')
        if e['kind']=='open':
            check(e['session'] not in sessions and (i!=CUT or e['phase']=='scale'),'session reuse or phase')
            sessions.add(e['session'])
            saved=e
        else:
            check(saved['kind']=='open' and saved['seq']>=CUT and e['session']==saved['session']
                  and e['phase']==saved['phase'],'session mismatch')
            if e['kind']=='close':
                saved=e
        head,nxt=digest(encode(e)),e['next']
    check(saved==external,'latest external receipt required')
    return head,nxt

class Journal(old.Journal):
    def __init__(self,store,release,external):
        check(store.folder and external and release not in (old.OLD,old.THIRD,FOURTH),'recovery only')
        self.db,self.release=store,release
        files=store.snapshot=inventory(store)
        first=metadata(files,'genesis.json')['first']
        names=sorted(n for n in files if n.startswith('ledger-'))
        check(len(names)>=CUT and names==[f'ledger-{i:07}.json' for i in range(len(names))],'ledger continuity')
        items=[]
        for i,name in enumerate(names):
            items.append((files[name]['id'],metadata(files,name)))
            if (i+1)%250==0:
                print('Ledger verified',i+1,flush=True)
        self.events=[e for _,e in items]
        saved=self.events[59]
        check(digest(encode(saved))==OPEN and audited_failure(self.events[CUT-1]),'audited boundary')
        head,nxt=old.check_chain(items[:CUT],first,FOURTH,saved)
        check(head==HEAD,'audit changed')
        sessions={e['session'] for e in self.events[:CUT]}
        self.head,self.nxt=extension(items[CUT:],head,nxt,release,external,sessions,saved)
        self.session=old.uid()
        check(self.session not in sessions,'duplicate session')
        self.phase=self.attempt=None
