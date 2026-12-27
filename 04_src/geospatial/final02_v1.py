"""Two-tile pilot only. Invoke once from a mounted Colab CPU runtime."""
import sys,os,json,csv,hashlib,time,resource,platform,shutil,tempfile,itertools
from pathlib import Path as P
from collections import Counter,defaultdict
sys.path[:0]=['04_src/geospatial','04_src/data','tests/scientific','tests/integration']
import checkpoint_v3 as cp
from checkpoint_v3 import require,sha,read,check,save,reg,rid,out,now
parent='20261226T135315Z_9e77f5a862'
pin='f77aff0dc761db84032f7530c1223048a1ac608e79ef6005bd2f607bf1f2e2b4'
root=out.parent
cfg=P('05_configs/final02_v1.json')
C=read(cfg)
lock=P('05_configs/final02_lock_v1.json')
dest=P('02_data/processed/stage02')/rid
manifest=P('02_data/manifests')/('pilot_'+rid+'.json')
C9=root/'20261226T134211Z_7b7b476922'
C10=root/'20261226T134914Z_4a8c668dee'
source={}
def guard():
    for p,h in read(lock).items():require(sha(p)==h,'frozen file drift '+p)
    source.update(read(lock));source[str(lock)]=sha(lock)
    d=root/parent
    require(sha(d/'receipt.json')==pin,'parent digest')
    doc=read(d/'receipt.json')
    rows={r['run_id']:r for r in map(json.loads,reg.read_text().splitlines())}
    require(rows[parent]['artifacts'][str(d/'receipt.json')]==pin,'parent registry')
    for p,h in doc['artifacts'].items():require(sha(p)==h,'parent artifact')
    evidence=read(d/'evidence.json')
    for k in doc['parents']+[parent]:
        for p,h in rows[k]['artifacts'].items():
            require(evidence.get(p,h)==h,'lineage')
            evidence[p]=h
    check('lineage',len(evidence),61)
    for p,h in (evidence|doc['source']).items():require(sha(p)==h,'history '+p)
    paths,arch=cp.preflight()
    name='02_data/manifests/verified_'+cp.strict+'.json'
    check('manifest',sha(name),arch[name])
    require(os.access(reg,os.W_OK) and all(os.access(p,os.W_OK) for p in (root,dest.parent,manifest.parent)),'permissions')
    require(cp.runtime['scratch_free']>=C['scratch_min_bytes'] and cp.runtime['persistent_fs_free']>=C['pilot_filesystem_min_bytes'],'headroom')
    return paths,arch

def verify(paths,arch):
    import rasterio as rio
    from grid_v2 import compare
    from pyproj import CRS
    groups=defaultdict(dict);nbytes=0
    for i,p in enumerate(sorted(paths),1):
        require(sha(p)==arch[str(p)],'digest '+p.name)
        nbytes+=p.stat().st_size
        if i%100==0:print('Verified',i,'files',flush=True)
        if p.suffix!='.tif':continue
        t,k=p.stem.split('_',1)
        with rio.open(p) as ds:
            crs=CRS(ds.crs)
            require(crs.equals(CRS.from_epsg(32632)) and all(ax.unit_name=='metre' for ax in crs.axis_info),'CRS')
            groups[t][k]=dict(path=str(p),sha256=arch[str(p)],shape=list(ds.shape),transform=list(ds.transform),
                crs='EPSG:32632',bounds=list(ds.bounds),tags=ds.tags(),units=list(ds.units),bands=list(ds.descriptions))
    check('bytes',nbytes,1281022251)
    cp.runtime['stream_bytes']=nbytes
    flags=Counter();passed=0
    for t,group in groups.items():
        event,=[x for k,x in group.items() if k.startswith('s1grd_post')]
        for k,x in group.items():
            x['vs_label']=compare(group['label'],x);x['vs_event']=compare(event,x)
            if not x['vs_label']['exact']:flags[k]+=1
            passed+=int(x['vs_label']['d10'] and x['vs_event']['d10'])
    save('headers.json',groups)
    check('D10',passed,517);check('strict',dict(flags),{'dem':42})
    return groups

