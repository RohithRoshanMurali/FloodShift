"""Summarize only the saved 47-tile metadata after the local grid audit."""
import sys,json,csv,itertools,math,time
from collections import Counter
from pathlib import Path as P
sys.path.insert(0,'04_src/geospatial')
import checkpoint_v2 as cp
from grid_v2 import compare
def emit(name,rows):
    p=cp.out/name
    with p.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with p.open() as f: cp.require(list(csv.DictReader(f))==[{k:str(v) for k,v in row.items()} for row in rows],'readback')

def review(paths):
    records=cp.read(cp.old/cp.strict/'rasters.json')
    cp.require({P(x['path']) for x in records}=={p for p in paths if p.suffix=='.tif'},'paths')
    labels={P(x['path']).name.split('_')[0]:x for x in records if '/label/' in x['path']}
    grid,radar,pairs=[],[],[]
    for x in records:
        p=P(x['path'])
        key,layer=p.stem.split('_',1)
        g=compare(labels[key],x)
        cp.require(g['d10'],'grid hold')
        grid.append(dict(tile=key,layer=layer,path=str(p),crs=x['crs'],bounds=x['bounds'],shape=x['shape'],transform=x['transform'],tags=x['tags'],bands=x['descriptions'],units=x['units'],nodata=x['nodata'],**g))
        if p.parent.name=='s1grd':
            for band,stats in zip(x['descriptions'],x['stats']):
                radar.append(dict(tile=key,layer=layer,band=band,products=x['tags']['SOURCE_PRODUCTS'],nonfinite=1048576-stats['finite'],**stats))
    for (ka,a),(kb,b) in itertools.combinations(labels.items(),2):
        l,d,r,u=a['bounds']
        L,D,R,U=b['bounds']
        dx=max(0,min(r,R)-max(l,L))
        dy=max(0,min(u,U)-max(d,D))
        pairs.append(dict(a=ka,b=kb,width=dx,height=dy,intersection_m2=dx*dy))
    emit('inventory.csv',grid)
    emit('saved_grd.csv',radar)
    emit('pairwise.csv',pairs)
    cp.check('nonpositive',sum(r['nonpositive'] for r in radar),72382)
    cp.check('nonfinite',sum(r['nonfinite'] for r in radar),2)
    cp.check('peak',max(r['maximum'] for r in radar),15928)
    cp.check('pairs',len(pairs),1081)
    cp.check('overlaps_above_micrometre',sum(min(r['width'],r['height'])>1e-6 for r in pairs),0)
    # Sweep exact stored bounds to avoid double counting even subpixel slivers.
    boxes=[x['bounds'] for x in labels.values()]
    xx=sorted({v for l,d,r,u in boxes for v in (l,r)})
    pieces=[]
    for lo,hi in zip(xx,xx[1:]):
        last=-math.inf
        for d,u in sorted((d,u) for l,d,r,u in boxes if l<=lo and r>=hi):
            pieces.append((hi-lo)*max(0,u-max(d,last)))
            last=max(last,u)
    cp.checks['union_projected_m2']=math.fsum(pieces)
    cp.checks['largest_intersection_m2']=max(r['intersection_m2'] for r in pairs)
    mask=list(csv.DictReader((cp.old/cp.strict/'masks.csv').open()))
    for x in mask:
        a,b,_,d,e,_=labels[x['tile']]['transform'][:6]
        x['tile_eligible_m2']=abs(a*e-b*d)*int(x['pixels']) if x['label']!='255' and x['validity']=='1' else 0
    emit('label_area.csv',mask)
    print(cp.checks)

if __name__=='__main__':
    baseline=cp.sha(cp.reg)
    paths,_=cp.preflight()
    cp.out.mkdir(parents=True)
    errors=[]
    try: review(paths)
    except Exception as e:
        errors.append(type(e).__name__)
        raise
    finally:
        files={str(p):cp.sha(p) for p in cp.out.iterdir()}
        end=cp.now()
        row=dict(schema=1,stage='02',run_id=cp.rid,batch_id=cp.rid,scope='saved metadata inventory',platform=cp.platform.system(),device='cpu',runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=cp.sha(__file__),config_sha256=cp.sha(cp.cfg),status='FAILED' if errors else 'PARTIAL',errors=errors,artifacts=files)
        h=cp.save('receipt.json',dict(row,checks=cp.checks,seed=42,split='N/A',parent='20261224T112717Z_064e7dc83e',cpu_seconds=time.process_time()))
        files[str(cp.out/'receipt.json')]=h
        cp.require(cp.sha(cp.reg)==baseline,'writer')
        with cp.reg.open('a') as f: f.write(json.dumps(row)+'\n')
        cp.require(json.loads(cp.reg.read_text().splitlines()[-1])==row,'registry')
        print(cp.rid,h)
