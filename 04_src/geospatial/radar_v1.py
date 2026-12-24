"""Private audit only. Call within the validated live grid run. No patch release."""
import csv,json
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
import rasterio
from fixtures_v1 import eligibility,power

def table(path,rows):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with path.open() as f:
        if list(csv.DictReader(f))!=[{k:str(v) for k,v in r.items()} for r in rows]:
            raise ValueError('CSV verification')

def inspect(groups,out,check):
    rows,loss,cross,terrain,extents=[],[],[],[],[]
    totals,discord=Counter(),Counter()
    bad=out/'anomalies.csv'
    nbad=0
    with bad.open('x',newline='') as f:
        w=csv.writer(f)
        w.writerow(['tile','channel','row','col','x','y','value','reason','edge_distance','positive_neighbor_median','label','validity','invalid_bits'])
        for tile,layers in sorted(groups.items()):
            area=tile.rsplit('-',1)[0]
            if len(extents)%10==0: print('Reading tile',len(extents)+1,'of',len(groups),flush=True)
            def read(name):
                p,=[x['path'] for k,x in layers.items() if k==name or k.startswith(name+'_')]
                with rasterio.open(p) as ds:
                    return ds.read(),ds.read_masks()>0,ds.transform,ds.descriptions,ds.nodata
            z,zm,t,_,_=read('dem')
            dem=zm[0]&np.isfinite(z[0])
            terrain.append(dict(tile=tile,n=dem.sum(),low=z[0][dem].min(),high=z[0][dem].max(),border_excluded=4092))
            inputs={}
            for phase in ('pre','post'):
                arr,mask,tr,names,nodata=read('s1grd_'+phase)
                if names!=('VV','VH') or nodata is not None: raise ValueError('GRD provenance')
                for band,raw,m in zip(names,arr,mask):
                    key=phase+'_'+band
                    finite=np.isfinite(raw)
                    zero=finite&(raw<=0)
                    db,ok=power(raw,m)
                    if not np.isfinite(db[ok]).all(): raise ValueError('dB')
                    # The saved maximum is a review marker only. No exclusion.
                    tail=finite&(raw>=15928)
                    vals=raw[finite]
                    qs=np.quantile(vals,[0,.01,.5,.99,.999,1])
                    rows.append(dict(area=area,tile=tile,channel=key,finite=finite.sum(),nonpositive=zero.sum(),
                                     nonfinite=(~finite).sum(),mask_invalid=(~m).sum(),supported=ok.sum(),tail=tail.sum(),
                                     minimum=qs[0],q01=qs[1],median=qs[2],q99=qs[3],q999=qs[4],maximum=qs[5]))
                    inputs[key]=(raw,ok,tail,m)
            bits=sum((~v[1]).astype('uint8')<<i for i,v in enumerate(inputs.values()))
            bits|=(~dem).astype('uint8')<<4
            # Target access follows input-only computation.
            y=read('label')[0][0]
            v=read('validity')[0][0]
            eligible=eligibility(y,v)
            factor=abs(tr.a*tr.e-tr.b*tr.d)
            extents.append(dict(tile=tile,left=tr.c,top=tr.f,right=tr.c+1024*tr.a,bottom=tr.f+1024*tr.e,
                                pixel_area_m2=factor,eligible_m2=eligible.sum()*factor))
            for k,n in enumerate(np.bincount((y.astype('int32')*2+v).ravel())):
                if not n: continue
                code,valid=divmod(k,2)
                totals[code]+=int(n)
                if (code==255)==bool(valid): discord[tile]+=int(n)
                cross.append(dict(area=area,tile=tile,code=code,valid=valid,n=n))
            for code in [0,1,2,255]:
                idx=y==code
                for reason,n in enumerate(np.bincount(bits[idx])):
                    if n:
                        loss.append(dict(area=area,tile=tile,code=code,denominator=idx.sum(),invalid_bits=reason,n=n,
                                         eligible=(eligible&idx&(bits==reason)).sum()))
            for key,(raw,ok,tail,m) in inputs.items():
                for i,j in np.argwhere(~ok|tail):
                    s=np.s_[max(i-1,0):i+2,max(j-1,0):j+2]
                    neighbors=ok[s].copy()
                    neighbors[min(i,1),min(j,1)]=False
                    values=raw[s][neighbors]
                    reason='|'.join(k for k,flag in [('nonfinite',not np.isfinite(raw[i,j])),('nonpositive',np.isfinite(raw[i,j]) and raw[i,j]<=0),('mask',not m[i,j]),('review',tail[i,j])] if flag)
                    w.writerow([tile,key,i,j,*(tr*(j+.5,i+.5)),raw[i,j],reason,min(i,j,1023-i,1023-j),
                                np.median(values) if values.size else '',y[i,j],v[i,j],bits[i,j]])
                    nbad+=1
    with bad.open() as f: check('locations',sum(1 for _ in f)-1,nbad)
    for name,records in [('grd',rows),('loss',loss),('cross',cross),('terrain',terrain),('extents',extents)]:
        table(out/(name+'.csv'),records)
    check('raw_live',dict(sorted((str(k),v) for k,v in totals.items())),{'0':28377652,'1':566258,'2':1214931,'255':19124231})
    check('discord_live',discord,{'EMSR712-3-21':1,'EMSR712-3-23':16})
    check('nonpositive',sum(int(r['nonpositive']) for r in rows),72382)
    check('nonfinite',[(r['tile']+'_'+r['channel']) for r in rows for _ in range(r['nonfinite'])],
          ['EMSR712-3-21_pre_VV','EMSR712-3-21_pre_VH'])
    peak=max(rows,key=lambda r:r['maximum'])
    check('peak',[peak['tile'],peak['channel'],float(peak['maximum'])],['EMSR712-3-10','post_VV',15928.])

    print('Nonpositive entries 72382, nonfinite entries 2, peak 15928 confirmed')
    print('Raw counts',dict(totals),'Ignored but valid',dict(discord))
    for code in (0,1,2):
        group=[r for r in loss if r['code']==code]
        print('Class',code,'eligible',sum(int(r['eligible']) for r in group),
              'lost to radar or DSM before slope',sum(int(r['eligible']) for r in group if r['invalid_bits']))
