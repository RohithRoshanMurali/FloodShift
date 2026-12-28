"""Direct Drive API, write-once IDs and independent remote readback."""
import datetime, io, json, time, uuid, os, fcntl
from access_v2 import BASE,REG,REV,PARENT,P,check,digest,encode,sha

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def uid():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:10]

OLD='49a725b804081d15d39ef17c525d63959317aa9c8e222ebef9c2fcf3d9dd1c46'
HEAD='0c7f7939dff6d05cf2174631e760c7bda50eb4ef3a9608f9889e26f4d9ed9b22'
ATTEMPT='20261228T140856Z_0210e8adcb'
OPEN='f19a161c37e986bb1c18fbb73c1a5a82a2f9c6380e6ef01675fbc05eeca15a67'

class Paced:
    """Serialize Drive calls. Retry only explicit throttling, never ambiguous creates."""
    def __init__(self):
        self.next_call=0
        self.retries=0
    def run(self,req):
        for i in range(6):
            time.sleep(max(0,self.next_call-time.monotonic()))
            self.next_call=time.monotonic()+1.15
            try:
                return req.execute(num_retries=0)
            except Exception as err:
                status=getattr(getattr(err,'resp',None),'status',0)
                if status==403:
                    try:
                        reasons=[x['reason'] for x in json.loads(err.content)['error']['errors']]
                    except (AttributeError,ValueError,KeyError,TypeError):
                        raise RuntimeError('unclassified Drive 403') from None
                    if not reasons or not set(reasons)<={'userRateLimitExceeded','rateLimitExceeded'}:
                        raise
                elif status!=429:
                    raise
                if i==5:
                    raise
                delay=str(err.resp.get('retry-after',''))
                wait=max(15*2**i,int(delay) if delay.isdecimal() else 0)
                if wait>300:
                    raise
                self.retries+=1
                print('Drive throttled. Waiting',wait,'seconds before retry',i+1,flush=True)
                time.sleep(wait)

def prior(events):
    check(len(events)>=14 and digest(encode(events[0]))==OPEN
          and digest(encode(events[13]))==HEAD,'prior ledger anchor')
    check(events[2]['attempt']==ATTEMPT and events[2]['info']['key']=='EMSR235-1-0','pilot key')
    check([e['kind'] for e in events[:14]]==
          ['open','mapping','begin']+['intent','result']*3+['freeze']+['intent','result']*2,'pilot order')
    check(all(e['attempt']==ATTEMPT for e in events[2:14]),'prior attempt')
    return events[0]['info']['release']

class Remote:
    def __init__(self,api):
        self.api=api
        self.call=Paced().run
        self.f=api.files()
        self.ids=[]
        self.project='root'
        for name in P.cwd().relative_to('/content/drive/MyDrive').parts:
            self.project=self.find(self.project,name)
        self.registry=self.find(self.find(self.project,'06_experiments'),REG.name)
        self.audit=self.project
        for name in BASE.parts:
            self.audit=self.find(self.audit,name)
        self.folder=self.find(self.audit,'FS-03B3-DEV-001',True)

    def find(self,parent,name,optional=False):
        check("'" not in name and '/' not in name,'name')
        data=self.call(self.f.list(q=f"'{parent}' in parents and trashed=false and name='{name}'",
                         fields='nextPageToken,files(id)',pageSize=2))
        if optional and not data['files']:
            return None
        check(len(data['files'])==1 and not data.get('nextPageToken'),'missing or duplicate '+name)
        return data['files'][0]['id']

    def next_id(self):
        if not self.ids:
            self.ids=self.call(self.f.generateIds(count=100,space='drive'))['ids']
        return self.ids.pop()

    def quota(self):
        q=self.call(self.api.about().get(fields='storageQuota(limit,usage)'))['storageQuota']
        return int(q['limit'])-int(q['usage'])

    def get(self,fid):
        return self.call(self.f.get_media(fileId=fid))

    def remote_registry(self,data):
        for _ in range(30):
            if self.get(self.registry)==data:
                return
            time.sleep(2)
        raise ValueError('remote registry has not synchronized')

    def init(self):
        check(self.folder is None,'prior state exists')
        self.folder=self.call(self.f.create(body=dict(name='FS-03B3-DEV-001',parents=[self.audit],
                 mimeType='application/vnd.google-apps.folder'),fields='id'))['id']
        check(self.find(self.audit,'FS-03B3-DEV-001')==self.folder,'duplicate writer')
        self.put('genesis.json',encode(dict(first=self.next_id(),created=utc())))

    def put(self,name,data,fid=None):
        from googleapiclient.http import MediaIoBaseUpload
        fid=fid or self.next_id()
        media=MediaIoBaseUpload(io.BytesIO(data),mimetype='application/octet-stream',resumable=False)
        res=self.call(self.f.create(body=dict(id=fid,name=name,parents=[self.folder]),media_body=media,
                          fields='id'))
        check(res['id']==fid and self.get(fid)==data,'remote readback')
        return dict(id=fid,sha256=digest(data),size=len(data),name=name)

    def read(self,ref):
        data=self.get(ref['id'])
        check(len(data)==ref['size'] and digest(data)==ref['sha256'],'remote drift')
        return data

    def events(self):
        # Only JSON ledger objects, never fetch data objects during discovery.
        ids={}
        token=None
        while True:
            batch=self.call(self.f.list(q=f"'{self.folder}' in parents and trashed=false and name contains 'ledger-'",
                fields='nextPageToken,files(id,name)',pageSize=1000,pageToken=token))
            for f in batch['files']:
                check(f['name'] not in ids,'duplicate event')
                ids[f['name']]=f['id']
            token=batch.get('nextPageToken')
            if not token:
                break
        return ids

