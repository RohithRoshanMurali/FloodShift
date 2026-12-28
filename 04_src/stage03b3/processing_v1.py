"""Array operations. Supply independently checked metadata, never paths from a request."""
import math
import numpy as np
from data.final02_data_v1 import feature,targets,cut
from geospatial.terrain_math_v1 import derivative
from geospatial.grid_v2 import xy
from scope_v1 import check

def grid(ref,g,crs):
    code=int(crs.removeprefix('EPSG:'))
    check(crs==f'EPSG:{code}' and (32601<=code<=32660 or 32701<=code<=32760),'UTM')
    for h in (ref,g):
        a,b,c,d,e,f=h['transform']
        check(h['crs']==crs and h['shape']==[1024,1024] and h['pixel']=='Area'
              and h['axes']==['east','north'] and h['unit']=='m' and b==d==0
              and all(map(math.isfinite,h['transform'])) and abs(a-10)<=1e-9
              and abs(e+10)<=1e-9,'grid')
    diff={'transform':[x-y for x,y in zip(ref['transform'],g['transform'])]}
    delta=max(math.hypot(*xy(diff,i,j)) for i in (0,1024) for j in (0,1024))
    check(delta<=1e-6,'D10')
    return dict(strict=g['transform']==ref['transform'],corner_m=delta)

def predictors(power,native,z,zn,ref,units,bands):
    check(units==['linear_sigma0','m'] and bands==['pre_VV','pre_VH','post_VV','post_VH'],'units/bands')
    check(power.shape==native.shape==(4,1024,1024) and z.shape==zn.shape==(1024,1024)
          and native.dtype==zn.dtype==bool and power.dtype==z.dtype==np.float32,'inputs')
    db,pos=feature(power,native)
    elev=np.where(zn & np.isfinite(z),z,np.float32(np.nan))
    dx,dy=ref['transform'][0],-ref['transform'][4]
    slope=derivative(elev,dx,dy)[2].astype('float32')
    x=np.concatenate([db,elev[None],slope[None]])
    support=np.isfinite(x)
    check(np.array_equal(support[:4],pos),'power')
    return dict(x=x,native=np.concatenate([native,zn[None]]),support=support,
                common=support.all(0),zero=power==0,negative=power<0,
                nonfinite=~np.isfinite(power),extreme=power>=15928)

def arm(data,name):
    return data['x'][:{'E2':4,'E4':6}[name]],data['common']

def windows(tile,g):
    return [dict(tile=tile,row=i,col=j,width=256,height=256,crs=g['crs'],
                 affine=[g['transform'][0],0,xy(g,j,i)[0],0,g['transform'][4],xy(g,j,i)[1]])
            for i in range(0,1024,256) for j in range(0,1024,256)]

def roundtrip(data,rows,g):
    cover=np.zeros((1024,1024),np.uint8)
    for r in rows:
        i,j=r['row'],r['col']
        check(r['crs']==g['crs'] and r['width']==r['height']==256,'window')
        cut(cover,r)[:]+=1
        for x,y in [(0,0),(.5,.5),(256,256)]:
            check(math.dist(xy({'transform':r['affine']},x,y),xy(g,j+x,i+y))<=1e-6,'affine')
    check(len(rows)==16 and (cover==1).all(),'cover')
    for a in data.values():
        out=np.empty_like(a)
        for r in rows:
            cut(out,r)[:]=cut(a,r)
        check(np.array_equal(out,a,equal_nan=True),'reconstruction')

def decode(y,v,common,rows):
    check(y.dtype==v.dtype==np.uint8 and y.shape==(1024,1024),'target type')
    ok,score=targets(y,v,common)
    qc=dict(ignored=int((y==255).sum()),unsupported=int((~common).sum()),
            eligible=int(ok.sum()),scored=int(score.sum()),empty=not score.any(),
            dry=bool(score.any() and not ((y==2)&score).any()),
            loss=[int(((y==k)&ok&~common).sum()) for k in range(3)],
            empty_windows=sum(not cut(score,r).any() for r in rows))
    return dict(label=y,validity=v,eligible=ok,score=score),qc

def tiff(blob,crs,layer):
    """Decode verified in-memory bytes only. No sidecars, URL access or disk paths."""
    import rasterio
    from rasterio.io import MemoryFile
    check(blob[:4] in (b'II*\0',b'MM\0*',b'II+\0',b'MM\0+'),'TIFF signature')
    n,dtype={'s1grd_pre':(2,'float32'),'s1grd_post':(2,'float32'),'dem':(1,'float32'),
             'validity':(1,'uint8'),'label':(1,'uint8')}[layer]
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',GDAL_PAM_ENABLED='NO'), MemoryFile(blob) as mem, mem.open(driver='GTiff') as ds:
        check(ds.driver=='GTiff' and ds.count==n and ds.dtypes==(dtype,)*n
              and ds.crs.to_string()==crs and ds.crs.linear_units_factor[1]==1,'header')
        if n==2:
            check(ds.descriptions==('VV','VH'),'polarization')
        g=dict(crs=crs,transform=list(ds.transform)[:6],pixel=ds.tags().get('AREA_OR_POINT'),
               unit='m',axes=['east','north'],shape=list(ds.shape))
        grid(g,g,crs)
        return ds.read(),ds.read_masks()>0,g
