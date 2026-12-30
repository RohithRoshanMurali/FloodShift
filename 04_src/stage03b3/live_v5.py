"""Owner-supervised CPU sessions. Default invocation verifies metadata on disk only."""
import argparse, getpass, hashlib, importlib.metadata, io, json, os, platform
import resource, shutil, sys, tempfile, time, uuid
from access_v2 import (BASE,REG,REV,CFG2,CONFIG,GRANT,LAYERS,PARENT,P,baseline,
    check,digest,encode,sha,current,authorize,key,metadata,acquire)
from drive_v4 import THIRD,CAPACITY_HOLD,FIRST_DONE,REG57,capacity_event, ATTEMPT,HEAD,OLD,prior, Remote,uid,register
import drive_v5 as recovery
from drive_v5 import Journal
from tile_v2 import catalog,inputs,targets

NB=P('03_notebooks/02_preprocessing/Stage03B3_Recovery_v5.ipynb')
TEMPLATE=P('05_configs/stage03b3_cells_v5.json')
FILES=[P('04_src/stage03b3')/f'{m}_v2.py' for m in ('live','tile','access','drive')]
FILES+=[P('04_src/stage03b3')/f'{m}_v1.py' for m in ('scope','processing','index')]
FILES+=[P('04_src')/x for x in ('data/final02_data_v1.py','geospatial/grid_v2.py','geospatial/terrain_math_v1.py')]
FILES+=[CFG2,TEMPLATE,P('tests/test_stage03b3_v2.py')]
FILES += [P('04_src/stage03b3/live_v3.py'),P('04_src/stage03b3/drive_v3.py'),
          P('tests/test_stage03b3_v3.py')]
FILES += [P('04_src/stage03b3/live_v4.py'),P('04_src/stage03b3/drive_v4.py'),
          P('05_configs/stage03b3_cells_v3.json'),P('tests/test_stage03b3_v4.py')]
FILES += [P('04_src/stage03b3/live_v5.py'),P('04_src/stage03b3/drive_v5.py'),
          P('04_src/stage03b3/audit170_v1.py'),P('05_configs/stage03b3_cells_v4.json'),
          P('tests/test_stage03b3_v5.py')]
TERMINAL=('complete','quarantine','abandoned','failed')
BOOT=uuid.uuid4().hex

def source():
    cells=[''.join(c['source']).rstrip() for c in json.loads(NB.read_bytes())['cells'] if c['cell_type']=='code']
    check(json.loads(TEMPLATE.read_bytes())==cells,'notebook code changed')
    return {str(p):sha(p) for p in FILES}|{'notebook_code':digest(encode(cells))}

def release(index,proof):
    import rasterio
    env={d:importlib.metadata.version(d) for d in CONFIG['dependencies']}
    env.update(python=platform.python_version(),GDAL=rasterio.__gdal_version__)
    return dict(stage='03B3',scope='FS-03B3-DEV-001',grant=current(),sources=source(),
                revision=REV,index=index['index_sha256'],mapping=index['mapping_sha256'],
                plan=json.loads(GRANT.read_bytes())['plan_sha256'],environment=env,controls=proof)

def check_index(index):
    return digest(encode(index['mapping']))==index['mapping_sha256'] and index['revision']==REV

def capacity(db,done,used):
    # All abandoned and quarantined attempts consume budget exactly once.
    # Only complete outputs inform the estimated cost of future tiles.
    n=len(done)
    check(0<=n<=407 and all(e['kind']=='complete' and e['info']['bytes']>0 for e in done),'capacity records')
    completed=sum(e['info']['bytes'] for e in done)
    check(0<=completed<=used,'storage accounting')
    def remaining(total,count):
        return (total*(407-n)+count-1)//count
    forecast=max(remaining(46210000000,407),remaining(completed,n) if n else 0)
    projected=used+forecast
    drive=db.quota()
    scratch=shutil.disk_usage(tempfile.gettempdir()).free
    needed=max(CONFIG['drive_start']-used,CONFIG['reserve']+used+2*forecast)
    evidence=dict(drive=drive,scratch=scratch,forecast=forecast,required=needed,used=used,
                  completed_bytes=completed,one_time_bytes=used-completed,projected=projected,
                  cap=CONFIG['working_cap'],scratch_min=CONFIG['scratch_start'],cache=0)
    check(projected<=CONFIG['working_cap'] and drive>=needed and scratch>=CONFIG['scratch_start'],
          'resource thresholds '+json.dumps(evidence,sort_keys=True))
    return evidence

