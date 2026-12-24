"""CPU-only synthetic GeoTIFF round trips. No real image reads."""
import sys,json,hashlib,platform,resource,time,shutil
from pathlib import Path as P
sys.path[:0]=['04_src/geospatial','04_src/data']
import checkpoint_v3 as cp
from checkpoint_v3 import check,require,read,sha,reg,out,rid,save
parents={'20261224T114441Z_f3f2be25da':'6e0f749f412612411025b251f2a3afab2f9d578f36452d23fa69a80ba858ea7b',
         '20261224T114221Z_5e26f60e0f':'c3dc2509394b00219af92031f409247685e82a7298548e8ef954cccdea621fd4'}
dest=P('02_data/processed/stage02')/rid
def audit():
    import numpy as np
    import rasterio as rio
    from rasterio.transform import from_origin
    from rasterio.windows import Window,transform
    from fixtures_v1 import windows,rebuild,eligibility
    import torch
    cp.runtime.update(numpy=np.__version__,rasterio=rio.__version__,GDAL=rio.__gdal_version__,torch=torch.__version__)
    check('cpu',not torch.cuda.is_available() and not cp.os.getenv('COLAB_TPU_ADDR') and not cp.os.getenv('TPU_NAME') and not shutil.which('nvidia-smi'),True)
    check('space',min(shutil.disk_usage('/content').free,shutil.disk_usage('.').free)>200000000,True)
    rows=list(map(json.loads,reg.read_text().splitlines()))
    for k,h in parents.items():
        p=out.parent/k/'receipt.json'
        check(k,[x['artifacts'].get(str(p)) for x in rows if x['run_id']==k],[h])
        check('hash_'+k,sha(p),h)
    dest.mkdir(parents=True)
    tr=from_origin(500000,5500000,10,10)
    crs=rio.crs.CRS.from_epsg(32632)
    y,x=np.indices((1024,1024),dtype=np.int32)
    cube=np.stack([x,y,x+y,x-y,2*x+y,y%90]).astype('float32')
    support=np.stack([(x+2*y+i)%97!=0 for i in range(6)])
    support[:,0:256,0:256]=False
    cube[~support]=np.nan
    labels=((x//128+y//128)%3).astype('uint8')
    labels[:256,:256]=255
    labels[:256,256:512]=0
    labels[512,512]=255
    validity=(y%53!=0).astype('uint8')
    score=support.all(0)&eligibility(labels,validity)
    masks=np.concatenate([support,support.all(0)[None],validity[None],score[None]]).astype('uint8')
    pred=((x+2*y)/3069).astype('float32')[None]
    arrays={'inputs':cube,'labels':labels[None],'masks':masks,'synthetic_scores':pred}
    ids={}
    for i,j in windows():
        key=f'SYNTH_{i:04}_{j:04}'
        w=Window(j,i,256,256)
        t=transform(w,tr)
        require(t*(.5,.5)==tr*(j+.5,i+.5),'center')
        ids[key]=dict(row=i,col=j,transform=list(t),crs=str(crs),score_count=int(score[i:i+256,j:j+256].sum()))
    check('count',len(ids),16)
    save('windows.json',ids)
    check('empty',ids['SYNTH_0000_0000']['score_count'],0)
    check('ignored',bool(score[512,512]),False)
    pixel=abs(tr.a*tr.e-tr.b*tr.d)
    check('area_m2',sum(v['score_count'] for v in ids.values())*pixel,int(score.sum())*100)
    for name,a in arrays.items():
        def parts(stride):
            return [(i,j,a[:,i:i+256,j:j+256]) for i,j in windows(stride)]
        b=rebuild(parts(256))
        check(name+'_exact',b.dtype==a.dtype and np.array_equal(a,b,equal_nan=True),True)
        overlap=rebuild(parts(128),128)
        equal=np.allclose(a,overlap,rtol=0,atol=1e-6,equal_nan=True) if name=='synthetic_scores' else np.array_equal(a,overlap,equal_nan=True)
        check(name+'_overlap',bool(equal),True)
        p=dest/(name+'.tif')
        require(not p.exists(),'exists')
        with rio.open(p,'w',driver='GTiff',count=len(a),width=1024,height=1024,dtype=a.dtype,transform=tr,crs=crs,compress='deflate',tiled=True,blockxsize=256,blockysize=256,nodata=255 if name=='labels' else None) as ds:
            ds.write(b)
            ds.update_tags(fixture='SYNTH',run_id=rid)
        with rio.open(p) as ds:
            require(ds.crs==crs and ds.transform==tr and ds.tags()['run_id']==rid and ds.tags()['fixture']=='SYNTH','geography')
            for key,v in ids.items():
                i,j=v['row'],v['col']
                w=Window(j,i,256,256)
                z=ds.read(window=w)
                require(list(ds.window_transform(w))==v['transform'] and z.dtype==a.dtype and np.array_equal(z,a[:,i:i+256,j:j+256],equal_nan=True),'window '+key)
        check(name+'_readback',True,True)
        print(name,'PASS',flush=True)
    print('Synthetic score area in square metres',cp.checks['area_m2']['observed'])
if __name__=='__main__':
    require(cp.live and P.cwd()==cp.mount/'MyDrive/My_Projects/Repositories/FloodShift' and cp.os.path.ismount(cp.mount),'mount')
    baseline=sha(reg)
    source={p:sha(p) for p in ('04_src/geospatial/roundtrip_v1.py','04_src/geospatial/checkpoint_v3.py','04_src/data/fixtures_v1.py')}
    out.mkdir(parents=True)
    errors=[]
    try: audit()
    except Exception as e:
        errors.append(type(e).__name__)
        raise
    finally:
        files={str(p):sha(p) for folder in (out,dest) for p in folder.glob('*') if p.is_file()}
        end=cp.now()
        cp.runtime.update(cpu_seconds=time.process_time(),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,scope='synthetic GeoTIFF only',device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(cp.cfg),status='FAILED' if errors else 'PASS',errors=errors,artifacts=files)
        h=save('receipt.json',dict(row,source=source,parents=parents,checks=cp.checks,seed=42,split='N/A'))
        files[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'registry changed')
        with reg.open('a') as f: f.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,row['status'],h)
