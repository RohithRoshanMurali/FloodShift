from pathlib import Path as P
import datetime as dt,json,hashlib,uuid,sys,traceback,platform,fcntl
def now():return dt.datetime.now(dt.timezone.utc)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(P(p).read_bytes())
start=now()
rid=start.strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:10]
reg=P('06_experiments/experiment_registry.jsonl')
cfg=P('05_configs/stage03b1_cont_20261228.txt')
out=P('11_verification/audit_reports/stage03')/rid
reports=P('00_project_management/stage_reports')
src=P(__file__).relative_to(P.cwd())
job=src.with_name(sys.argv[1])
with reg.open('ab') as f:
 fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 old=reg.read_bytes()
 out.mkdir()
 record=dict(schema=1,stage='03B1',run_id=rid,batch_id=rid,start_utc=start.isoformat(),parent='20261228T070947Z_dc3f056ae0',device='cpu',cost_usd=0,seed=42,split='none',scope=job.name,platform=platform.platform(),runtime=dict(python=platform.python_version()),source_sha256={str(p):digest(p) for p in [src,job]},config_sha256=digest(cfg),dataset_revision=json.loads(P('05_configs/stage03a_v1.json').read_text())['revision'],errors=[],status='FAILED',registry_before=sha(old))
 extra=[cfg]
 try:
  assert __debug__ and digest(cfg)=='cd30773b445a3878938372c4a477eef043daf9edb3dd7ea0672867ab7ed17c9d'
  lines=old.splitlines(True)
  assert sha(b''.join(lines[:42])) in cfg.read_text() and len({json.loads(x)['run_id'] for x in lines})==len(lines)
  for priorline in lines[35:]:
   prior=json.loads(priorline)
   assert all(digest(k)==h for k,h in (prior["artifacts"]|prior["source_sha256"]).items())
  exec(compile(job.read_text(),str(job),'exec'))
  record['status']='PASS'
 except BaseException:
  record['errors']=[traceback.format_exc()]
  print(record['errors'][0])
 end=now()
 record.update(end_utc=end.isoformat(),duration_seconds=(end-start).total_seconds(),artifacts={str(p):digest(p) for p in list(out.rglob('*'))+extra if p.is_file()})
 receipt=out/'receipt.json'
 receipt.write_text(json.dumps(record,indent=2))
 record['artifacts'][str(receipt)]=digest(receipt)
 assert reg.read_bytes()==old
 f.write((json.dumps(record)+'\n').encode())
 print(rid,record['status'],digest(receipt))
