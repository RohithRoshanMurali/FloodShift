"""Read-only inputs. Private diagnostics. No reference raster reads."""
import sys,os,json,hashlib,time,resource,platform,csv
from pathlib import Path as P
from collections import Counter,defaultdict
sys.path[:0]=['04_src/geospatial','tests/scientific']
import checkpoint_v3 as cp
from checkpoint_v3 import sha,read,require,check,save,out,reg,rid
cfg=P('05_configs/alignment_v1.json')
config=read(cfg)
sources=['04_src/geospatial/'+f+'.py' for f in ('diagnose_v1','alignment_v1','checkpoint_v3')]+['tests/scientific/test_alignment_v1.py','05_configs/stage02_v1.json']
parents={'20261224T114221Z_5e26f60e0f':'c3dc2509394b00219af92031f409247685e82a7298548e8ef954cccdea621fd4',
'20261224T113910Z_8e5a7a55ec':'0b88b5e20e921a83514e6c1c77e891f65e01ffca23ccabd4d71200f2d2620eb2'}
def table(name,rows):
    p=out/name
    with p.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with p.open() as f:
        require(list(csv.DictReader(f))==[{k:'' if v is None else str(v) for k,v in r.items()} for r in rows],'CSV readback')

def audit():
    paths,evidence=cp.preflight()
    ids={x['run_id']:x for x in map(json.loads,reg.read_text().splitlines())}
    for key,h in parents.items():
        p=out.parent/key/'receipt.json'
        check(key,sha(p)==h==ids[key]['artifacts'][str(p)],True)
        doc=read(p)
        require(all(sha(k)==v for k,v in doc['source'].items()),'parent source drift')
    import numpy as np
    import rasterio
    from alignment_v1 import edges,scan
    from test_alignment_v1 import controls
    tests=controls()
    save('controls.json',tests)
    check('controls',sum(v['observed']==v['expected'] for v in tests.values()),6)
    groups=defaultdict(dict)
    for p in sorted(paths):
        if p.parent.name in ('s1grd','dem'):
            tile,layer=p.stem.split('_',1)
            groups[tile][layer.split('_20')[0]]=p
    check('groups',len(groups),47)
    check('layers',all(set(g)=={'s1grd_pre','s1grd_post','dem'} for g in groups.values()),True)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.image as mpimg
    from matplotlib.patches import Circle
    figdir=P('09_figures/maps/stage02')/rid
    figdir.mkdir(parents=True)
    spots={'EMSR712-3-10':(667,193),'EMSR712-3-21':(1023,248),'EMSR712-10-12':(512,512),'EMSR712-3-37':(512,512)}
    scans=[]; zeros=[]; nbytes=0; contexts=[]
    for index,(tile,files) in enumerate(sorted(groups.items())):
        if index%10==0: print('Tile',index+1,'of 47',flush=True)
        bands={}
        for layer,p in files.items():
            require(sha(p)==evidence[str(p)],'file drift '+p.name)
            nbytes+=p.stat().st_size
            with rasterio.open(p) as ds:
                if layer=='dem':
                    bands['DSM']=ds.read(1,masked=True).astype('float64').filled(np.nan)
                    continue
                require(ds.descriptions==('VV','VH') and ds.nodata is None,'radar tags')
                for i,band in enumerate(ds.descriptions,1):
                    key=layer[6:]+'_'+band
                    raw=ds.read(i)
                    ok=np.isfinite(raw)&(raw>0)&(ds.read_masks(i)>0)
                    db=np.full(raw.shape,np.nan)
                    db[ok]=10*np.log10(raw[ok].astype(float))
                    bands[key]=db
                    zero=raw==0
                    y,x=np.nonzero(zero)
                    z=np.pad(zero.astype('int16'),1)
                    adjacent=sum(z[i:i+1024,j:j+1024] for i in range(3) for j in range(3) if (i,j)!=(1,1))
                    zeros.append(dict(tile=tile,channel=key,zeros=int(y.size),near_edge=int(np.sum(np.minimum.reduce((y,x,1023-y,1023-x))<5)),isolated=int(np.sum(zero&(adjacent==0))),nonfinite=int((~np.isfinite(raw)).sum()),max_row=int(zero.sum(1).max()),max_col=int(zero.sum(0).max())))
                    if tile in spots:
                        cy,cx=spots[tile]
                        for radius in (1,5,25):
                            w=raw[max(cy-radius,0):cy+radius+1,max(cx-radius,0):cx+radius+1]
                            v=w[np.isfinite(w)&(w>0)]
                            contexts.append(dict(tile=tile,channel=key,row=cy,col=cx,radius=radius,center=str(raw[cy,cx]),n=w.size,positive=v.size,median=float(np.median(v)) if v.size else None,maximum=float(v.max()) if v.size else None))
        for y in config['starts']:
            for x in config['starts']:
                size=config['size']
                e={k:edges(v[y:y+size,x:x+size]) for k,v in bands.items()}
                for a,b in [('pre_VV','post_VV'),('pre_VH','post_VH'),('pre_VV','pre_VH'),('post_VV','post_VH'),('DSM','pre_VV'),('DSM','post_VV')]:
                    scans.append(dict(tile=tile,row=y,col=x,pair=a+'__'+b,**scan(e[a],e[b])))
        if tile in spots:
            cy,cx=spots[tile]
            fig,ax=plt.subplots(2,3,figsize=(12,8),layout='constrained')
            y0,x0=min(768,max(0,cy-128)),min(768,max(0,cx-128))
            for axis,key in zip(ax.flat,['pre_VV','post_VV','DSM','pre_VH','post_VH']):
                data=bands[key][y0:y0+256,x0:x0+256]
                cmap=plt.get_cmap('terrain' if key=='DSM' else 'gray').copy()
                cmap.set_bad('magenta')
                lim={} if key=='DSM' else dict(vmin=-35,vmax=10)
                im=axis.imshow(data,cmap=cmap,interpolation='nearest',**lim)
                axis.add_patch(Circle((cx-x0,cy-y0),7,fill=False,color='cyan'))
                axis.set_title(key+(' (m)' if key=='DSM' else ' (dB)'))
                fig.colorbar(im,ax=axis,shrink=.65)
            ax[1,2].axis('off')
            ax[1,2].text(0,.95,f'Window origin (row, col) {y0}, {x0}\nCircle at {cy}, {cx}\nMagenta = unsupported radar\nDisplay limits only\nPrivate QC | GEOID-Flood v1.1\nContains modified Copernicus Sentinel\ndata 2023, 2024 and GLO-30 DSM\nSee project access record for notices.',va='top')
            fig.suptitle(tile+' | 256 × 256 native grid window')
            dest=figdir/(tile+'.png')
            fig.savefig(dest,dpi=125)
            plt.close(fig)
            require(mpimg.imread(dest).size>0,'figure readback')
    table('offsets.csv',scans)
    table('zero_patterns.csv',zeros)
    table('neighborhoods.csv',contexts)
    check('zero_count',sum(x['zeros'] for x in zeros),72382)
    check('nonfinite',sum(x['nonfinite'] for x in zeros),2)
    check('windows_by_pair',len(scans),47*4*6)
    cp.runtime['payload_bytes_hashed']=nbytes
    for k in sorted({x['pair'] for x in scans}):
        r=[x for x in scans if x['pair']==k]
        print(k,'zero-offset',sum(x['dx']==x['dy']==0 for x in r),'of',len(r),dict(Counter(x['status'] for x in r)))
    print('Zeros isolated / within five cells of edge:',sum(x['isolated'] for x in zeros),sum(x['near_edge'] for x in zeros))

if __name__=='__main__':
    require(cp.live and P.cwd()==cp.mount/'MyDrive/My_Projects/Repositories/FloodShift' and os.path.ismount(cp.mount),'Colab mount required')
    baseline=sha(reg)
    source={p:sha(p) for p in sources}
    out.mkdir(parents=True)
    errors=[]
    try: audit()
    except Exception as exc:
        errors.append(type(exc).__name__)
        raise
    finally:
        files={str(p):sha(p) for folder in (out,P('09_figures/maps/stage02')/rid) for p in folder.glob('*') if p.is_file()}
        end=cp.now()
        cp.runtime.update(cpu_seconds=time.process_time(),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,scope='input only spatial diagnostics, no alignment clearance',device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(cfg),status='FAILED' if errors else 'PARTIAL',errors=errors,artifacts=files)
        h=save('receipt.json',dict(row,source=source,parents=parents,checks=cp.checks,seed=42,split='N/A',physical_alignment='UNVERIFIED'))
        files[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'registry changed')
        with reg.open('a') as f: f.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,row['status'],h)
