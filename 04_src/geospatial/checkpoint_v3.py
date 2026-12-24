"""Run from project root. Local mode replays pinned records, Colab verifies bytes."""
import csv,hashlib,json,os,platform,re,secrets,shutil,sys,time,resource
from pathlib import Path as P
from datetime import datetime,timezone
from collections import Counter,defaultdict
def now(): return datetime.now(timezone.utc)
def sha(p):
    with P(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def read(p): return json.loads(P(p).read_text())
cfg=P('05_configs/stage02_v1.json')
c=read(cfg)
rev=c['revision']
reg=P('06_experiments/experiment_registry.jsonl')
old=P('11_verification/audit_reports/stage01')
prior='20261224T111443Z_e5106bf1b7'
strict='20261224T110419Z_556c7ab121'
mount=P('/content/drive')
live='--colab' in sys.argv
start=now()
rid=start.strftime('%Y%m%dT%H%M%SZ_')+secrets.token_hex(5)
out=old.parent/'stage02'/rid
runtime=dict(python=platform.python_version(),scratch_free=shutil.disk_usage('/content' if live else '/tmp').free,
             persistent_fs_free=shutil.disk_usage('.').free,quota='unverified, Stage 01 user report >=6 GB before sample')
checks={}
def check(key,value,expected):
    checks[key]=dict(observed=value,expected=expected,status='PASS' if value==expected else 'FAIL')
    require(value==expected,key)
def preflight():
    check('root',P.cwd().name,'FloodShift')
    if live:
        check('mounted',os.path.ismount(mount) and P.cwd()==mount/'MyDrive/My_Projects/Repositories/FloodShift',True)
        import torch,numpy,rasterio,pyproj,pandas,geopandas,matplotlib,pytest
        runtime.update({x.__name__:x.__version__ for x in (torch,numpy,rasterio,pyproj,pandas,geopandas,matplotlib,pytest)})
        runtime['GDAL']=rasterio.__gdal_version__
        check('cpu',not torch.cuda.is_available() and not os.getenv('COLAB_TPU_ADDR') and not os.getenv('TPU_NAME') and not shutil.which('nvidia-smi'),True)
    check('audit_space',min(runtime['scratch_free'],runtime['persistent_fs_free'])>100_000_000,True)
    rows=[json.loads(x) for x in reg.read_text().splitlines()]
    ids={x['run_id']:x for x in rows}
    check('unique',len(ids),len(rows))
    check('history',[ids[k]['status'] for k in (strict,'20261224T110743Z_d70b82350c',prior)],['FAILED','PARTIAL','PARTIAL'])
    receipt=old/prior/'receipt.json'
    check('receipt',sha(receipt),'50080899e3d46dc70d21d04da484acf145b3d1d2f296b5cc73c50ca2498551f2')
    for p,h in (read(receipt)['artifacts']|ids[prior]['artifacts']).items(): require(sha(p)==h,'closure')
    evidence=read(old/prior/'evidence.json')
    for p,h in evidence.items():
        if not p.startswith('02_data/sample/'): require(sha(p)==h,'metadata '+p)
    v=read(old/'20261224T105341Z_988969f541/revision.json')
    check('pins',[v['tag'],v['commit'],v['code_sha']],['v1.1',rev,c['code']])
    root=P('02_data/sample')/rev/'geoid-flood'
    require(root.resolve()==P.cwd()/root,'root alias')
    m=read('02_data/manifests/verified_'+strict+'.json')
    paths=set()
    tiles=Counter()
    for x in m:
        p=P(x['local_path'])
        rel=p.relative_to(root)
        require(p.as_posix()==x['local_path'] and '..' not in p.parts and p not in paths,'duplicate or traversal')
        require(x['path']=='sample/geoid-flood/'+str(rel) and x['origin']=='https://huggingface.co/datasets/links-ads/geoid-flood/resolve/'+rev+'/'+x['path'],'origin')
        require(x['local_sha256']==x['publisher_sha256']==evidence[str(p)],'digest')
        if p.suffix=='.tif':
            area,layer,name=rel.parts
            tile=name.split('_')[0]
            require(re.fullmatch('EMSR712-(10|3)',area) and re.fullmatch(area+'-[0-9]+',tile),'scope')
            tiles[tile]+=1
        else: require(str(rel)=='data_tiles_s256_st128_sample.csv','extra')
        require(p.resolve()==P.cwd()/p and p.is_file() and p.stat().st_size==x['observed_bytes']==x['size'],'file '+str(rel))
        paths.add(p)
    check('inventory',[len(paths),sum(x['size'] for x in m),sum(tiles.values()),len(tiles),min(tiles.values()),max(tiles.values())],[518,1281022251,517,47,11,11])
    return paths,evidence
def save(name,obj):
    p=out/name
    with p.open('x') as f: json.dump(obj,f,sort_keys=True,allow_nan=False)
    require(read(p)==obj,'readback '+name)
    return sha(p)
def audit(paths,evidence):
    from test_d10_v2 import controls
    from grid_v2 import compare
    tests=controls()
    save('controls.json',tests)
    check('controls',sum(x['expected']==x['observed'] for x in tests.values()),len(tests))
    rasters=read(old/strict/'rasters.json')
    check('metadata_paths',len(rasters)==517 and {P(x['path']) for x in rasters}=={p for p in paths if p.suffix=='.tif'},True)
    if live:
        previous=old.parent/'stage02/20261224T113531Z_ba0373c8d1/receipt.json'
        check('previous_receipt',sha(previous),'3f23fb1954f79c5cd2a46e846c1b83d67e1320ef06b5083586633baf1c05d4fa')
        require(all(sha(p)==h for p,h in read(previous)['artifacts'].items()),'previous artifact drift')
        import rasterio
        from pyproj import CRS
        for p in sorted(paths): require(sha(p)==evidence[str(p)],'payload '+p.name)
        check('payload',len(paths),518)
        for x in rasters:
            with rasterio.open(x['path']) as ds:
                crs=CRS(ds.crs)
                require(crs.equals(CRS.from_epsg(32632)) and [a.unit_name for a in crs.axis_info]==['metre','metre'],'CRS')
                x.update(shape=list(ds.shape),transform=list(ds.transform),bounds=list(ds.bounds),tags=ds.tags(),crs='EPSG:32632')
    groups=defaultdict(dict)
    for x in rasters:
        tile,layer=P(x['path']).stem.split('_',1)
        groups[tile][layer]=x
    grids=[]
    for tile,layers in groups.items():
        radar=next(v for k,v in layers.items() if k.startswith('s1grd_post'))
        for k,v in layers.items():
            grids.append(dict(tile=tile,layer=k,label=compare(layers['label'],v),radar=compare(radar,v)))
    save('grids.json',grids)
    check('strict_inequalities',Counter(g['layer'] for g in grids if not g['label']['exact']),{'dem':42})
    check('d10',sum(g['label']['d10'] and g['radar']['d10'] for g in grids),517)
    checks['max_m']=max(g['label']['corner_m'] for g in grids)
    counts=Counter()
    disagreements=Counter()
    for x in csv.DictReader((old/strict/'masks.csv').open()):
        n=int(x['pixels'])
        counts[x['label']]+=n
        if (x['label']=='255')==(x['validity']=='1'): disagreements[x['tile']]+=n
    check('raw',counts,{'0':28377652,'1':566258,'2':1214931,'255':19124231})
    check('total',sum(counts.values()),49283072)
    check('discord',disagreements,{'EMSR712-3-21':1,'EMSR712-3-23':16})
    catalog={}
    for line in (old/'20261224T110203Z_ba565f191a/metadata.jsonl').open():
        t=json.loads(line)
        key='-'.join(str(t[k]) for k in ('event_id','tile_id','bbox_id'))
        if key in groups:
            require(key not in catalog,'duplicate tile')
            catalog[key]={k:v for k,v in t.items() if k.startswith(('delineation','event_time','s1_'))}
    check('catalog',len(catalog),47)
    for key,layers in groups.items():
        for k,v in layers.items():
            if k.startswith('s1grd'):
                phase=k.split('_')[1]
                require(v['descriptions']==['VV','VH'] and set(json.loads(v['tags']['SOURCE_PRODUCTS']))==set(catalog[key]['s1_'+phase+'_products']),'products')
    save('acquisitions.json',catalog)
    print(Counter((v['delineation_time_pre'],v['delineation_time_post']) for v in catalog.values()))
    if live and '--pixels' in sys.argv:
        from radar_v1 import inspect
        inspect(groups,out,check)
    print('Checks passed:',sum(isinstance(v,dict) and v.get('status')=='PASS' for v in checks.values()))
if __name__=='__main__':
    sys.path[:0]=['04_src/geospatial','tests/scientific','04_src/data']
    baseline=sha(reg)
    paths,evidence=preflight()
    print(runtime,flush=True)
    if '--read-only' in sys.argv: sys.exit(0)
    out.mkdir(parents=True)
    errors=[]
    try:
        audit(paths,evidence)
    except Exception as exc:
        errors.append(type(exc).__name__+' '+str(exc)[:160] if isinstance(exc,ValueError) else type(exc).__name__)
        raise
    finally:
        runtime.update(cpu_seconds=time.process_time(),peak_rss_native=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        files={str(p):sha(p) for p in out.iterdir() if p.is_file()}
        source={p:sha(p) for p in ['04_src/geospatial/checkpoint_v3.py','04_src/geospatial/radar_v1.py','04_src/data/fixtures_v1.py','04_src/geospatial/grid_v2.py','tests/scientific/test_d10_v2.py']}
        end=now()
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,scope='EMSR712 live radar, terrain and label audit' if live and '--pixels' in sys.argv else 'Colab integrity and grids' if live else 'local Stage 01 record replay',platform=platform.system(),device='cpu',runtime=runtime,start_utc=start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-start).total_seconds(),dataset_revision=rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(cfg),status='FAILED' if errors else 'PARTIAL',errors=errors,artifacts=files)
        h=save('receipt.json',dict(row,checks=checks,source=source,seed=42,split='N/A',parent="20261224T113531Z_ba0373c8d1",stage01=prior))
        files[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'concurrent writer')
        with reg.open('a') as f: f.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,h)
