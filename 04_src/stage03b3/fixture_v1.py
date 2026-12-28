"""Offline two-key rehearsal. No dataset reader."""
import os,sys,time,resource,json
from pathlib import Path as P
sys.path.insert(0,str(P(__file__).resolve().parents[1]))
import numpy as np
import processing_v1 as proc
from scope_v1 import check,digest,encode,manifest,preflight,resources
from recovery_v1 import put,save_array,verify,binding,writer

G=dict(transform=[10.,0.,500000.,0.,-10.,1400000.],crs='EPSG:32632',
       pixel='Area',axes=['east','north'],unit='m',shape=[1024,1024])
BANDS=['pre_VV','pre_VH','post_VV','post_VH']
UNITS=['linear_sigma0','m']

def generate(n):
    p=np.ones((4,1024,1024),np.float32)
    p[:,0,:7]=[0,-1,np.nan,np.inf,15928,10,100]
    p[1]+=n
    native=np.ones_like(p,bool)
    native[3,24,24]=False
    z=np.broadcast_to(np.arange(1024,dtype='float32')*10,(1024,1024)).copy()
    zn=np.ones_like(z,bool)
    zn[400,400]=False
    return p,native,z,zn

def run_tile(folder,key,scope,n,interrupt=False,retry=None):
    folder.mkdir()
    p,native,z,zn=generate(n)
    dem=dict(G,transform=[10.,0.,500000.+1e-9,0.,-10.,1400000.])
    out={'power.npy':save_array(folder/'power.npy',p),
         'elevation.npy':save_array(folder/'elevation.npy',z)}
    rows=proc.windows(key,G)
    out['grid.json']=put(folder/'grid.json',encode(dict(reference=G,dem=dem,
        comparison=proc.grid(G,dem,key['crs']),bands=BANDS,units=UNITS,geometry='unknown')))
    out['windows.json']=put(folder/'windows.json',encode(rows))
    if interrupt:
        put(folder/'x.partial',b'incomplete')
        print(json.dumps(dict(step='pilot',pid=os.getpid(),cpu=time.process_time(),
              rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*
              (1 if sys.platform=='darwin' else 1024))),flush=True)
        os._exit(73)
    inputs=proc.predictors(p,native,z,zn,G,UNITS,BANDS)
    for k,a in inputs.items():
        out[k+'.npy']=save_array(folder/(k+'.npy'),a)
    proc.roundtrip(inputs,rows,G)
    out['freeze.json']=put(folder/'freeze.json',encode(out))
    x,m=proc.arm(inputs,'E2')
    x4,m4=proc.arm(inputs,'E4')
    check(m is m4 and np.array_equal(x,x4[:4],equal_nan=True),'paired')
    # Independent numerical checks from stored bytes, including derivative halo.
    a=np.load(folder/'x.npy')
    pos=(p>0)&np.isfinite(p)&native
    check(np.isnan(a[:4][~pos]).all() and np.allclose(a[:4][pos],
        (np.log(p[pos].astype(float))*10/np.log(10)).astype('f'),rtol=0,atol=1e-6),'db')
    expected=np.zeros_like(zn)
    expected[1:-1,1:-1]=True
    expected[399:402,399:402]=False
    check(np.array_equal(np.isfinite(a[5]),expected) and (a[5][expected]==45).all()
          and np.array_equal(m,expected & pos.all(0)),'slope/support')
    y=np.zeros_like(z,np.uint8)
    y[:256,:256]=255
    y[512:,512:]=2 if n else 1
    v=np.ones_like(y)
    v[700,700]=0
    target,qc=proc.decode(y,v,m,rows)
    proc.roundtrip(target,rows,G)
    for k,b in target.items():
        out[k+'.npy']=save_array(folder/(k+'.npy'),b)
    out['qc.json']=put(folder/'qc.json',encode(qc))
    proc.decode(np.flip(y),np.flip(v),m,rows)
    for k,b in proc.predictors(p,native,z,zn,G,UNITS,BANDS).items():
        check(np.array_equal(b,np.load(folder/(k+'.npy')),equal_nan=True),'permutation')
    raw={k:out[k] for k in ('power.npy','elevation.npy','label.npy','validity.npy')}
    bind=binding(key,raw,scope)
    anchor=put(folder/'complete.json',encode(dict(binding=bind,outputs=out,retry=retry)))
    verify(folder,bind,anchor)
    return anchor

def worker(root,step):
    start=time.monotonic()
    preflight(False)
    roles,req=manifest()
    keys=roles['tiles'][:2]
    scope=digest(encode(req))
    import tempfile
    check(root.resolve().parent==P(tempfile.gettempdir()).resolve() and root.name.startswith('floodshift03b3_'),'scratch root')
    check(resources(None,root)['disk_free']>=12000000000,'disk')
    with writer(root):
        if step=='pilot':
            h=run_tile(root/'one',keys[0],scope,0)
            put(root/'progress.json',encode(dict(first=h,second='interrupted_attempt')))
            run_tile(root/'interrupted_attempt',keys[1],scope,1,True)
        elif step=='resume':
            anchor=json.loads((root/'progress.json').read_bytes())['first']
            rec=json.loads((root/'one/complete.json').read_bytes())
            verify(root/'one',binding(keys[0],rec['binding']['raw'],scope),anchor)
            check(not (root/'interrupted_attempt/complete.json').exists(),'interruption')
            put(root/'quarantine.json',encode({'interrupted_attempt':'no receipt, never reuse'}))
            run_tile(root/'retry',keys[1],scope,1,retry='interrupted_attempt')
        elif step=='baseline':
            for n,key in enumerate(keys):
                run_tile(root/f'control{n}',key,scope,n)
        else:
            raise ValueError(step)
    print(json.dumps(dict(step=step,pid=os.getpid(),wall=time.monotonic()-start,
          cpu=time.process_time(),rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*
          (1 if sys.platform=='darwin' else 1024))))

if __name__=='__main__':
    worker(P(sys.argv[1]),sys.argv[2])

def geotiff_test():
    import rasterio
    from rasterio.io import MemoryFile
    from affine import Affine
    p=generate(0)[0][:2]
    with MemoryFile() as mem:
        with mem.open(driver='GTiff',count=2,width=1024,height=1024,dtype='float32',
                      crs=G['crs'],transform=Affine(*G['transform'])) as ds:
            ds.write(p)
            ds.descriptions=('VV','VH')
        data,mask,g=proc.tiff(mem.read(),G['crs'],'s1grd_pre')
        check(np.array_equal(p,data,equal_nan=True) and mask.all() and g==G,'GeoTIFF')
    return 'synthetic PASS'
