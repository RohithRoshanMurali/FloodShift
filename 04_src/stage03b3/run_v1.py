"""Run from project root. Offline by construction. No acquisition override."""
import argparse,datetime,fcntl,json,os,sys,tempfile
from pathlib import Path as P
from scope_v1 import (preflight,manifest,resources,gate,table,verify_files,encode,sha,
                      digest,check,REG,BASE,REV,CFG,FILES,RUN)
sys.path.insert(0,str(P(__file__).resolve().parents[2]/'tests'))
from recovery_v1 import code,runtime,put
from test_stage03b3_v1 import suite,rehearsal
from fixture_v1 import geotiff_test

NB=P('03_notebooks/02_preprocessing/Stage03B3_v1.ipynb')
REPORT=P('00_project_management/stage_reports')
def now():
    return datetime.datetime.now(datetime.timezone.utc)

def audit():
    env=runtime()
    controls=suite()
    for step in ('pilot','resume','scale'):
        import subprocess
        r=subprocess.run([sys.executable,'-B',__file__,step],capture_output=True,text=True)
        check(r.returncode!=0 and 'PermissionError: D39/D45' in r.stderr,'gate')
        controls[step]=r.stderr.splitlines()[-1]
    result=rehearsal()
    geo=geotiff_test() if env['rasterio'] else 'unexecuted'
    return dict(environment=env,controls=controls,recovery=result,tiff=geo,
                resources=resources(None,tempfile.gettempdir()),actual_payload_reads=0)

def publish(raw,data,rid,start,sources,roles,req):
    check(len(raw.splitlines())==53 and code()==sources,'stale publication')
    root=BASE/rid
    root.mkdir()
    index={}
    def write(name,obj):
        index[str(root/name)]=put(root/name,encode(obj))
    write('roles_v1.json',roles)
    write('development_plan_v1.json',req)
    write('offline.json',data)
    write('environment.json',data['environment'])
    write('checkpoints.json',data['recovery']['receipts'])
    write('progress.json',dict(train=0,validation=0,test=0,remaining=407,planned_test=103,
                               next_keys=roles['tiles'][:2],state='DENY'))
    history=table('inactive_activations.csv')+table('exclusions.csv')
    check(len({x['event'] for x in history})==len(history)==219,'history')
    write('exposure.json',[dict(operator='Codex',utc=start.isoformat(),scope='metadata only',
        event=x['event'],small=x['small'],large=x['large'],prior=x['prior'],portfolio=x['proposed'],
        reason='offline scope verification',payload_reads=[],access='DENY',
        on_exposure='disqualify as unseen in all older drafts') for x in history])
    write('inputs.json',FILES|{str(p):sha(p) for p in [NB,CFG,
        P('00_project_management/execution_prompts/FloodShift_Stage_03B3_Prompt.txt')]})
    index.update(json.loads((root/'inputs.json').read_bytes()))
    for suffix in ['QC','Handoff']:
        p=REPORT/f'FloodShift_Stage_03B3_{suffix}.md'
        check(rid in p.read_text(),'report id')
        index[str(p)]=sha(p)
    write('checksums.json',dict(index)|sources)
    end=now()
    row=dict(schema=1,stage='03B3',run_id=rid,batch_id=rid,parent=RUN,status='PARTIAL',
             scope='offline only',seed=42,device='cpu',cost_usd=0,dataset_revision=REV,
             start_utc=start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-start).total_seconds(),
             source_sha256=sources,config_sha256=sha(CFG),artifacts=index,runtime=data['environment'],
             registry_before=digest(raw),errors=['D39/D45 live custody evidence absent'])
    write('receipt.json',row)
    verify_files(index|sources)
    with REG.open('ab') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(REG.read_bytes()==raw,'registry changed')
        f.write(encode(row))
        f.flush()
        os.fsync(f.fileno())
        check(REG.read_bytes()==raw+encode(row),'registry readback')
    print(rid,sha(root/'receipt.json'))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('step',nargs='?',default='preflight',
                   choices=['preflight','pilot','resume','scale','verify','rehearse'])
    step=p.parse_args().step
    raw=preflight(replay=not P('/content/drive/MyDrive').is_dir())
    roles,req=manifest()
    summary=dict(stage='03B3',status='PARTIAL',scope_sha256=digest(encode(req)),
                 planned=len(req),real_reads=0,live='DENY',environment=runtime(),
                 resources=resources(None,tempfile.gettempdir()))
    if step in ('pilot','resume','scale'):
        gate(req,req,req[0],REV)
    if step=='verify':
        check(len(raw.splitlines())>53,'no registered rehearsal')
        path=BASE/json.loads(raw.splitlines()[-1])['run_id']
        check((path/'development_plan_v1.json').read_bytes()==encode(req) and
              (path/'roles_v1.json').read_bytes()==encode(roles),'manifest drift')
        summary['verified']=path.name
    if step=='rehearse':
        data=audit()
        summary.update(rejections=data['controls']['rejected'],replays=data['recovery']['verified_replays'],
                       tiff=data['tiff'],forbidden=data['controls']['forbidden_calls'])
    print(encode(summary).decode().strip())

if __name__=='__main__':
    main()