def summary(index):
    return {k:v for k,v in index.items() if k!='mapping'}|dict(members=len(index['mapping']),payload_reads=0)

def saved(row):
    from google.colab import files
    path=P('/content')/f"FloodShift_{row['session']}_{row['seq']}_{row['kind']}.json"
    with path.open('xb') as f:
        f.write(encode(row))
    files.download(str(path))
    print('Keep externally',path.name,digest(encode(row)))

def read_external(db):
    if db.folder is None:
        return None
    from google.colab import files
    print('Upload the latest owner-held session receipt.')
    uploaded=files.upload(target_dir=tempfile.mkdtemp())
    check(len(uploaded)==1,'one receipt')
    return json.loads(next(iter(uploaded.values())))

def ledger_progress(events,tiles):
    completed=[]
    last={}
    pending=None
    ready=False
    interrupted=False
    for event in events:
        kind,info=event['kind'],event['info']
        if kind=='begin':
            check(pending is None and len(completed)<407 and info['key']==key(tiles[len(completed)])
                  and info['retry']==last.get(info['key']),'attempt sequence')
            pending=event
        elif kind in TERMINAL:
            check(pending and event['attempt']==pending['attempt'] and info['key']==pending['info']['key'],'terminal')
            last[info['key']]=event['attempt']
            if kind=='complete':
                check(len(completed)<2 or ready,'scale before pilot')
                completed.append(event)
            if kind=='quarantine':
                check(len(completed)==1,'interrupt order')
                interrupted=True
            if kind=='failed':
                check(len(completed)==169 and ready and recovery.audited_failure(event),'integrity hold')
            pending=None
        elif kind=='recovered':
            check(len(completed)==2 and interrupted and info['windows']==32,'pilot evidence')
            ready=True
        elif kind=='hold' and not capacity_event(event):
            raise ValueError('held session')
    return completed,last,pending,ready,interrupted

def reconcile(rows,events):
    ends=[e for e in events if e['kind'] in TERMINAL]
    check(len(rows)-55 in (len(ends),len(ends)-1),'ledger length')
    for row,e in zip(rows[55:],ends):
        check(row['ledger']==digest(encode(e)) and row['run_id']==e['attempt']
              and row['release']==e['release'] and row['result']==e['kind']
              and row['key']==e['info']['key'] and row['session']==e['session']
              and row['phase']==e['phase'],'registry/ledger')
    return ends[len(rows)-55:]

