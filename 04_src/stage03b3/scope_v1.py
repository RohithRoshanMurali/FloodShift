"""Pure metadata gate. There is deliberately no live transport or caller unlock."""
import csv, hashlib, json, subprocess, sys, shutil
from collections import Counter
from pathlib import Path as P

RUN='20261228T075216Z_28f0fcc1ef'
BASE=P('11_verification/audit_reports/stage03')
REG=P('06_experiments/experiment_registry.jsonl')
CFG=P('05_configs/stage03b3_v1.json')
REV='5952ee373f64fdb2a8f45705d78e78d44a62afcd'
CAT=P('11_verification/audit_reports/stage01/20261224T110203Z_ba565f191a/metadata.jsonl')
FILES={
 f"02_data/metadata/{REV}_get_data.py.bin":"bd42a1c844a6aedfb494dcbb12ebf196b8dcc134a105869965916ace4373f839",
 '00_project_management/master_charter/FloodShift_Master_Record_011.md':'ff9f00371295d6a53f323a3efd8dfc644fc30399cdf2f0c1f9f997d974cfcbad',
 '00_project_management/decision_logs/FloodShift_Scientific_Decisions_011.md':'b31ae2bc2d829ec01254838bf9c533dee94ee263eee4d6598431d7de8a61be83',
 '00_project_management/stage_reports/FloodShift_Stage_03B2_Master_Review.md':'de5540e42e25955fc7aef35bf93136c800da362e17eb6121e3b61fab265572d6',
 '02_data/metadata/access_20261224T105341Z_988969f541.md':'ae45fe6b8ea19f2b637826b15e0ed906e2f19ed04c65d23dba8393cb0fd37aee',
 f'02_data/metadata/{REV}_README.md.bin':'27cf07af038cf68e8e55e3be48b9e5e7b6f4901197f4de07442fc8980555f8bf',
 str(BASE/RUN/'receipt.json'):'971735e5106fa0bbae5d17e5725ae933dfa0fec0719769331ea83de12fa41770',
 str(CFG):'30ab7f1ab5435e65463509dcf71638c9f3af85ef033c9f607a60b82ac415e37b'}
LAYERS={'s1grd_pre':'input','s1grd_post':'input','dem':'input','label':'target','validity':'target'}
SEALED={'EMSR176','EMSR410','EMSR507','EMSR646','EMSR853'}

def check(ok,why):
    if not ok:
        raise ValueError(why)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def sha(path):
    p=P(path)
    check(not p.is_absolute() and '..' not in p.parts and p.resolve()==P.cwd()/p,str(p))
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def encode(x):
    return (json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n').encode()

def verify_files(index):
    for path,h in index.items():
        check(sha(path)==h,path)

def preflight(replay=True):
    verify_files(FILES)
    raw=REG.read_bytes()
    lines=raw.splitlines(True)
    check(digest(b''.join(lines[:53]))=='86a9d3132238e4ad6615f628dcccb8102a3764f4093402c89f234d3661bad312','registry prefix')
    rows=list(map(json.loads,lines))
    check(len({r['run_id'] for r in rows})==len(rows),'duplicate run')
    check([r['run_id'] for r in rows if r.get('stage')=='03B2' and r['status']=='PASS']==[RUN],'parent')
    for i,r in enumerate(rows[52:],52):
        if i>52:
            check(r.get('stage')=='03B3' and r['scope']=='offline only' and r['status']=='PARTIAL'
                  and r['parent']==rows[i-1]['run_id'],'unreviewed later run')
        check(r['registry_before']==digest(b''.join(lines[:i])) and r['dataset_revision']==REV,'chain')
        path=BASE/r['run_id']/'receipt.json'
        verify_files(r['artifacts'] | r['source_sha256'])
        rec=json.loads(path.read_bytes())
        rec['artifacts'][str(path)]=sha(path)
        check(rec==r and sha('05_configs/stage03b2_v1.json' if i==52 else CFG)==r['config_sha256'],'receipt')
    verify_files(json.loads((BASE/RUN/'inputs.json').read_bytes()))
    if replay:
        subprocess.run([sys.executable,'-B','04_src/evaluation/stage03b2_v1.py'],check=True)
    return raw

def table(name):
    with (BASE/RUN/name).open() as f:
        return list(csv.DictReader(f))

def manifest():
    a=table('inactive_activations.csv')
    t=table('inactive_tiles.csv')
    roles={r['event']:r['proposed'] for r in a}
    check(len(a)==len(roles)==24 and Counter(roles.values())==dict(train=14,validation=5,test=5)
          and {k for k,v in roles.items() if v=='test'}==SEALED and 'EMSR712' not in roles,'roles')
    frozen={(r['event'],int(r['area']),int(r['bbox'])):
            (r['proposed'],r['utm'],r['vendor_split'],r['catalog']) for r in t}
    with CAT.open() as f:
        cat=[r for r in map(json.loads,f) if r['event_id'] in roles]
    rebuilt={(r['event_id'],int(r['tile_id']),int(r['bbox_id'])):
             (roles[r['event_id']],r['utm_crs'],r['split'],r['catalog']) for r in cat}
    check(len(cat)==len(t)==len(rebuilt)==510 and frozen==rebuilt,'catalogue mismatch')
    keys=[]
    for role,n,m in [('train',295,57),('validation',112,8),('test',103,19)]:
        group=sorted(k for k,v in rebuilt.items() if v[0]==role)
        check(len(group)==n and len({k[:2] for k in group})==m,role)
        for key in group:
            keys.append(dict(event_id=key[0],tile_id=key[1],bbox_id=key[2],role=role,
                             crs=rebuilt[key][1],vendor_split=rebuilt[key][2],windows=16))
    requests=[[r['role'],r['event_id'],r['tile_id'],r['bbox_id'],layer,op]
              for r in keys if r['role']!='test' for layer,op in LAYERS.items()]
    independent={(r['proposed'],r['event'],int(r['area']),int(r['bbox']),l,
                  'target' if l in ('label','validity') else 'input')
                 for r in t if r['proposed'] in ('train','validation')
                 for l in ('dem','s1grd_pre','s1grd_post','label','validity')}
    check(len(requests)==len(independent)==2035 and set(map(tuple,requests))==independent,'scope')
    refs={name:sha(BASE/RUN/name) for name in ('inactive_tiles.csv','inactive_activations.csv')}
    return dict(version=1,parent=RUN,frozen=refs,revision=REV,tiles=keys),requests

def validate_request(requests,expected,key,revision):
    check(requests==expected and revision==REV and key in expected,'denied request')

def gate(requests,expected,key,revision):
    validate_request(requests,expected,key,revision)
    raise PermissionError('D39/D45 independent authority and durable anchor unavailable')

def resources(drive_free,scratch):
    c=json.loads(CFG.read_bytes())
    need=c['drive_work']+c['backup']+c['reserve']
    disk=shutil.disk_usage(scratch).free
    return dict(drive_free=drive_free,drive_required=need,disk_free=disk,
                disk_required=c['scratch']+c['reserve'],cache_bytes=0,
                sufficient=drive_free is not None and drive_free>=need and disk>=c['scratch']+c['reserve'])