def write_json(p,data):
    with p.open('x') as f:json.dump(data,f,allow_nan=False)
    require(read(p)==data,'JSON readback')
    return sha(p)

def same(a,b):
    import numpy as np
    require(a.shape==b.shape and a.dtype==b.dtype and np.array_equal(a,b,equal_nan=True),'lossless values or dtype')

def npy(p,x):
    import numpy as np
    with p.open('xb') as f:np.save(f,x,allow_pickle=False)
    same(np.load(p,allow_pickle=False),x)
    return sha(p)

def prepare(t,src,tr):
    import numpy as np,rasterio as rio
    from terrain_math_v1 import derivative
    from support_v1 import scenarios,hashes
    from final02_data_v1 import feature
    def fetch(k):
        with rio.open(src[k]['path']) as ds:
            if k!='dem':require(ds.descriptions==('VV','VH'),'band order')
            else:require(ds.units[0] in (None,'','metre','meter','m','metres','meters') and ds.scales[0]==1 and ds.offsets[0]==0,'metres')
            return ds.read(),ds.read_masks()>0,ds.transform
    a,u,_=fetch('s1grd_pre');b,v,_=fetch('s1grd_post');z,m,dt=fetch('dem')
    raw=np.concatenate((a,b));native=np.concatenate((u,v,m))
    db,ok=feature(raw,native[:4])
    d=m[0]&np.isfinite(z[0])
    height=np.where(d,z[0],np.nan).astype('float64')
    _,_,s=derivative(height,dt.a,-dt.e)
    gy,gx=np.gradient(height,-dt.e,dt.a)
    ref=np.rad2deg(np.arctan(np.sqrt(gx*gx+gy*gy)))
    good=np.zeros_like(d);good[1:-1,1:-1]=np.lib.stride_tricks.sliding_window_view(d,(3,3)).all((-2,-1))
    same(np.isfinite(s),good)
    check(t+'_interior',int(good.sum()),1044484)
    err=float(abs(s[good]-ref[good]).max())
    check(t+'_slope_ok',bool(err<=1e-6 and (s[good]>=0).all() and (s[good]<90).all()),True)
    x=np.concatenate((db,height[None],s[None])).astype('float32')
    supported=np.concatenate((ok,d[None],good[None]))
    common=supported.all(0)
    flags=np.concatenate((supported,common[None],native,raw==0,~np.isfinite(raw),raw>=15928))
    def bits(arr):return np.sum(arr.astype('uint8')<<np.arange(4,dtype='uint8')[:,None,None],axis=0,dtype='uint8')
    masks=scenarios(bits(~ok),bits(~native[:4]),bits((raw==0)&native[:4]),d)
    h=hashes(t,masks)
    require(h==read(C9/'input_hashes.json')[t],'18 scenarios')
    h2=hashes(t,dict(common=masks['common'],slope_only=good,with_slope=common))
    require(h2==read(C10/'support_hashes.json')[t],'D18 hashes')
    same(common,masks['common']&good)
    same(np.isfinite(x),supported)
    require(np.isnan(x[~supported]).all(),'unsupported fill')
    path=dest/t;path.mkdir()
    digests={name:npy(path/(name+'.npy'),value) for name,value in [('x',x),('flags',flags),('power',raw)]}
    return dict(tile=t,hashes=digests,scenario_hashes=h,paired_hashes=h2,max_slope_error=err,zeros=int(((raw==0)&native[:4]).sum()),
        nonfinite=int((~np.isfinite(raw)).sum()),radar_lost=int((~ok.all(0)).sum()),border=int((~good).sum()),
        common=int(common.sum()),before=int(masks['common'].sum()),grid=list(tr),sources=src,geometry=C['geometry'])