class Worker:
    def __init__(self,api,index,proof,owner,token,phase,external=None):
        authorize(owner)
        check(phase in ('pilot','resume','scale','verify'),'phase')
        check(P('/content/drive/MyDrive').is_dir() and not P('/dev/nvidia0').exists()
              and not os.getenv('COLAB_TPU_ADDR'),'CPU Colab only')
        self.owner,self.token=owner,token
        check(CONFIG==json.loads(CFG2.read_bytes()),'configuration changed')
        check(proof==tests(),'release controls')
        self.tiles,plan,rows=baseline()
        self.cat=catalog(self.tiles)
        self.history={r['event']:r for r in json.loads((BASE/rows[53]['run_id']/'exposure.json').read_bytes())}
        check(check_index(index) and [m['request'] for m in index['mapping']]==plan,'mapping')
        check(index==metadata(token),'fresh official mapping differs')
        self.index=index
        self.release=release(index,proof)
        self.pin=digest(encode(self.release))
        self.raw=REG.read_bytes()
        check(digest(b''.join(self.raw.splitlines(True)[:57]))==REG57,'registry through 57')
        self.db=Remote(api)
        self.db.remote_registry(self.raw)
        check(self.db.folder and phase!='pilot','existing session required, choose resume')
        capacity(self.db,[],0)
        if external is None:
            external=read_external(self.db)
        self.j=Journal(self.db,self.pin,external)
        self.j.phase=phase
        self.started=False
        self.done,self.last,pending,self.ready,self.interrupted=ledger_progress(self.j.events,self.tiles)
        missing=reconcile(rows,self.j.events)
        if pending:
            unfinished=[e for e in self.j.events if e['attempt']==pending['attempt']]
            check(unfinished[-1]['kind']!='intent','unresolved transfer intent, reconcile before retry')
            check(all(e['info']['status']!='failed' for e in unfinished if e['kind']=='result'),'prior failed transport')
        original=prior(self.j.events)
        for field in ('revision','grant','scope','index','mapping','plan','environment'):
            check(original[field]==self.release[field],'changed '+field)
        check(self.done and self.done[0]['attempt']==FIRST_DONE,'missing first tile')
        if len(self.j.events)==30:
            check(phase=='resume' and not pending and len(self.done)==1 and not missing,'capacity restart')
        old_release=self.j.events[14]['info']['release']
        check(digest(encode(old_release))==THIRD,'prior release')
        for field in ('revision','grant','scope','index','mapping','plan','environment'):
            check(old_release[field]==self.release[field],'changed '+field)
        for name,h in old_release['sources'].items():
            if name!='notebook_code':
                check(self.release['sources'][name]==h,'prior source changed '+name)
        check(digest(b''.join(self.raw.splitlines(True)[:226]))==recovery.PREFIX,'registry through 226')
        previous=self.j.events[59]['info']['release']
        check(digest(encode(previous))==recovery.FOURTH,'scale release')
        for field in ('revision','grant','scope','index','mapping','plan','environment'):
            check(previous[field]==self.release[field],'changed '+field)
        for name,h in previous['sources'].items():
            if name!='notebook_code':
                check(self.release['sources'][name]==h,'v4 source changed '+name)
        if len(self.j.events)==recovery.CUT:
            check(phase=='scale' and len(self.done)==169 and self.ready and pending is None
                  and missing==[self.j.events[-1]] and not self.db.find(self.db.audit,recovery.FAIL,True),
                  'unexpected recovery state')
        isolated=recovery.partial(self.db.snapshot,index['mapping'])
        for event in self.j.events[recovery.CUT:]:
            if event['kind']=='open':
                check(event['info']['release']==self.release,'release drift')
        if self.j.events:
            check(phase!='pilot','prior launch exists')
            check(not any(e['kind']=='close' and e['info'].get('complete') for e in self.j.events),'closed')
            if self.interrupted and not self.ready:
                stops=[e for e in self.j.events if e['kind']=='quarantine']
                check(stops[-1]['info']['boot']!=BOOT and stops[-1]['info']['process']!=process_id(),'fresh process required')
        check((phase!='scale' or self.ready) and (phase!='verify' or len(self.done)==407),'phase unavailable')
        print('Release',self.pin,'scope',self.release['plan'],'phase',phase,'completed',len(self.done),flush=True)
        self.used=sum(e['info'].get('bytes',0) for e in self.j.events if e['kind'] in TERMINAL)
        self.used+=isolated
        limits=capacity(self.db,self.done,self.used)
        print('Capacity check',limits,flush=True)
        self.j.add('open',dict(limits=limits,release=self.release,prior_release=self.j.events[-1]["release"],prior_head=self.j.head,isolated_bytes=isolated,predecessor=rows[-1]['run_id'],completed=len(self.done),
                               boot=BOOT,registry=digest(self.raw)))
        saved(self.j.events[-1])
        self.missing,self.pending=missing,pending
        if not any(e['kind']=='mapping' for e in self.j.events):
            ref=self.db.put('mapping.json',encode(index['mapping']))
            self.j.add('mapping',ref)
        else:
            ref=next(e['info'] for e in self.j.events if e['kind']=='mapping')
            check(self.db.read(ref)==encode(index['mapping']),'mapping readback')

    def guard(self):
        authorize(self.owner)
        check(REG.read_bytes()==self.raw and self.release['sources']==source()
              and check_index(self.index) and self.index['mapping_sha256']==self.release['mapping'],'live drift')

    def checkpoint(self,kind,info):
        event=self.j.add(kind,info)
        self.raw=register(self.db,event,BASE,self.raw)
        self.used+=info.get('bytes',0)
        self.last[info['key']]=event['attempt']
        self.j.attempt=None
        return event

    def read_tile(self,event,replay=False):
        info=event['info']
        t=self.tiles[info['position']]
        check(info['key']==key(t) and info['receipt']['name']==event['attempt']+'-complete.json','key')
        receipt=recovery.metadata(self.db.snapshot,info['receipt']['name'],info['receipt'])
        check(receipt['release']==event['release']==(THIRD if event['attempt']==FIRST_DONE else recovery.FOURTH if event['seq']<recovery.CUT else self.pin) and receipt['tile']==t and receipt['attempt']==event['attempt']
              and receipt['revision']==REV and receipt['windows']==16,'binding')
        refs=receipt['files']
        check(len(refs)==22 and receipt['session']==event['session'],'receipt coverage')
        check(all(ref['name']==event['attempt']+'-'+name for name,ref in refs.items()),'output identity')
        mapping=self.mapping(info['position'])
        for l in LAYERS:
            check(refs[l+'.tif']['sha256']==mapping[l]['published'],'raw digest')
        if replay:
            raw={l:self.db.read(refs[l+'.tif']) for l in LAYERS[:3]}
            frozen=inputs(t,self.cat[key(t)],raw,mapping)
            check(digest(encode({k:digest(v) for k,v in frozen.items()}))==receipt['freeze'],'freeze')
            target={l:self.db.read(refs[l+'.tif']) for l in LAYERS[3:]}
            out=frozen|targets(t,self.cat[key(t)],target,mapping,frozen)
            check(set(refs)==set(out)|{l+'.tif' for l in LAYERS},'output coverage')
            for k,v in out.items():
                check(self.db.read(refs[k])==v,'replay '+k)
        else:
            for ref in refs.values():
                recovery.compare(self.db.snapshot[ref['name']],ref)
        return digest(encode(refs))

    def mapping(self,n):
        return dict(zip(LAYERS,self.index['mapping'][5*n:5*n+5],strict=True))

    def attempt(self,n,interrupt=False):
        self.guard()
        t=self.tiles[n]
        k=key(t)
        check(n==len(self.done) and (n<2 or self.ready) and t['role']==('train' if n<295 else 'validation'),'order')
        if n==295:
            self.j.add('freeze_training',dict(release=self.pin,training=295))
        limits=capacity(self.db,self.done,self.used)
        mapping=self.mapping(n)
        check(self.used+sum(x['size'] for x in mapping.values())+100000000<=CONFIG['working_cap'],'budget')
        start,cpu=time.monotonic(),time.process_time()
        rid=uid()
        self.j.attempt=rid
        self.j.add('begin',dict(key=k,role=t['role'],history=self.history[t['event_id']],
                   retry=self.last.get(k),limits=limits,reason='D56 development preprocessing'))
        refs={}
        freeze=None
        def store(name,data):
            check(name not in refs and len(data)<=CONFIG['member_cap'],'immutable output')
            refs[name]=self.db.put(rid+'-'+name,data)
        def request(l):
            def permitted():
                self.guard()
                check(self.j.attempt==rid and n==len(self.done) and len(refs)>=LAYERS.index(l)
                      and (n<2 or self.ready),'attempt changed')
                capacity(self.db,self.done,self.used)
            m=mapping[l]
            if n==0:
                permitted()
                check(l in LAYERS[:3] or freeze,'early target reuse')
                name=ATTEMPT+'-'+l+'.tif'
                fid=self.db.find(self.db.folder,name)
                self.j.add('reuse_intent',dict(key=k,request=m['request'],source=ATTEMPT,
                           expected=m['size'],published=m['published']))
                b=self.db.read(dict(id=fid,size=m['size'],sha256=m['published']))
                self.j.add('reuse_result',dict(key=k,request=m['request'],actual=len(b),sha256=digest(b)))
                store(l+'.tif',b)
                return b
            b=acquire(m,dict(self.index['mapping'][n*5+LAYERS.index(l)]),t,l,bool(freeze),
                      permitted,self.j.add,self.token)
            store(l+'.tif',b)
            return b
        raw={l:request(l) for l in LAYERS[:3]}
        frozen=inputs(t,self.cat[k],raw,mapping)
        for name,b in frozen.items():
            store(name,b)
        freeze=digest(encode({k:digest(v) for k,v in frozen.items()}))
        if n==0:
            check(freeze==self.j.events[9]['info']['digest'],'input replay differs')
        self.j.add('freeze',dict(key=k,digest=freeze,files=dict(refs)))
        if interrupt:
            self.checkpoint('quarantine',dict(key=k,boot=BOOT,process=process_id(),files=refs,
                    bytes=sum(x['size'] for x in refs.values()),wall=time.monotonic()-start,cpu=time.process_time()-cpu))
            saved(self.j.add('interrupt',dict(key=k,retry=rid,registry=digest(self.raw))))
            print('Controlled interruption. Stop this process and resume in a fresh runtime.')
            return
        y={l:request(l) for l in LAYERS[3:]}
        qc=targets(t,self.cat[k],y,mapping,frozen)
        for name,b in qc.items():
            store(name,b)
        check(frozen==inputs(t,self.cat[k],raw,mapping),'target invariance')
        results=[e['info'] for e in reversed(self.j.events) if e['attempt']==rid and e['kind']=='result']
        stats=dict(wall=time.monotonic()-start,cpu=time.process_time()-cpu,
                   peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
                   scratch_payload_bytes=0,transfer=sum(x['actual'] for x in results),
                   transfer_seconds=sum(x['seconds'] for x in results))
        receipt=dict(attempt=rid,release=self.pin,tile=t,files=refs,freeze=freeze,revision=REV,
                     windows=16,stats=stats,retry=self.last.get(k),session=self.j.session)
        ref=self.db.put(rid+'-complete.json',encode(receipt))
        event=self.checkpoint('complete',dict(key=k,position=n,receipt=ref,stats=stats,
                    bytes=sum(x['size'] for x in refs.values())+ref['size']))
        self.done.append(event)
        print(n+1,k,rid,stats,flush=True)

    def execute(self):
        check(not self.started,'session already used')
        self.started=True
        self.guard()
        snapshot=recovery.inventory(self.db)
        opening=self.j.events[-1]
        item=snapshot.pop(f"ledger-{opening['seq']:07}.json")
        check(item['sha256Checksum']==digest(encode(opening)) and item['id']==self.j.events[-2]['next']
              and snapshot==self.db.snapshot,'Drive changed')
        for e in self.missing:
            self.raw=register(self.db,e,BASE,self.raw)
        if self.pending:
            self.j.attempt=self.pending['attempt']
            if self.j.attempt==ATTEMPT:
                check(self.db.find(self.db.folder,ATTEMPT+'-complete.json',True) is None,'unexpected completion')
                self.checkpoint('abandoned',dict(key='EMSR235-1-0',bytes=260000000,
                    conservative_reserve=True,verified_transfer=sum(e['info']['actual'] for e in self.j.events[:14] if e['kind']=='result'),original_release=OLD,
                    reason='Drive throttle before completion. Reverify raw only. Isolate derivatives.'))
            else:
                self.checkpoint('abandoned',dict(key=self.pending['info']['key'],bytes=260000000,
                    reason='incomplete, isolated'))
        for i,event in enumerate(self.done,1):
            check(event['info']['position']==i-1,'completion order')
            self.read_tile(event)
            if i%50==0:
                print('Verified completed tiles',i,flush=True)
        if self.done:
            self.j.add('skip',dict(count=len(self.done),last=self.done[-1]['info']['key']))
        if self.interrupted and not self.ready:
            q=next(e for e in self.j.events if e['kind']=='quarantine')
            for ref in q['info']['files'].values():
                self.db.read(ref)
            check(self.db.find(self.db.folder,q['attempt']+'-complete.json',True) is None,'partial receipt')
        if not self.done:
            self.attempt(0)
        if len(self.done)==1:
            self.attempt(1,not self.interrupted)
            if len(self.done)==1:
                return
        if not self.ready:
            proofs=[self.read_tile(e,True) for e in self.done]
            check(self.interrupted and len(proofs)==2,'recovery')
            stats=[e['info']['stats'] for e in self.done]
            forecast=dict(remaining_seconds=sum(s['wall'] for s in stats)*405/2,
                          remaining_transfer=sum(m['size'] for m in self.index['mapping'][10:]))
            self.j.add('recovered',dict(windows=32,proofs=proofs,forecast=forecast))
            saved(self.j.add('ready',dict(count=2,registry=digest(self.raw),limits=capacity(self.db,self.done,self.used))))
            print('Pilot matched. Retain receipt before scale.',forecast)
            return
        if self.j.phase=='scale':
            while len(self.done)<407:
                self.attempt(len(self.done))
        if len(self.done)==407:
            intents=[e for e in self.j.events if e['kind']=='intent']
            results=[e for e in self.j.events if e['kind']=='result']
            check(len(intents)==len(results),'unreconciled transfer')
            allowed={tuple(m['request']):m for m in self.index['mapping']}
            observed=set()
            for request,result in zip(intents,results):
                member=request['info']['member']
                q=tuple(member['request'])
                check(request['attempt']==result['attempt'] and allowed[q]==member
                      and tuple(result['info']['request'])==q,'exposure audit')
                if result['info']['status']=='verified':
                    check(result['info']['accumulated_sha256']==member['published'],'exposure digest')
                    observed.add(q)
            check(observed==set(allowed),'incomplete request reconciliation')
            check(len({t['event_id'] for t in self.tiles})==19 and
                  len({(t['event_id'],t['tile_id']) for t in self.tiles})==65,'coverage')
            _,_,rows=baseline()
            check(not reconcile(rows,self.j.events),'unregistered')
            check(len(ledger_progress(self.j.events,self.tiles)[0])==407,'completion')
            self.db.snapshot=recovery.inventory(self.db)
            for event in self.done:
                self.read_tile(event)
            saved(self.j.add('close',dict(complete=True,train=4720,validation=1792,
                test_processed=0,registry=digest(self.raw),bytes=self.used)))
        else:
            saved(self.j.add('close',dict(complete=False,registry=digest(self.raw),count=len(self.done))))

