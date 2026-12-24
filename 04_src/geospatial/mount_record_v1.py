from pathlib import Path
import json,secrets,hashlib,datetime
def digest(b): return hashlib.sha256(b).hexdigest()
reg=Path('06_experiments/experiment_registry.jsonl')
nb=json.loads(Path('03_notebooks/02_preprocessing/Stage02.ipynb').read_text())
cell=nb['cells'][0]
assert any(o.get('ename')=='ValueError' and o.get('evalue')=='mount failed' for o in cell['outputs'])
end=datetime.datetime.now(datetime.timezone.utc)
rid=end.strftime('%Y%m%dT%H%M%SZ_')+secrets.token_hex(5)
p=Path('11_verification/audit_reports/stage02')/rid/'receipt.json'
p.parent.mkdir(parents=True)
cfg=Path('05_configs/stage02_v1.json')
row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,scope='retrospective mount failure, recorded UTC, execution timestamps unknown',platform='Colab',device='unverified',runtime={'python':'3.13'},start_utc=None,end_utc=None,duration_seconds=None,dataset_revision=json.loads(cfg.read_text())['revision'],source_sha256=digest(''.join(cell['source']).encode()),config_sha256=digest(cfg.read_bytes()),status='FAILED',errors=['ValueError: mount failed'])
doc=dict(row,recorded=end.isoformat(),expected='Drive mounted',observed='mount failed before script',split='N/A',seed=None,source=cell['source'])
with p.open('x') as f: json.dump(doc,f)
assert json.loads(p.read_text())==doc
row['artifacts']={str(p):digest(p.read_bytes())}
with reg.open('a') as f: f.write(json.dumps(row)+'\n')
assert json.loads(reg.read_text().splitlines()[-1])==row
print(row['artifacts'])
