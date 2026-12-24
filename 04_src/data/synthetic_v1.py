from pathlib import Path
import sys, json, hashlib, time, platform, secrets, resource
from datetime import datetime,timezone
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def now(): return datetime.now(timezone.utc)
if __name__=='__main__':
    start=now()
    reg=Path('06_experiments/experiment_registry.jsonl')
    before=sha(reg)
    rid=start.strftime('%Y%m%dT%H%M%SZ_')+secrets.token_hex(5)
    out=Path('11_verification/audit_reports/stage02')/rid
    out.mkdir(parents=True)
    sys.path[:0]=['04_src/data','tests/unit','tests/integration']
    src=['04_src/data/synthetic_v1.py','04_src/data/fixtures_v1.py','tests/unit/test_support_v1.py','tests/integration/test_loader_v1.py']
    config='05_configs/stage02_v1.json'
    versions={'python':platform.python_version()}
    results={}
    errors=[]
    try:
        import numpy as np
        versions['numpy']=np.__version__
        from test_support_v1 import test_support,test_terrain,test_windows
        tests=[test_support,test_terrain,test_windows]
        if '--torch' in sys.argv:
            from test_loader_v1 import test_loader,torch
            versions['torch']=torch.__version__
            tests.append(test_loader)
        if not __debug__: raise RuntimeError('assertions disabled')
        for fn in tests:
            try: fn()
            except Exception as e:
                errors.append(fn.__name__+' '+type(e).__name__)
                results[fn.__name__]='FAIL'
            else: results[fn.__name__]='PASS'
    except Exception as e:
        errors.append(type(e).__name__)
    end=now()
    source={p:sha(p) for p in src}
    row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,scope='synthetic fixtures',platform=platform.system(),device='cpu',runtime=versions,start_utc=start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-start).total_seconds(),dataset_revision=json.loads(Path(config).read_text())['revision'],source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(config),status='FAILED' if errors else 'PASS',errors=errors)
    receipt=out/'receipt.json'
    doc=dict(row,source=source,seed=42,split='N/A',parent='20261224T112717Z_064e7dc83e',expected='PASS per executed test',observed=results,cpu_s=time.process_time(),peak_rss_native=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    with receipt.open('x') as f: json.dump(doc,f)
    if json.loads(receipt.read_text())!=doc or sha(reg)!=before: raise RuntimeError('readback or writer')
    row['artifacts']={str(receipt):sha(receipt)}
    with reg.open('a') as f: f.write(json.dumps(row)+'\n')
    if json.loads(reg.read_text().splitlines()[-1])!=row: raise RuntimeError('registry')
    print(row,results)
    if errors: raise RuntimeError('synthetic failure')
