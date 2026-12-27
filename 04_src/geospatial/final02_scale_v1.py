"""D24. Continue the verified pilot only. All scratch files are private CPU runtime files."""
import csv,json,hashlib,platform,resource,shutil,tempfile,time,sys
from pathlib import Path as P
import final02_v1 as f
from final02_v1 import cp,sha,read,save,require,check,rid,out,reg,C,now
pilot='20261227T082049Z_7b7915b9e6'
pin='3ec7905667e0a1274751855798f5078b684551ed5fa7f1c31303286ff3573493'
audit=out.parent/pilot
storage=f.dest
prior=storage.parent/pilot
manifest=f.manifest.with_name('windows_'+rid+'.json')
links=out.parent/'20261226T133227Z_f8f37c7d49/tile_links.csv'
lock=P('05_configs/final02_scale_lock_v1.json')
scope='D24 remaining 45, integrated 47, engineering only'
def guard():
    paths,arch=f.guard()
    row=json.loads(reg.read_text().splitlines()[-1])
    p=audit/'receipt.json'
    require(row['run_id']==pilot and row['artifacts'][str(p)]==sha(p)==pin,'review registry before another attempt')
    doc=read(p)
    require(doc['source']==f.source and doc['parent_sha256']==f.pin,'pilot sources')
    require(doc['status']==row['status']=='PASS' and not doc['errors'] and all(x['status']=='PASS' for x in doc['checks'].values()),'pilot')
    require(row['artifacts']==doc['artifacts']|{str(p):pin},'pilot index')
    for k,h in row['artifacts'].items():require(sha(k)==h,'pilot drift '+k)
    check('pilot_artifacts',len(row['artifacts']),25)
    hist=read(audit/'loaders.json')
    for k in C['variants']:
        a=hist['first'][k]
        require(a==hist['second'][k] and a['sizes']==[7]*4+[4] and len(set(a['ids']))==32 and
                a['inputs']==hist['absent'][k]['inputs']==hist['permuted'][k]['inputs'],'pilot loaders')
    for k,h in read(lock).items():require(sha(k)==h,'scale drift')
    f.source.update(read(lock));f.source[str(lock)]=sha(lock)
    require(cp.runtime['scratch_free']>=8_000_000_000 and cp.runtime['persistent_fs_free']>=4_500_000_000,'space')
    return paths,arch

def totals(inputs,targets):
    for k,n in dict(zeros=72382,nonfinite=2,radar_lost=72193,border=192324,common=49018846).items():
        check(k,sum(a[k] for a in inputs.values()),n)
    check('additional_border',sum(a['before']-a['common'] for a in inputs.values()),192033)
    check('conflicts',sum(a['conflicts'] for a in targets.values()),17)
    summary={}
    for area in ('EMSR712-10','EMSR712-3','all'):
        rows=[a['counts'] for t,a in targets.items() if area=='all' or t.startswith(area+'-')]
        summary[area]={k:[sum(r[k][i] for r in rows) for i in range(3)] for k in rows[0]}
    allrows=summary['all']
    check('cells',allrows['input_with_slope'][0],49283072)
    check('eligible',allrows['eligible_common'][:2],[30158841,30104510])
    check('paired',allrows['eligible_with_slope'][1],29993531)
    check('classes',[allrows[str(k)+'_with_slope'][1] for k in range(3)],[28257670,536957,1198904])
    check('flood_losses',[summary['EMSR712-'+a]['2_with_slope'][2] for a in ('10','3')],[11500,4527])
    return summary

def copy_once(src,dst):
    with src.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b)
    require(sha(src)==sha(dst),'copy drift '+dst.name)