def process_id():
    return P('/proc/sys/kernel/random/boot_id').read_text().strip()+':'+str(os.getpid())+':'+P('/proc/self/stat').read_text().split()[21]

def tests():
    import subprocess
    result=subprocess.run([sys.executable,'-B','tests/test_stage03b3_v5.py'],check=True,
                          stdout=subprocess.PIPE,text=True)
    return json.loads(result.stdout)

def colab_token():
    # Optional private Colab secret. No token is requested or logged by the notebook.
    from google.colab import userdata
    try:
        return userdata.get('HF_TOKEN')
    except (userdata.SecretNotFoundError,userdata.NotebookAccessError):
        return None

def inspect_index():
    source()
    print('Verifying pinned records and official index only.',flush=True)
    try:
        value=metadata(colab_token())
    except (ValueError,KeyError,TypeError,TimeoutError,OSError) as exc:
        if isinstance(exc,(ValueError,KeyError)) and len(str(exc))<150 and '://' not in str(exc):
            print('Index check stopped:',str(exc))
        raise RuntimeError('No payload access. Index check failed: '+type(exc).__name__) from None
    print(json.dumps(summary(value),indent=2))
    return value

def launch(index,phase):
    from google.colab import auth
    from google.auth import default
    from googleapiclient.discovery import build
    check(phase in ('pilot','resume','scale','verify'),'invalid phase')
    print('Only proceed if the grant is current, you have the latest receipt and all prior workers have stopped.')
    owner=getpass.getpass('Paste grant SHA-256 from the independent Master message: ').strip()
    authorize(owner)
    proof=tests()
    check(len(proof['negative'])>=37 and not proof['forbidden_requests'] and not proof['rejected_body_reads'],'controls')
    check(check_index(index),'mapping drift')
    print('Release manifest',json.dumps(release(index,proof),indent=2))
    auth.authenticate_user()
    api=build('drive','v3',credentials=default()[0],cache_discovery=False)
    return Worker(api,index,proof,owner,colab_token(),phase)

