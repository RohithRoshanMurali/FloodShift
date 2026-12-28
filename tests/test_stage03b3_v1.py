import io,sys,subprocess,tempfile,json,os,time,copy
from pathlib import Path as P
sys.path.insert(0,str(P(__file__).resolve().parents[1]/'04_src/stage03b3'))
from fixture_v1 import G,proc,np
from scope_v1 import preflight,manifest,gate,validate_request,REV,encode,digest,check,resources
from recovery_v1 import writer,verify,partial

def suite():
    preflight(False)
    roles,req=manifest()
    passed=[]
    calls=[]
    def reject(name,fn,exc=ValueError):
        try:
            fn()
        except exc:
            passed.append(name)
        else:
            raise AssertionError(name)
    def read(k,listing=req,rev=REV,mock=True):
        (validate_request if mock else gate)(listing,req,k,rev)
        calls.append(k)
    k=req[0]
    for i,x in enumerate(['validation','EMSR712',-1,-1,'../dem','target']):
        reject('field '+str(i),lambda:read(k[:i]+[x]+k[i+1:]))
    for t in roles['tiles'][407:]:
        reject('sealed',lambda:read(['test',t['event_id'],t['tile_id'],t['bbox_id'],'dem','input']))
    reject('altered',lambda:read(k,req[:-1]))
    reject('revision',lambda:read(k,rev='main'))
    reject('no independent authorization',lambda:read(k,mock=False),PermissionError)
    check(not calls,'forbidden read')
    read(k)
    check(calls==[k],'positive control')
    check(not resources(None,tempfile.gettempdir())['sufficient'],'quota')
    for i,x in [(0,11),(1,1e-12),(2,500000.000002),(4,10)]:
        g=copy.deepcopy(G)
        g['transform'][i]=x
        reject('grid '+str(i),lambda:proc.grid(G,g,G['crs']))
    for name,x in [('unit','ft'),('pixel','Point'),('axes',['north','east']),('crs','EPSG:4326')]:
        reject(name,lambda:proc.grid(G,G|{name:x},G['crs']))
    y=np.zeros((1024,1024),np.uint8)
    reject('class',lambda:proc.decode(y+3,y,y==0,[]))
    reject('validity',lambda:proc.decode(y,y+2,y==0,[]))
    check(proc.decode(y+255,y+1,y==0,[])[1]['empty'],'ignore')
    body=b'0123456789'
    reads=[]
    class Mock(io.BytesIO):
        def read(self,n):
            reads.append(n)
            return super().read(n)
    def transfer(mode='resume',name='a.tif'):
        def fetch(start,end,etag):
            s=start-512
            r=Mock(b'' if mode=='empty' else body[s:s+5])
            r.status=200 if mode=='whole' else 206
            r.headers={'ETag':'changed' if s and mode=='changed' else etag,
                       'Content-Range':f'bytes {start}-{end}/1024' if mode!='offset' else 'bad',
                       'Content-Length':str(end-start+1)}
            return r
        return partial(fetch,name,'a.tif',512,10,1024,'v1',digest(body) if mode!='corrupt' else 'x',32)
    for mode in ['whole','offset']:
        reject(mode,lambda:transfer(mode))
    reject('escape',lambda:transfer(name='../a.tif'))
    reject('unexpected',lambda:transfer(name='b.tif'))
    check(not reads,'body read')
    reject('etag',lambda:transfer('changed'))
    reject('corrupt',lambda:transfer('corrupt'))
    reject('truncated',lambda:transfer('empty'),IOError)
    check(transfer()==body,'resume')
    from index_v1 import select
    shards=[]
    for layer in ('dem','label','validity','s1grd'):
        suffixes=['_pre_20160902T174644','_post_20170909T174650'] if layer=='s1grd' else ['']
        shards.append(dict(path=f'geoid-flood/shards/train/{layer}/train-{layer}-00000-of-00001.tar',
            size=4096,members=[f'EMSR235-1/{layer}/EMSR235-1-0_{layer}{s}.tif' for s in suffixes],
            member_index=[[512+i*1024,10,digest(body)] for i in range(len(suffixes))]))
    def plan(s):
        return select(dict(shards=s),REV,roles['tiles'][:1])
    check(len(plan(shards))==5,'index')
    reject('incomplete index',lambda:plan(shards[:-1]))
    reject('duplicate index',lambda:plan(shards+shards[:1]))
    shards[-1]['member_index'][1][0]=512
    reject('overlap',lambda:plan(shards))
    return dict(rejected=len(passed),controls=passed,forbidden_calls=0,forbidden_body_reads=0,
                permitted_mock_calls=len(calls))

def rehearsal():
    with tempfile.TemporaryDirectory(prefix='floodshift03b3_') as tmp:
        root=P(tmp)
        with writer(root):
            try:
                with writer(root):
                    raise AssertionError('duplicate')
            except BlockingIOError:
                pass
        runs=[]
        for step in ('pilot','resume','baseline'):
            start=time.monotonic()
            p=subprocess.run([sys.executable,'-B','04_src/stage03b3/fixture_v1.py',tmp,step],
                             stdout=subprocess.PIPE,text=True)
            check(p.returncode==(73 if step=='pilot' else 0),step)
            size=sum(x.stat().st_size for x in root.rglob('*') if x.is_file())
            runs.append(dict(step=step,exit=p.returncode,wall_seconds=time.monotonic()-start,
                    scratch_bytes=size,metrics=json.loads(p.stdout) if p.stdout else None))
        evidence={}
        for name in ['one','retry','control0','control1']:
            evidence[name]=json.loads((root/name/'complete.json').read_bytes())
        for name,base in [('one','control0'),('retry','control1')]:
            check(evidence[name]['outputs']==evidence[base]['outputs'],'replay')
        d=root/'retry'
        bind=evidence['retry']['binding']
        anchor=digest((d/'complete.json').read_bytes())
        def fail(path=d,b=bind,h=anchor):
            try:
                verify(path,b,h)
            except (ValueError,FileNotFoundError):
                return
            raise AssertionError('accepted invalid checkpoint')
        fail(root/'interrupted_attempt')
        fail(b=bind|{'revision':'stale'})
        fail(h='replacement')
        (d/'x.npy').write_bytes(b'broken')
        fail()
        (d/'x.npy').unlink()
        fail()
        return dict(runs=runs,receipts=evidence,skipped=1,quarantined=1,verified_replays=2,
                    interrupted={p.name:digest(p.read_bytes()) for p in (root/'interrupted_attempt').iterdir()},
                    recovery_rejections=['duplicate writer','incomplete','stale','replacement','corruption','missing'])

def test_offline():
    suite()
    rehearsal()

if __name__=='__main__':
    print(json.dumps(dict(suite=suite(),recovery=rehearsal())))