def process(group,work):
    import numpy as np,torch,rasterio as rio,scipy
    from affine import Affine
    from unittest.mock import patch
    from final02_data_v1 import records,validate,cut
    torch.set_num_threads(1);torch.manual_seed(42)
    cp.runtime['scipy']=scipy.__version__
    f.dest=work/'staged';f.dest.mkdir();storage.mkdir()
    inputs=read(audit/'inputs.json')
    old=set(inputs)
    tiles=sorted(group,key=lambda t:(0 if t.startswith('EMSR712-10-') else 1,int(t.split('-')[-1])))
    new=[t for t in tiles if t not in old]
    check('new_tiles',len(new),45)
    geo={r['tile']:r for r in csv.DictReader(links.open())}
    grids={};rows=[];history={}
    for i,t in enumerate(tiles,1):
        src={k.split('_20')[0]:{a:b for a,b in v.items() if a!='vs_label'} for k,v in group[t].items() if k.startswith('s1grd_') or k=='dem'}
        require(set(src)=={'s1grd_pre','s1grd_post','dem'},'predictors')
        tr=Affine(*src['s1grd_post']['transform'][:6]);grids[t]=tr
        stage=f.dest/t
        if t in old:
            require(inputs[t]['sources']==src,'pilot source metadata')
            stage.mkdir()
            for key in ('x.npy','power.npy','flags.npy'):copy_once(prior/t/key,stage/key)
        else:
            inputs[t]=f.prepare(t,src,tr)
            (storage/t).mkdir()
            for p in stage.iterdir():copy_once(p,storage/t/p.name)
        windows=records(t,tr)
        f.reference(t,src,tr,windows,work)
        m=np.load(stage/'flags.npy',mmap_mode='r')
        inputs[t]['acquisition_links']=geo[t]
        for r in windows:
            r.update(units=C['units'],channels=C['channels'],flags=C['input_flags'],support_counts=cut(m,r)[:7].sum((1,2)).tolist(),
                     input_hashes=inputs[t]['hashes'],source_hashes={k:v['sha256'] for k,v in src.items()},
                     config_sha256=sha(f.cfg),source_lock=sha(lock),parent=pilot,stack_dir=str((prior if t in old else storage)/t))
        rows.extend(windows)
        if i%5==0 or i==47:print('Independent input checks',i,'of 47',flush=True)
    check('windows',len(rows),752)
    frozen=save('inputs.json',inputs)
    f.write_json(manifest,rows)
    rows=read(manifest)
    validate(rows,[r for t,tr in grids.items() for r in records(t,tr)])
    require(not list(f.dest.glob('*/target.npy')),'target isolation')
    with patch.object(rio,'open',side_effect=RuntimeError('source access denied')):
        f.loaders(rows,grids,work,'absent',history)
    require(sha(out/'inputs.json')==frozen,'freeze')
    targets=read(audit/'target_checks.json')
    for t in tiles:
        stage=f.dest/t
        if t in old:
            copy_once(prior/t/'target.npy',stage/'target.npy')
            continue
        arrays=[]
        for key in ('label','validity'):
            item=group[t][key]
            require(sha(item['path'])==item['sha256'],'target drift')
            with rio.open(item['path']) as ds:
                a=ds.read(1)
                require(a.dtype==np.uint8,'codes')
                for r in records(t,grids[t]):f.same(cut(a,r),ds.read(1,window=rio.windows.Window(r['col'],r['row'],256,256)))
                arrays.append(a)
        targets[t]=f.coverage(t,*arrays,np.load(stage/'flags.npy',mmap_mode='r'))
        targets[t]['hash']=f.npy(stage/'target.npy',np.stack(arrays))
        copy_once(stage/'target.npy',storage/t/'target.npy')
    save('target_checks.json',targets)
    save('coverage.json',totals(inputs,targets))
    print('All required coverage totals match',flush=True)
    for mode in ('first','second','permuted'):f.loaders(rows,grids,work,mode,history)
    for k,a in read(audit/'loaders.json')['first'].items():
        b=history['first'][k]
        require([b['complete'][b['ids'].index(key)] for key in a['ids']]==a['complete'],'pilot windows changed')
    save('loaders.json',history)
    report=read(audit/'roundtrip.json')
    for i,t in enumerate(new,1):
        report[t]=f.reconstruction(t,grids[t],[r for r in rows if r['tile']==t],work)
        for p in (f.dest/t).glob('*_rt.tif'):copy_once(p,storage/t/p.name)
        if i%5==0:print('New round trips',i,'of 45',flush=True)
    check('real_tiles',len(report),47)
    check('synthetic_windows',sum(x['overlap_windows'] for x in report.values()),2303)
    save('roundtrip.json',report)
    cp.runtime['scratch_payload_bytes']=sum(p.stat().st_size for p in work.rglob('*') if p.is_file())
    for t in tiles:
        for k,h in (inputs[t]['hashes']|{'target':targets[t]['hash']}).items():
            require(sha(f.dest/t/(k+'.npy'))==h,'staging mutation')
            require(sha((prior if t in old else storage)/t/(k+'.npy'))==h,'persistent mutation')
        for k,h in report[t]['hashes'].items():require(sha((prior if t in old else storage)/t/(k+'_rt.tif'))==h,'raster mutation')

def launch():
    require(cp.live and P.cwd()==cp.mount/'MyDrive/My_Projects/Repositories/FloodShift' and cp.os.path.ismount(cp.mount),'mounted Colab only')
    baseline=sha(reg)
    paths,arch=guard()
    print('Pilot receipt and 25 artifacts PASS. CPU only.',rid,flush=True)
    errors=[]
    out.mkdir()
    try:
        save('protocol.json',dict(config=C,source=f.source,scope=scope,parent=pilot,parent_sha256=pin,
            order='area 10 then 3, numeric suffix, row, column',prior_retry='User reported Cell 11 duplicate attempt rejected at pre-write registry guard. No new registry row.'))
        group=f.verify(paths,arch)
        with tempfile.TemporaryDirectory(dir='/content') as tmp:process(group,P(tmp))
        require(all(sha(p)==h for p,h in f.source.items()),'source drift')
        require(sha(audit/'receipt.json')==pin,'pilot changed')
    except BaseException as exc:
        errors.append(type(exc).__name__+(' '+str(exc)[:140] if isinstance(exc,ValueError) and '/' not in str(exc) else ''))
        raise
    finally:
        files=[p for folder in (out,storage) for p in folder.rglob('*') if p.is_file()]
        if manifest.exists():files.append(manifest)
        artifacts={str(p):sha(p) for p in files}
        end=now()
        cp.runtime.update(cpu_seconds=time.process_time(),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            output_bytes=sum(p.stat().st_size for p in files),storage_payload_bytes=sum(p.stat().st_size for p in files if storage in p.parents))
        if P('/proc/self/io').exists():
            cp.runtime['process_io']={k:int(v) for k,v in (line.split(':') for line in P('/proc/self/io').read_text().splitlines())}
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,parent=pilot,scope=scope,device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(f.source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(f.cfg),status='FAILED' if errors else 'PASS',errors=errors,artifacts=artifacts,seed=42,split='N/A')
        h=save('receipt.json',dict(row,source=f.source,checks=cp.checks,parent_sha256=pin,physical='INCONCLUSIVE',release=False))
        artifacts[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'registry changed')
        with reg.open('a') as stream:stream.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,row['status'],h,flush=True)
if __name__=='__main__':launch()
