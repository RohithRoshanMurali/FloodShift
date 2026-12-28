import datetime as dt
import fcntl, hashlib, json, os, platform, sys, uuid
from pathlib import Path as P

def sha(b):
    return hashlib.sha256(b).hexdigest()

def digest(p):
    return sha(P(p).read_bytes())

def verify(ok):
    if not ok:
        raise ValueError

def now():
    return dt.datetime.now(dt.timezone.utc)

def write(p,b):
    with p.open('xb') as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    verify(p.read_bytes()==b)

reg=P('06_experiments/experiment_registry.jsonl')
cfg=P('05_configs/stage03b1_pilot_v1.json')
base=P('11_verification/audit_reports/stage03')
reports=P('00_project_management/stage_reports')
mode=sys.argv[1:]
verify(mode in (['test'],['package']) and sys.dont_write_bytecode)
with reg.open('ab') as f:
    fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    old=reg.read_bytes()
    lines=old.splitlines(True)
    plan=json.loads(cfg.read_bytes())
    verify(sha(b''.join(lines[:50]))==plan['prefix'] and old.endswith(b'\n'))
    history=[json.loads(line) for line in lines]
    verify(len({r['run_id'] for r in history})==len(lines))
    for p,h in (plan['inputs']|plan['scripts']).items():
        verify(digest(p)==h)
    for i,r in enumerate(history[49:],49):
        verify(r['registry_before']==sha(b''.join(lines[:i])))
        rp=base/r['run_id']/'receipt.json'
        verify(all(digest(k)==v for k,v in (r['artifacts']|r['source_sha256']).items()))
        artifacts=r['artifacts'].copy()
        verify(artifacts.pop(str(rp))==digest(rp))
        verify(json.loads(rp.read_bytes())==dict(r,artifacts=artifacts))
    verify(history[49]['run_id']==plan['parent'])
    if mode==['package']:
        verify(history[-1]['scope']=='pilot_v1_test' and history[-1]['status']=='PASS')
    start=now()
    rid=start.strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:10]
    out=base/rid
    out.mkdir()
    rec=dict(schema=1,stage='03B1',run_id=rid,batch_id=rid,start_utc=start.isoformat(),
             parent=history[-1]['run_id'],device='cpu',cost_usd=0,seed=None,split='none',
             scope='pilot_v1_'+mode[0],platform=platform.platform(),runtime=dict(python=platform.python_version()),
             source_sha256=plan['scripts'],config_sha256=digest(cfg),dataset_revision=history[49]['dataset_revision'],
             errors=[],status='FAILED',registry_before=sha(old))
    files=[cfg]
    try:
        if mode==['test']:
            from b1pilot_checks_v1 import validate
            safe,summary=validate()
            verify(summary['output_sha256']==sha(safe))
            write(out/'projection.json',safe)
            write(out/'checks.json',json.dumps(summary,indent=2).encode())
        else:
            prior=base/rec['parent']
            summary=json.loads((prior/'checks.json').read_bytes())
            verify(summary['total']==len(set(summary['checks'])) and
                   summary['output_sha256']==digest(prior/'projection.json'))
            for suffix in ('Feasibility','Protocol','Handoff'):
                p=reports/('FloodShift_Evidence_Pilot_'+suffix+'.md')
                verify(rec['parent'] in p.read_text() and 'D45' in p.read_text())
                files.append(p)
            write(out/'index.json',json.dumps(plan['inputs']|history[-1]['artifacts']|
                  {str(p):digest(p) for p in files},indent=2).encode())
        rec['status']='PASS'
    except BaseException:
        rec['errors']=['CONTROL_FAILURE']
    end=now()
    rec.update(end_utc=end.isoformat(),duration_seconds=(end-start).total_seconds(),
               artifacts={str(p):digest(p) for p in files+list(out.iterdir())})
    receipt=out/'receipt.json'
    write(receipt,json.dumps(rec,indent=2).encode())
    rec['artifacts'][str(receipt)]=digest(receipt)
    verify(reg.read_bytes()==old)
    f.write((json.dumps(rec)+'\n').encode())
    f.flush()
    os.fsync(f.fileno())
    print(rid,rec['status'],digest(receipt))
