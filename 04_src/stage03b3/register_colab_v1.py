"""One-time registration of the user-supplied offline evidence, never a live grant."""
import ast, datetime, fcntl, json, os, uuid
from pathlib import Path as P
from scope_v1 import BASE, CFG, REG, REV, check, digest, encode, manifest, preflight, sha, verify_files

def now():
    return datetime.datetime.now(datetime.timezone.utc)

def register():
    start=now()
    raw=preflight()
    parent='20261228T080432Z_51e1cea4e9'
    check(digest(raw)=='e18f20125febba36c3853aad00cf0fba1507635fddb614d1db49583c419bd502','prefix')
    prior=json.loads(raw.splitlines()[-1])
    check(prior['run_id']==parent,'parent')
    nb=P('03_notebooks/02_preprocessing/Stage03B3_Colab_Working.ipynb')
    snapshot=nb.read_bytes()
    cells=json.loads(snapshot)['cells']
    check(len(cells)==3 and all(o['output_type']=='stream' for c in cells for o in c['outputs']),'cells')
    def stdout(c):
        return [l for o in c['outputs'] if o['name']=='stdout'
                for l in ''.join(o['text']).splitlines() if l.startswith('{')]
    a,=stdout(cells[0])
    b,=stdout(cells[1])
    c,d=stdout(cells[2])
    first,second,trial=map(json.loads,(a,c,d))
    quota=ast.literal_eval(b)
    roles,plan=manifest()
    scope=digest(encode(plan))
    check(first['verified']==second['verified']==parent,'verification')
    for row in [first,second,trial]:
        check(row['environment']==trial['environment'] and row['stage']=='03B3'
              and row['status']=='PARTIAL' and row['scope_sha256']==scope and row['live']=='DENY'
              and row['real_reads']==0 and row['planned']==len(plan)==2035,'scope')
    check([trial[k] for k in ('rejections','replays','forbidden','tiff')]==[132,2,0,'synthetic PASS'],'rehearsal')
    check(quota==dict(drive_free_bytes=5478568585169,scratch_free_bytes=115510362112,
          required_drive_bytes=194840000000,required_scratch_bytes=12000000000),'reported quota')
    check(quota['drive_free_bytes']>=quota['required_drive_bytes'] and
          min(quota['scratch_free_bytes'],trial['resources']['disk_free'])>=quota['required_scratch_bytes'],'storage')
    rid=start.strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:10]
    root=BASE/rid
    root.mkdir()
    files={}
    def save(p,data):
        with p.open('xb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        check(p.read_bytes()==data,'readback')
        files[str(p)]=digest(data)
    save(root/'working_snapshot.ipynb',snapshot)
    save(root/'colab.json',encode(dict(first=first,quota=quota,second=second,rehearsal=trial,
         provenance='User output reconciled to synchronized notebook. Summary only, no independent runtime attestation.')))
    failed=BASE/'colab_03b3_first_attempt/Stage03B3_v1_failed.ipynb'
    files[str(failed)]=sha(failed)
    for name,obj in [('roles_v1.json',roles),('development_plan_v1.json',plan)]:
        check(encode(obj)==(BASE/parent/name).read_bytes(),'plan')
        save(root/name,encode(obj))
    for name in ['exposure.json','progress.json']:
        p=BASE/parent/name
        files[str(p)]=sha(p)
    followup=json.loads(snapshot)
    for cell in followup['cells']:
        cell['outputs']=[]
        cell['execution_count']=None
        cell['metadata']={}
        cell['source']=[line.replace(parent,rid) for line in cell['source']]
        compile(''.join(cell['source']),'cell','exec')
    followup['metadata']={'kernelspec':{'name':'python3','display_name':'Python 3','language':'python'}}
    template=encode(followup)
    save(root/'replay_template.json',template)
    report=f"""# Stage 03B3 Colab evidence and Master handoff addendum

28 December 2026 IST. Private. PARTIAL. Offline Colab checks passed.

Registration {rid} records notebook evidence for parent {parent}. Registration times refer to local reconciliation. This supersedes the pending Colab and unknown quota statements in the original reports only. Preserve the original receipts and both notebook attempts. First attempt failed verification after Colab saved outputs into the registered notebook. Restored the exact pinned bytes and used a separate working copy. No relaxed hash checks.

The supplied outputs match the synchronized notebook. Both checks verified the parent and scope {scope}. Python 3.13.18, GDAL 3.12.2, rasterio 1.5.2, NumPy 2.4.6. The rehearsal reports 132 rejected cases, zero forbidden calls, two matched synthetic replays and synthetic GeoTIFF PASS. No live reads. Synthetic files used runtime temporary storage. No proof of Drive restart durability or real source access.

Quota observation in bytes was 5,478,568,585,169 Drive and 115,510,362,112 scratch against 194,840,000,000 and 12,000,000,000 required. Two HTTP timeout warnings did not prevent quota retrieval. CLI resources(None, ...) deliberately lacks Drive quota and returns sufficient false. Cell 2 is a separate observation. Recheck both in the live process before any transfer and batch. No acquisition clearance.

The original working notebook checks the parent ID. For optional offline reruns use Stage03B3_Colab_Replay.ipynb, which checks this registration ID. No further rehearsal required for this handoff.

Master review requested under D39 and D45. Require independent access authorization and a durable independently held scope anchor with audit, restart and replacement checks. Then verify the pinned official member index and authenticated selective retrieval before payload access. Production transport and Drive recovery remain outstanding. Start with EMSR235-1-0 and EMSR235-1-1 only after clearance. All 407 development tiles and 6512 windows remain. All 103 sealed test tiles and 1648 planned windows remain untouched. Gate 1 conditional, Gate 2 pending, D17 inconclusive. No Stage 04.
"""
    save(P('00_project_management/stage_reports/FloodShift_Stage_03B3_Colab_Addendum.md'),report.encode())
    sources=prior['source_sha256']|{'04_src/stage03b3/register_colab_v1.py':sha('04_src/stage03b3/register_colab_v1.py')}
    save(root/'checksums.json',encode(files|sources))
    end=now()
    row=dict(schema=1,stage='03B3',run_id=rid,batch_id=rid,parent=parent,scope='offline only',
             device='cpu',cost_usd=0,seed=42,status='PARTIAL',dataset_revision=REV,
             start_utc=start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-start).total_seconds(),
             registry_before=digest(raw),source_sha256=sources,config_sha256=sha(CFG),artifacts=files,
             runtime=trial['environment'],errors=['Live authorization and independent scope anchor pending'])
    save(root/'receipt.json',encode(row))
    verify_files(files|sources)
    with REG.open('ab') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(REG.read_bytes()==raw,'concurrent change')
        f.write(encode(row))
        f.flush()
        os.fsync(f.fileno())
        check(REG.read_bytes()==raw+encode(row),'registry readback')
    print(rid,sha(root/'receipt.json'))
    with nb.with_name('Stage03B3_Colab_Replay.ipynb').open('xb') as f:
        f.write(template)

if __name__=='__main__':
    register()