def coverage(t,y,v,flags):
    import numpy as np
    from final02_data_v1 import targets
    valid,score=targets(y,v,flags[6])
    groups={'input':np.ones_like(valid),'eligible':valid,**{str(i):valid&(y==i) for i in range(3)}}
    old=list(csv.DictReader((C10/'post_slope.csv').open()))
    output={}
    for k,mask in [('common',flags[:5].all(0)),('slope_only',flags[5]),('with_slope',flags[6])]:
        for key,domain in groups.items():
            r,=[r for r in old if r['tile']==t and r['group']==key and r['scenario']==k]
            n=int(domain.sum());kept=int((domain&mask).sum())
            require([n,kept,n-kept]==[int(r[j]) for j in ('n','retained','lost')],'coverage '+t+' '+key)
            output[key+'_'+k]=[n,kept,n-kept]
    conflict=int(((y==255)&(v==1)).sum())
    check(t+'_conflict',conflict,{'EMSR712-3-21':1,'EMSR712-3-23':16}.get(t,0))
    return dict(counts=output,conflicts=conflict,raw={str(i):int((y==i).sum()) for i in (0,1,2,255)})

def reference(t,src,tr,rows,work):
    """Read independent native windows, including only in-tile DSM context."""
    import numpy as np,rasterio as rio
    from rasterio.windows import Window,transform
    from contextlib import ExitStack
    from scipy.ndimage import minimum_filter
    expected=np.empty((6,1024,1024),'float32')
    masks=np.empty((24,1024,1024),bool)
    original=np.load(dest/t/'power.npy',mmap_mode='r')
    with ExitStack() as ctx:
        ds=[ctx.enter_context(rio.open(src[k]['path'])) for k in ('s1grd_pre','s1grd_post','dem')]
        for r in rows:
            i,j=r['row'],r['col']; w=Window(j,i,256,256)
            require(r['affine']==list(transform(w,tr))[:6],'window transform')
            sl=np.s_[:,i:i+256,j:j+256]
            raw=np.vstack([p.read(window=w) for p in ds[:2]])
            same(raw,original[sl])
            native=np.vstack([p.read_masks(window=w)>0 for p in ds])
            ok=native[:4]&(raw>0)&np.isfinite(raw)
            power=np.full(raw.shape,np.nan)
            power[ok]=np.log10(raw[ok].astype('float64'))*10.
            top,left=max(0,i-1),max(0,j-1)
            extended=Window(left,top,min(j+257,1024)-left,min(i+257,1024)-top)
            z=ds[2].read(1,window=extended,masked=True).astype('float64').filled(np.nan)
            dy,dx=np.gradient(z,-ds[2].transform.e,ds[2].transform.a)
            slope=np.degrees(np.arctan(np.hypot(dx,dy)))
            slope[~minimum_filter(np.isfinite(z),size=3,mode='constant',cval=0)]=np.nan
            sub=np.s_[i-top:i-top+256,j-left:j-left+256]
            feat=np.vstack((power,z[sub][None],slope[sub][None])).astype('float32')
            expected[sl]=feat
            sup=np.isfinite(feat)
            masks[sl]=np.vstack((sup,np.all(sup,axis=0)[None],native,raw==0,~np.isfinite(raw),raw>=15928))
    same(expected,np.load(dest/t/'x.npy',mmap_mode='r'))
    same(masks,np.load(dest/t/'flags.npy',mmap_mode='r'))
    npy(work/(t+'_x.npy'),expected);npy(work/(t+'_flags.npy'),masks)

def digest(batch,i,keys):
    h=hashlib.sha256()
    for k in keys:
        val=batch[k][i]
        h.update(k.encode())
        h.update(val.encode() if isinstance(val,str) else val.numpy().tobytes())
    return h.hexdigest()