def proceed(worker):
    check(input('After saving the external receipt, type RUN to continue this phase: ').strip()=='RUN','cancelled')
    try:
        worker.execute()
    except (ValueError,KeyError,AssertionError) as exc:
        j=worker.j
        if j.attempt:
            pending=[e for e in j.events if e['attempt']==j.attempt]
            if pending and pending[-1]['kind'] not in TERMINAL:
                import traceback
                trace=[(P(f.filename).name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)]
                worker.checkpoint('failed',dict(key=pending[0]['info']['key'],error=type(exc).__name__,trace=trace))
        saved(j.add('hold',dict(error=type(exc).__name__,count=len(worker.done))))
        raise
    except Exception as exc:
        print('Drive status',getattr(getattr(exc,'resp',None),'status','unknown'),flush=True)
        raise RuntimeError('Stop and reconcile the remote ledger. Failure type: '+type(exc).__name__) from None

def main():
    p=argparse.ArgumentParser()
    p.add_argument('phase',nargs='?',default='offline',
                   choices=['offline','metadata','release','pilot','resume','scale','verify'])
    phase=p.parse_args().phase
    if phase=='offline':
        tiles,plan,rows=baseline()
        print(len(tiles),len(plan),rows[-1]['run_id'],digest(encode(source())))
    elif phase=='metadata':
        print(summary(metadata()))
    else:
        check('google.colab' in sys.modules,'run from private Colab via %run')
        idx=inspect_index()
        if phase=='release':
            print(json.dumps(release(idx,tests()),indent=2))
        else:
            proceed(launch(idx,phase))

if __name__=='__main__':
    main()
