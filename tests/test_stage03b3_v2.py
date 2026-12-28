"""Targeted D56, transfer and successor tests. No network, fixture replay or data access."""
import sys, io, json, copy, unittest.mock as mock
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'04_src/stage03b3'))
import access_v2 as a
import live_v2 as run
from drive_v2 import check_chain,Journal
from access_v2 import check,encode,digest

def controls():
    tests=[]
    def deny(name,fn):
        try:
            fn()
        except (ValueError,FileExistsError):
            tests.append(name)
        else:
            raise AssertionError(name)
    for v in ('','0'*64,None):
        deny('absent or wrong owner digest',lambda:a.authorize(v))
    with mock.patch.object(a,'current',side_effect=ValueError('revoked')):
        deny('revocation',lambda:a.authorize('b'*64))
    deny('redirect',lambda:a.trusted('https://huggingface.co.example.org/path'))
    deny('plaintext',lambda:a.trusted('http://huggingface.co'))
    for url in ('https://cdn.hf.co.invalid/a','https://cdn.hf.co@evil.example/a',
                'https://someone.hf.co/a','https://cdn.hf.co:444/a','https://cdn.hf.co/a#x'):
        deny('redirect authority',lambda:a.trusted(url,a.REV,'f'*64))
    for host in ('cas-bridge-direct.xethub.hf.co','ap-south-1.aws.cdn.hf.co','cdn-lfs-us-1.hf.co'):
        url='https://'+host+'/delivery'
        deny('no upstream hash',lambda:a.trusted(url,a.REV,None))
        deny('wrong upstream revision',lambda:a.trusted(url,'main','f'*64))
        check(a.trusted(url,a.REV,'f'*64).hostname==host,'delivery origin')
    seen=[]
    class Redirect:
        def __init__(self,host,**kw):
            self.host=host
            self.status=302 if host=='huggingface.co' else 200
        def request(self,verb,path,headers):
            seen.append((self.host,'Authorization' in headers))
        def getresponse(self):
            return self
        def getheader(self,k,d=None):
            return {'Location':'https://cas-bridge-direct.xethub.hf.co/object?hidden=1',
                    'X-Repo-Commit':a.REV,'X-Linked-Etag':'"'+digest(b'index')+'"'}.get(k,d)
        def close(self):
            pass
    with mock.patch.object(a.http.client,'HTTPSConnection',Redirect):
        a.stream(a.INDEX,{},'dummy',lambda r,h:check(h.strip('"')==digest(b'index'),'linked hash'),lambda:None)
    check(seen==[('huggingface.co',True),('cas-bridge-direct.xethub.hf.co',False)],'token isolation')
    class DB:
        folder='test'
        def __init__(self):
            self.data={}
            self.seq=1
        def next_id(self):
            self.seq+=1
            return str(self.seq)
        def put(self,name,data,fid):
            if fid in self.data:
                raise FileExistsError()
            self.data[fid]=data
        def events(self):
            return {f'ledger-{i:07}.json':fid for i,fid in enumerate(self.data)}
        def get(self,fid):
            return self.data[fid] if fid else encode(dict(first='1'))
        def find(self,*args):
            return None
    db=DB()
    event=dict(seq=0,session='s',kind='open',prev=None,release='r',next='2')
    db.put('',encode(event),'1')
    db.seq=2
    j=Journal(db,'r',event)
    other=Journal(db,'r',event)
    latest=j.add('open',{})
    deny('writer race',lambda:other.add('open',{}))
    deny('old receipt',lambda:Journal(db,'r',event))
    deny('blank reset',lambda:Journal(db,'r',None))
    deny('different release',lambda:Journal(db,'x',latest))
    deny('rollback',lambda:check_chain([('1',event)],'1','r',latest))
    deny('missing predecessor',lambda:check_chain([('2',latest)],'1','r',latest))
    deny('replacement',lambda:Journal(db,'r',latest|{'session':'fake'}))
    reused=latest|{'session':'s'}
    deny('session reuse',lambda:check_chain([('1',event),('2',reused)],'1','r',reused))
    j.add('mapping',{})
    check(Journal(db,'r',latest).head==j.head,'contiguous extension')
    deny('missing attempt',lambda:run.reconcile([{}]*56,[]))
    deny('invalid completion',lambda:run.ledger_progress([dict(kind='complete',info={})],[]))
    body=b'abcdefgh'
    tile=dict(event_id='EMSR235',tile_id=1,bbox_id=0,role='train')
    m=dict(role='train',request=['train','EMSR235',1,0,'dem','input'],offset=512,size=8,total=2048,
           published=digest(body),operation='input',revision=a.REV,shard='dummy.tar',object_sha256='1'*64)
    calls=[]
    reads=[]
    log=[]
    def invoke(member=m,t=tile,layer='dem',expected=m):
        return a.acquire(member,expected,t,layer,False,lambda:None,lambda k,v:log.append((k,v)),None)
    mode='ok'
    def stream(path,headers,token,consume,guard):
        guard()
        calls.append(headers['Range'])
        start=int(headers['Range'][6:].split('-')[0])
        class Response:
            status=200 if mode=='full' else 206
            def getheader(self,k,d=None):
                return {'Content-Range':f'bytes {start}-519/2048' if mode!='range' else 'bad',
                  'Content-Length':str(520-start),'Content-Type':'multipart/byteranges' if mode=='mixed' else 'image/tiff',
                  'Content-Encoding':'gzip' if mode=='encoding' else 'identity'}.get(k,d)
            def read(self,n):
                reads.append(n)
                return b.read(n)
        b=io.BytesIO(body[start-512:516-512 if mode=='resume' and start==512 else None])
        consume(Response(), '2'*64 if mode=='object' else '1'*64)
    with mock.patch.object(a,'stream',stream),mock.patch.object(a.time,'sleep',lambda x:None):
        for field,val in [('offset',1024),('published','bad'),('shard','other'),('revision','main'),('size',9)]:
            deny(field,lambda:invoke(m|{field:val}))
        for e in sorted(a.json.loads(a.GRANT.read_bytes())['sealed']+['EMSR712','EMSR151']):
            deny(e,lambda:invoke(t=tile|{'event_id':e}))
        target=m|dict(request=['train','EMSR235',1,0,'label','target'],operation='target')
        deny('early target',lambda:invoke(target,tile,'label',target))
        check(not calls,'forbidden call')
        for mode in ('full','range','mixed','object','encoding'):
            deny(mode,invoke)
        check(not reads,'consumed rejected body')
        mode='resume'
        check(invoke()==body and calls[-2:]==['bytes=512-519','bytes=516-519'],'range retry')
        check(sum(v['actual'] for k,v in log if k=='result')==len(body),'byte counter')
    tiles,plan,_=a.baseline()
    groups={}
    for t in tiles:
        split=t['vendor_split']
        for layer in a.LAYERS:
            directory=layer.split('_')[0]
            path=f'geoid-flood/shards/{split}/{directory}/{split}-{directory}-00000-of-00001.tar'
            s=groups.setdefault(path,dict(path=path,members=[],member_index=[],sha256='a'*64,size=2048))
            ts={'s1grd_pre':'_20160801T000000','s1grd_post':'_20170801T000000'}.get(layer,'')
            name=f"{t['event_id']}-{t['tile_id']}/{directory}/{a.key(t)}_{layer}{ts}.tif"
            s['members'].append(name)
            s['member_index'].append([512+1024*len(s['member_index']),10,'b'*64])
            s['size']+=1024
    idx={'shards':list(groups.values())}
    out=a.canonical(idx,tiles,plan)
    check(len(out)==2035 and [x['request'] for x in out]==plan,'synthetic index')
    idx['shards'][0]['member_index'][1][0]=512
    deny('overlapping offsets',lambda:a.canonical(idx,tiles,plan))
    del idx['shards'][0]['member_index']
    deny('no member index',lambda:a.canonical(idx,tiles,plan))
    sequence=[]
    def add(kind,i,attempt,**fields):
        sequence.append(dict(kind=kind,info=dict(key=a.key(tiles[i]),**fields),attempt=attempt))
    add('begin',0,'first',retry=None)
    add('complete',0,'first')
    add('begin',1,'partial',retry=None)
    add('quarantine',1,'partial')
    add('begin',1,'retry',retry='partial')
    add('complete',1,'retry')
    bad=sequence.copy()
    add('begin',2,'third',retry=None)
    add('complete',2,'third')
    deny('early scale',lambda:run.ledger_progress(sequence,tiles))
    sequence=bad
    add('recovered',1,None,windows=32)
    for i in range(2,407):
        add('begin',i,str(i),retry=None)
        add('complete',i,str(i))
    check(len(run.ledger_progress(sequence,tiles)[0])==407,'ordering')
    return dict(synthetic_index_members=len(out),synthetic_ordered_tiles=407,negative=tests,forbidden_requests=0,rejected_body_reads=0,
                simulated_requests=len(calls),resumed_bytes=len(body))

def test_d56():
    controls()

if __name__=='__main__':
    print(json.dumps(controls()))