THIRD='053f469c121c86c49b9d5da19f0a742bf261d4b0fd3e0c4c6d0dbe12a6a3dd62'
CAPACITY_HOLD='8c71215eba6fd84a7c12f1ccc61eda3c62ce764f8fc613e2f50e16ed0424d82f'
FIRST_DONE='20261228T142044Z_f8fda87862'
REG57='2a0fb27a4f2c1d6527c95c40f0856f05681f6c757a6625821b7e9785d62f0b02'

def capacity_event(event):
    return (event.get('seq')==29 and event.get('kind')=='hold'
            and digest(encode(event))==CAPACITY_HOLD)

def check_chain(events,first,release,external):
    prev=None
    nxt=first
    sessions=set()
    saved=None
    check(len(events)>=30 and release not in (OLD,THIRD),'recovery release required')
    prior([e for _,e in events])
    check(capacity_event(events[29][1]) and events[28][1]['attempt']==FIRST_DONE
          and events[28][1]['kind']=='complete','specific capacity stop required')
    if len(events)>30:
        check(events[30][1]['kind']=='open' and events[30][1]['phase']=='resume','resume only')
    for i,(fid,event) in enumerate(events):
        expected=OLD if i<14 else THIRD if i<30 else release
        check(fid==nxt and event['seq']==i and event['prev']==prev and event['release']==expected,'chain')
        if event['kind']=='hold':
            check(capacity_event(event),'unresolved hold')
        if event['kind']=='open':
            check(event['session'] not in sessions,'repeated session')
            sessions.add(event['session'])
        else:
            check(i>0 and event['session']==events[i-1][1]['session'],'session mismatch')
        prev=digest(encode(event))
        nxt=event['next']
        if event['kind'] in ('open','interrupt','ready','close','hold'):
            saved=event
    check(saved and saved==external and (saved['kind']!='hold' or capacity_event(saved)),'latest external receipt required')
    return prev,nxt

class Journal:
    def __init__(self,store,release,external):
        self.db=store
        self.release=release
        self.head=None
        self.events=[]
        if not store.folder:
            check(external is None,'rollback')
            store.init()
        else:
            check(external is not None,'external receipt missing')
        self.nxt=json.loads(store.get(store.find(store.folder,'genesis.json')))['first']
        if external is not None:
            ids=store.events()
            items=[]
            for i in range(len(ids)):
                fid=ids[f'ledger-{i:07}.json']
                items.append((fid,json.loads(store.get(fid))))
            self.head,self.nxt=check_chain(items,self.nxt,release,external)
            self.events=[x[1] for x in items]
        self.session=uid()
        self.phase=None
        self.attempt=None

    def add(self,kind,info):
        row=dict(seq=len(self.events),session=self.session,phase=self.phase,attempt=self.attempt,
                 utc=utc(),operator='Rohith Roshan Murali',kind=kind,info=info,release=self.release,
                 prev=self.head,next=self.db.next_id())
        # The predecessor allocated this exact ID. Drive rejects a second creation.
        self.db.put(f"ledger-{row['seq']:07}.json",encode(row),self.nxt)
        self.nxt=row['next']
        self.head=digest(encode(row))
        self.events.append(row)
        return row

def register(db,event,root,raw):
    rid=event['attempt']
    now=utc()
    row=dict(schema=2,stage='03B3',scope='FS-03B3-DEV-001',status='PARTIAL',
             phase=event['phase'],run_id=rid,batch_id=rid,parent=json.loads(raw.splitlines()[-1])['run_id'],
             registry_before=digest(raw),dataset_revision=REV,source_sha256={},artifacts={},
             release=event['release'],session=event['session'],utc=now,device='cpu',cost_usd=0,seed=42,
             ledger=digest(encode(event)),result=event['kind'],key=event['info']['key'])
    path=root/rid/'receipt.json'
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        old=json.loads(path.read_bytes())
        row['utc']=old['utc']
        check(row==old,'orphan conflict')
    else:
        with path.open('xb') as f:
            f.write(encode(row))
            f.flush()
            os.fsync(f.fileno())
    check(path.read_bytes()==encode(row),'receipt')
    for _ in range(30):
        directory=db.find(db.audit,rid,True)
        remote=db.find(directory,'receipt.json',True) if directory else None
        if remote and db.get(remote)==encode(row):
            break
        time.sleep(2)
    else:
        raise ValueError('receipt sync')
    row['artifacts'][str(path)]=sha(path)
    db.remote_registry(raw)
    with REG.open('ab') as f:
        try:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (38,95):
                raise
        check(REG.read_bytes()==raw,'registry race')
        f.write(encode(row))
        f.flush()
        os.fsync(f.fileno())
    expected=raw+encode(row)
    check(REG.read_bytes()==expected,'registry readback')
    db.remote_registry(expected)
    return expected