def loaders(rows,grids,work,mode,history):
    import numpy as np,torch
    from final02_data_v1 import InputWindows,ScoredWindows,cut
    from functools import lru_cache
    @lru_cache(maxsize=2)
    def reader(t):
        return tuple(np.load(dest/t/(name+'.npy'),mmap_mode='r') for name in ('x','flags'))
    @lru_cache(maxsize=2)
    def independent(t):
        return tuple(np.load(work/(t+'_'+name+'.npy'),mmap_mode='r') for name in ('x','flags'))
    @lru_cache(maxsize=2)
    def target(t):
        require(mode!='absent','target read denied')
        a=np.load(dest/t/'target.npy')
        if mode=='permuted':
            idx=np.random.default_rng(42).permutation(1024**2)
            a=a.reshape(2,-1)[:,idx].reshape(a.shape)
        return a
    keys=('id','x','support','paired','affine','crs')
    for name,ids in C['variants'].items():
        data=InputWindows(rows,grids,reader,ids)
        if mode!='absent':data=ScoredWindows(data,target)
        stream=torch.utils.data.DataLoader(data,batch_size=7,drop_last=False,shuffle=False,num_workers=0)
        seen=[];sizes=[];dig=[];full=[]
        for b in stream:
            size=len(b['id']);sizes.append(size)
            require(b['x'].shape==(size,len(ids),256,256) and b['x'].dtype==torch.float32 and b['x'].device.type=='cpu','X')
            require(b['support'].dtype==b['paired'].dtype==torch.bool,'input masks')
            if mode=='absent':require(set(b)==set(keys),'target leakage')
            else:require(b['y'].dtype==torch.long and all(b[k].dtype==torch.bool for k in ('validity','eligible','score')),'target dtype')
            for i,key in enumerate(b['id']):
                r=rows[len(seen)];seen.append(key)
                require(key==r['id'] and b['crs'][i]==r['crs'] and b['affine'][i].tolist()==r['affine'],'identity')
                t=r['tile'];x,m=independent(t)
                same(b['x'][i].numpy(),cut(x,r)[ids])
                same(b['support'][i].numpy(),cut(m,r)[ids])
                same(b['paired'][i].numpy(),cut(m[6],r))
                if mode!='absent':
                    y,v=cut(target(t),r);elig=(v==1)&np.isin(y,[0,1,2])
                    for k,want in [('y',y.astype('int64')),('validity',v.astype(bool)),('eligible',elig),('score',elig&cut(m[6],r))]:
                        same(b[k][i].numpy(),want)
                dig.append(digest(b,i,keys));full.append(digest(b,i,sorted(b)))
        require(sizes==[7]*(len(rows)//7)+([len(rows)%7] if len(rows)%7 else []) and seen==[r['id'] for r in rows],'ordered batches')
        rec=dict(ids=seen,sizes=sizes,inputs=dig,complete=full)
        if mode!='absent':require(dig==history['absent'][name]['inputs'],'target-dependent inputs')
        if mode=='second':require(rec==history['first'][name],'nondeterministic loader')
        history.setdefault(mode,{})[name]=rec
    print('Loader checks',mode,len(rows),'windows, final batch',sizes[-1],flush=True)

def reconstruction(t,tr,rows,work):
    import numpy as np,rasterio as rio
    from affine import Affine
    from rasterio.windows import Window
    from final02_data_v1 import cut
    x,m,y=[np.load(dest/t/(k+'.npy'),mmap_mode='r') for k in ('x','flags','target')]
    target=np.vstack([y,((y[0]!=255)&(y[1]==1))[None]])
    target=np.vstack([target,(target[2].astype(bool)&m[6])[None]])
    coverage=np.zeros((1024,1024),'uint8')
    for r in rows:
        i,j=r['row'],r['col']
        coverage[i:i+256,j:j+256]+=1
        wtr=Affine(*r['affine'])
        for u,v in [(0,0),(256,0),(0,256),(256,256),(.5,.5),(255.5,255.5)]:
            require(np.allclose(wtr*(u,v),tr*(j+u,i+v),rtol=0,atol=1e-6),'coordinates')
    require(np.all(coverage==1),'multiplicity')
    det=abs(tr.a*tr.e-tr.b*tr.d)
    area=sum(int(cut(target[3],r).sum()) for r in rows)*det
    require(area==int(target[3].sum())*det,'area')
    yy,xx=np.indices(coverage.shape)
    score=((xx+2*yy)/3069).astype('float32')
    count=np.zeros_like(coverage)
    acc=np.zeros_like(score,dtype='float64')
    for i,j in itertools.product(range(0,769,128),repeat=2):
        sl=np.s_[i:i+256,j:j+256]
        acc[sl]+=score[sl];count[sl]+=1
    v=np.r_[np.ones(128),np.full(768,2),np.ones(128)]
    require(np.array_equal(count,np.outer(v,v)) and count.sum()==49*256**2,'overlap')
    mean=acc/count
    require(np.allclose(mean,score,rtol=0,atol=1e-6),'synthetic')
    info={}
    for key,a in [('features',x),('flags',m.astype('uint8')),('reference',target),('synthetic',mean[None].astype('float32'))]:
        p=dest/t/(key+'_rt.tif')
        with rio.open(p,'w',driver='GTiff',width=1024,height=1024,count=len(a),dtype=a.dtype,crs='EPSG:32632',transform=tr,
                      tiled=True,blockxsize=256,blockysize=256,compress='deflate',nodata=np.nan if key=='features' else None) as ds:
            ds.update_tags(tile=t,kind=key,run_id=rid,rights=C['rights'])
            for r in rows:
                ds.write(cut(a,r),window=Window(r['col'],r['row'],256,256))
        with rio.open(p) as ds:
            require(ds.crs.to_epsg()==32632 and ds.transform==tr and ds.shape==(1024,1024) and ds.tags()['tile']==t,'georeference')
            same(ds.read(),a)
            if key=='features':same(ds.read_masks()>0,m[:6])
        info[key]=sha(p)
    return dict(hashes=info,scoring_tile_area_m2=area,pixel_area_m2=det,overlap_windows=49,synthetic_error=float(abs(mean-score).max()))

def pilot(group,tiles):
    import numpy as np,torch,rasterio as rio,scipy
    from affine import Affine
    from test_d18_v1 import controls
    from test_final02_v1 import controls as fixture_tests
    from final02_data_v1 import records,validate,cut
    torch.set_num_threads(1);torch.manual_seed(42)
    cp.runtime['scipy']=scipy.__version__
    tests=controls();cases=fixture_tests()
    save('controls.json',dict(terrain=tests,fixtures=cases))
    check('terrain_controls',sum(tests.values()),14)
    check('fixture_controls',sum(cases.values()),11)
    dest.mkdir(parents=True)
    grids={};inputs={};rows=[];targets={};history={}
    with tempfile.TemporaryDirectory(dir='/content') as tmp:
        work=P(tmp)
        for t in tiles:
            src={k.split('_20')[0]:v for k,v in group[t].items() if k.startswith('s1grd_') or k=='dem'}
            require(set(src)=={'s1grd_pre','s1grd_post','dem'},'predictors')
            # D10 label comparison belongs to the audit only.
            src={k:{field:v for field,v in x.items() if field!='vs_label'} for k,x in src.items()}
            tr=Affine(*src['s1grd_post']['transform'][:6]);grids[t]=tr
            inputs[t]=prepare(t,src,tr)
            windows=records(t,tr)
            reference(t,src,tr,windows,work)
            m=np.load(dest/t/'flags.npy',mmap_mode='r')
            for r in windows:
                win=cut(m,r)
                r.update(units=C['units'],channels=C['channels'],flags=C['input_flags'],support_counts=win[:7].sum((1,2)).tolist(),
                         input_hashes=inputs[t]['hashes'],source_hashes={k:v['sha256'] for k,v in src.items()},
                         config_sha256=sha(cfg),source_lock=sha(lock),parent=parent)
            rows.extend(windows)
            print(t,'independent source windows PASS',flush=True)
        check('pilot_windows',len(rows),32)
        freeze=save('inputs.json',inputs)
        write_json(manifest,rows)
        rows=read(manifest)
        validate(rows,[r for t,tr in grids.items() for r in records(t,tr)])
        cp.runtime['scratch_files_bytes']=sum(p.stat().st_size for p in work.iterdir())
        require(not any((dest/t/'target.npy').exists() for t in tiles),'target isolation')
        from unittest.mock import patch
        def denied(*args,**kwargs):raise RuntimeError('target access denied')
        with patch.object(rio,'open',denied):
            loaders(rows,grids,work,'absent',history)
        require(sha(out/'inputs.json')==freeze,'input drift')
        for t in tiles:
            src=group[t]
            arrays=[]
            for name in ('label','validity'):
                p=src[name]['path']
                require(sha(p)==src[name]['sha256'],'target source drift')
                with rio.open(p) as ds:
                    a=ds.read(1)
                    require(a.dtype==np.uint8,'source codes dtype')
                    for r in rows:
                        if r['tile']==t:same(cut(a,r),ds.read(1,window=rio.windows.Window(r['col'],r['row'],256,256)))
                    arrays.append(a)
            flags=np.load(dest/t/'flags.npy',mmap_mode='r')
            targets[t]=coverage(t,*arrays,flags)
            targets[t]['hash']=npy(dest/t/'target.npy',np.stack(arrays))
        save('target_checks.json',targets)
        for mode in ('first','second','permuted'):loaders(rows,grids,work,mode,history)
        save('loaders.json',history)
        report={}
        for t,tr in grids.items():
            report[t]=reconstruction(t,tr,[r for r in rows if r['tile']==t],work)
            for k,h in inputs[t]['hashes'].items():require(sha(dest/t/(k+'.npy'))==h,'input mutation')
            require(sha(dest/t/'target.npy')==targets[t]['hash'],'target mutation')
            print(t,'round trips PASS',flush=True)
        save('roundtrip.json',report)
        check('real_tiles',len(report),2)
        check('synthetic_windows',sum(x['overlap_windows'] for x in report.values()),98)
    print('Pilot complete. No scaling.',flush=True)

def launch():
    require(cp.live and P.cwd()==cp.mount/'MyDrive/My_Projects/Repositories/FloodShift' and os.path.ismount(cp.mount),'real Drive mount required')
    baseline=sha(reg)
    # Read-only verification precedes the first evidence write.
    paths,arch=guard()
    before=list(map(json.loads,reg.read_text().splitlines()))
    require(before[-1]['run_id']==parent,'review registry before another attempt')
    tiles=[min({p.name.split('_')[0] for p in paths if p.name.startswith('EMSR712-'+area+'-')},key=lambda s:int(s.split('-')[-1])) for area in ('10','3')]
    check('selection',tiles,['EMSR712-10-0','EMSR712-3-9'])
    print('Read-only CPU, lineage and inventory PASS',tiles,flush=True)
    errors=[]
    out.mkdir(parents=True)
    try:
        save('protocol.json',dict(config=C,source=source,tiles=tiles,utc=now().isoformat(),parent=parent,scope='two-tile pilot only'))
        group=verify(paths,arch)
        print('518 hashes, 517 D10 headers, 42 strict DEM differences confirmed',flush=True)
        pilot(group,tiles)
        require(all(sha(p)==h for p,h in source.items()),'source changed')
    except BaseException as exc:
        errors.append(type(exc).__name__+(' '+str(exc)[:140] if isinstance(exc,ValueError) and '/' not in str(exc) else ''))
        raise
    finally:
        paths=[p for folder in (out,dest) for p in folder.rglob('*') if p.is_file()]
        if manifest.exists():paths.append(manifest)
        artifacts={str(p):sha(p) for p in paths}
        end=now()
        cp.runtime.update(cpu_seconds=time.process_time(),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            output_bytes=sum(p.stat().st_size for p in paths),storage_payload_bytes=sum(p.stat().st_size for p in paths if dest in p.parents))
        if P('/proc/self/io').exists():
            cp.runtime['process_io']={k:int(v) for k,v in (line.split(':') for line in P('/proc/self/io').read_text().splitlines())}
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,parent=parent,scope='D24 two-tile pilot only',device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(cfg),status='FAILED' if errors else 'PASS',errors=errors,artifacts=artifacts,seed=42,split='N/A')
        h=save('receipt.json',dict(row,source=source,checks=cp.checks,parent_sha256=pin,physical='INCONCLUSIVE',release=False))
        artifacts[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'registry changed')
        with reg.open('a') as f:f.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,row['status'],h,flush=True)
if __name__=='__main__':launch()
