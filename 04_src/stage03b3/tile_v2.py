"""Pure, deterministic processing of authenticated tile members. No retrieval."""
import io,json,re,sys
from datetime import datetime
from pathlib import Path as P
sys.path.insert(0,str(P(__file__).resolve().parents[1]))
import numpy as np
import processing_v1 as proc
from access_v2 import check,encode,digest,key,LAYERS,CAT,REV

def npy(a):
    f=io.BytesIO()
    np.save(f,a,allow_pickle=False)
    return f.getvalue()

def catalog(tiles):
    allowed=set(map(key,tiles))
    with CAT.open() as f:
        return {key(r):r for r in map(json.loads,f) if key(r) in allowed}

def radar(tags,cat,member,when):
    products=json.loads(tags['SOURCE_PRODUCTS'])
    check(products and sorted(products)==sorted(cat['s1_'+when+'_products']),'product mismatch')
    times=[]
    tracks=set()
    for s in products:
        m=re.fullmatch(r'S1([A-Z])_IW_GRDH_1S[A-Z]{2}_(\d{8}T\d{6})_(\d{8}T\d{6})_(\d+)_[A-Z0-9_]+',s)
        check(m,'S1 identifier')
        times.append(datetime.strptime(m[2],'%Y%m%dT%H%M%S'))
        check(m[2]<=m[3],'product ordering')
        if m[1] in ('A','B'):
            tracks.add((int(m[4])-dict(A=73,B=27)[m[1]])%175+1)
    stamp=datetime.strptime(member[-19:-4],'%Y%m%dT%H%M%S')
    check(stamp in times,'acquisition mismatch')
    return dict(time=stamp.isoformat(),products=products,tracks=sorted(tracks),
                orbit_pass=tags.get('ORBIT_PASS','unknown'),incidence=tags.get('INCIDENCE_ANGLE','unknown'),
                footprint='catalogue linkage only, per-pixel provenance unknown')

def parse(blob,t,m,cat):
    from rasterio.io import MemoryFile
    from rasterio import Env
    from pyproj import CRS
    layer=m['request'][4]
    check(digest(blob)==m['published'] and len(blob)==m['size'],'raw')
    a,n,g=proc.tiff(blob,t['crs'],layer)
    axes=CRS.from_user_input(t['crs']).axis_info
    check([(x.direction,x.unit_conversion_factor) for x in axes]==[('east',1),('north',1)],'axis order')
    with Env(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',GDAL_PAM_ENABLED='NO'),MemoryFile(blob) as mem,mem.open(driver='GTiff') as ds:
        check(all(s==1 for s in ds.scales) and all(o==0 for o in ds.offsets),'scale or offset')
        g.update(bands=list(ds.descriptions),units=list(ds.units),bounds=list(ds.bounds),
                 native_masks=[[v.name for v in group] for group in ds.mask_flag_enums])
        if layer.startswith('s1grd'):
            check(all(u in (None,'','1','linear','sigma0') for u in ds.units),'power units')
            g['geometry']=radar(ds.tags(),cat,m['member'],layer.split('_')[1])
        else:
            check(ds.descriptions==(('elevation' if layer=='dem' else layer),),'band')
            if layer=='dem':
                check(ds.units[0] in (None,'','m','metre','meter'),'DSM unit')
    return a,n,g

def arrays(data):
    return {k+'.npy':npy(v) for k,v in data.items()}

def inputs(t,cat,objects,mapping):
    check(set(objects)==set(LAYERS[:3]),'input isolation')
    pre,post,dem=[parse(objects[l],t,mapping[l],cat) for l in LAYERS[:3]]
    ref=post[2]
    grids={l:a[2] for l,a in zip(LAYERS,(pre,post,dem))}
    evidence={l:proc.grid(ref,g,t['crs']) for l,g in grids.items()}
    u,v=[x[2]['geometry'] for x in (pre,post)]
    lag=(datetime.fromisoformat(v['time'])-datetime.fromisoformat(u['time'])).total_seconds()
    check(lag>0,'pre/post')
    p=np.concatenate([pre[0],post[0]])
    native=np.concatenate([pre[1],post[1]])
    z,zn=dem[0][0],dem[1][0]
    data=proc.predictors(p,native,z,zn,ref,['linear_sigma0','m'],['pre_VV','pre_VH','post_VV','post_VH'])
    rows=proc.windows(key(t),ref)
    proc.roundtrip(data,rows,ref)
    e2,m2=proc.arm(data,'E2')
    e4,m4=proc.arm(data,'E4')
    check(m2 is m4 and np.array_equal(e2,e4[:4],equal_nan=True),'arms')
    pos=(p>0)&np.isfinite(p)&native
    check(np.allclose(e2[pos],(10*np.log(p[pos].astype(float))/np.log(10)).astype('f'),rtol=0,atol=1e-5)
          and np.isnan(e2[~pos]).all(),'numeric power')
    valid=zn&np.isfinite(z)
    ok=np.zeros_like(valid)
    ok[1:-1,1:-1]=np.lib.stride_tricks.sliding_window_view(valid,(3,3)).all((-2,-1))
    dy,dx=np.gradient(np.where(valid,z,np.nan).astype(float),-ref['transform'][4],ref['transform'][0])
    expected=np.rad2deg(np.arctan(np.sqrt(dx**2+dy**2)))
    check(np.array_equal(np.isfinite(e4[5]),ok) and np.allclose(e4[5][ok],expected[ok].astype('f'),atol=1e-6,rtol=0)
          and np.all(e4[5][ok]<90) and np.array_equal(m2,ok&pos.all(0)),'numeric slope')
    info=dict(grids=grids,d10=evidence,lag_seconds=lag,event_time=cat['event_time'],
              reference_time=cat['delineation_time_post'],revision=REV,
              same_tracks=(u['tracks']==v['tracks'] if u['tracks'] and v['tracks'] else None),
              geometry='unknown' if 'unknown' in (u['orbit_pass'],v['orbit_pass']) else
              ('opposite' if u['orbit_pass']!=v['orbit_pass'] else 'same pass'),
              units='Pinned v1.1 card, linear sigma0 to dB, surface metres, apparent slope degrees',
              channels=['pre_VV','pre_VH','post_VV','post_VH','surface','slope'],
              support=data['support'].sum((1,2)).tolist(),paired=int(m2.sum()))
    return arrays(data)|{'grids.json':encode(info),'windows.json':encode(rows)}

def targets(t,cat,objects,mapping,frozen):
    check(set(objects)==set(LAYERS[3:]),'target isolation')
    grids=json.loads(frozen['grids.json'])['grids']
    ref=grids['s1grd_post']
    rows=json.loads(frozen['windows.json'])
    common=np.load(io.BytesIO(frozen['common.npy']),allow_pickle=False)
    y,v=[parse(objects[l],t,mapping[l],cat) for l in LAYERS[3:]]
    data,qc=proc.decode(y[0][0],v[0][0],common,rows)
    data.update(label_native=y[1][0],validity_native=v[1][0])
    proc.roundtrip(data,rows,ref)
    qc.update(target_grids=[x[2] for x in (y,v)],d10=[proc.grid(ref,x[2],t['crs']) for x in (y,v)],
              vs_label={k:proc.grid(y[2],g,t['crs']) for k,g in grids.items()},
              invalid=int((v[0]==0).sum()),loss_by_class=qc['loss'],
              eligible_by_class=[int(((data['label']==i)&data['eligible']).sum()) for i in range(3)])
    proc.decode(np.flip(y[0][0]),np.flip(v[0][0]),common,rows)
    return arrays(data)|{'qc.json':encode(qc)}
