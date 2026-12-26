"""Continuation B. Screen reference eligibility, no landmark fitting or export."""
import sys,json,csv,ast,hashlib,time,platform,resource
from pathlib import Path as P
from collections import defaultdict,Counter
sys.path[:0]=['04_src/geospatial']
import geometry_v1 as g
from checkpoint_v3 import check,require,read,save,sha,out,reg,rid,now
cp=g.cp
parent='20261226T133227Z_f8f37c7d49'
pin='d2253be0e327051200f7e42f5515f6da0931ba5f50d32e168c461d2df6b20531'
prev=out.parent/parent
def guard():
    q=prev/'receipt.json'
    require(sha(q)==pin,'Cell 7 receipt drift')
    row,=[x for x in map(json.loads,reg.read_text().splitlines()) if x['run_id']==parent]
    require(row['artifacts'][str(q)]==pin,'lineage')
    doc=read(q)
    for path,h in (doc['source']|row['artifacts']).items():require(sha(path)==h,'Cell 7 drift '+path)
    source=g.guard()
    source['04_src/geospatial/reference_v1.py']=sha(__file__)
    return source

def inputs():
    inventory=out.parent/'20261224T113301Z_856761113e/inventory.csv'
    by=defaultdict(dict)
    with inventory.open() as f:
        for r in csv.DictReader(f):
            key=r['layer'].split('_')[0]
            if key in ('s2l2a','cloudmask'): by[r['tile']][key]=r
    with (prev/'tile_links.csv').open() as f: links={v['tile']:v for v in csv.DictReader(f)}
    require(set(links)==set(by) and len(by)==47,'tile IDs')
    order=sorted(by,key=lambda t:(0 if t.startswith('EMSR712-10-') else 1,int(t.split('-')[-1])))
    return by,links,order

def audit():
    import numpy as np
    import rasterio,shapely,pyproj
    from shapely.geometry import shape,box
    from shapely.ops import transform,unary_union
    cp.runtime['shapely']=shapely.__version__
    project=pyproj.Transformer.from_crs(4326,32632,always_xy=True).transform
    by,links,order=inputs()
    m=read('02_data/manifests/verified_'+cp.strict+'.json')
    hashes={x['local_path']:x['publisher_sha256'] for x in m}
    footprints={}
    for f in sorted(prev.glob('S1A*.json')):
        d=read(f)
        require(d['status']=='MATCH' and d['footprint'],'missing footprint')
        geom=transform(project,shape(d['footprint']))
        require(geom.is_valid and not geom.is_empty,'geometry invalid')
        footprints[f.stem]=geom
    check('scenes',len(footprints),5)
    bounds={k:ast.literal_eval(by[k]['s2l2a']['bounds']) for k in order}
    rows=[]; grid=[]; spatial=[]; totalbytes=0
    # Prior displays in the four review figures, plus two Stage 01 whole-tile maps.
    viewed={'EMSR712-10-12':(384,384),'EMSR712-3-10':(539,65),
            'EMSR712-3-21':(768,120),'EMSR712-3-37':(384,384)}
    for i,t in enumerate(order):
        if i%10==0:print('Reference screening',i+1,'of 47',flush=True)
        area=t.rsplit('-',1)[0]
        subset=[b for k,b in bounds.items() if k.startswith(area+'-')]
        west=min(b[0] for b in subset);east=max(b[2] for b in subset)
        tile=box(*bounds[t])
        for phase in ('pre','post'):
            names=json.loads(links[t][phase+'_ids'])
            fractions={n:tile.intersection(footprints[n]).area/tile.area for n in names}
            union=unary_union([footprints[n] for n in names])
            spatial.append(dict(tile=t,phase=phase,ids=names,overlap=fractions,union_fraction=tile.intersection(union).area/tile.area,
                zero_overlap=any(v==0 for v in fractions.values()),seam='unknown' if len(names)>1 else 'single contributor'))
        sources={}
        for layer in ('s2l2a','cloudmask'):
            r=by[t][layer];p=P(r['path'])
            require(r['d10']=='True' and p.resolve()==P.cwd()/p and str(p) in hashes and sha(p)==hashes[str(p)],'optical input drift')
            totalbytes+=p.stat().st_size
            with rasterio.open(p) as ds:
                require(ds.shape==(1024,1024) and ds.crs.to_epsg()==32632 and list(ds.transform)==ast.literal_eval(r['transform']),'grid drift')
                sources[layer]=sorted(json.loads(ds.tags()['SOURCE_PRODUCTS']))
                if layer=='s2l2a':
                    valid=np.ones(ds.shape,bool)
                    for name in ('B02','B03','B04'):
                        idx=ds.descriptions.index(name)+1
                        valid &= (ds.read(idx)>0)&(ds.read_masks(idx)>0)
                else:
                    cloud=ds.read(1)
                    require(np.isin(cloud,[0,1,2,3,255]).all(),'cloud codes')
                    clear=(cloud==0)&(ds.read_masks(1)>0)
        times=sorted({s.split('_')[2] for s in sources['s2l2a']})
        usable=clear&valid
        rows.append(dict(tile=t,source_ids=sources,times=times,source_sets_agree=sources['s2l2a']==sources['cloudmask'],
            clear_valid=int(usable.sum()),rgb_missing=int((~valid).sum()),cloud_codes={str(k):int((cloud==k).sum()) for k in [0,1,2,3,255]},
            independent_geolocation='UNVERIFIED',per_pixel_source='UNVERIFIED',second_blind_measurement='unavailable'))
        for y in range(0,1024,256):
            for x in range(0,1024,256):
                seen=t in ('EMSR712-10-0','EMSR712-3-9')
                if t in viewed:
                    a,b=viewed[t]
                    seen |= abs(y-a)<256 and abs(x-b)<256
                center=bounds[t][0]+(x+128)*10
                n=int(usable[y:y+256,x:x+256].sum())
                reasons=['independence and local uncertainty unverified','no second blind localization']
                if seen: reasons.append('prior visual exposure')
                if n==0: reasons.append('no clear RGB')
                if len(times)!=1: reasons.append('no unique timestamp')
                if sources['s2l2a']!=sources['cloudmask']:reasons.append('cloud provenance mismatch')
                grid.append(dict(tile=t,row=y+128,column=x+128,sector=1+int(3*(center-west)/(east-west)),clear_valid=n,
                    status='screened metadata and support only',feature_examined=False,reasons=reasons))
    g.table('footprints.csv',spatial)
    g.table('optical.csv',rows)
    g.table('sampling_frame.csv',grid)
    cp.runtime['hashed_input_bytes']=totalbytes
    check('grid_cells',len(grid),752)
    check('tile_dates',len(spatial),94)
    check('clear_count',sum(z['clear_valid'] for z in rows),sum(z['clear_valid'] for z in grid))
    print('Tile dates with multiple sources:',sum(len(z['ids'])>1 for z in spatial))
    print('Source links with zero intersection:',sum(v==0 for z in spatial for v in z['overlap'].values()))
    print('Optical / cloud source-set mismatches:',sum(not z['source_sets_agree'] for z in rows))
    for a in ('EMSR712-10-','EMSR712-3-'):
        cells=[z for z in grid if z['tile'].startswith(a)]
        print(a,'cells',len(cells),'any clear RGB',sum(z['clear_valid']>0 for z in cells),'prior exposure',sum('prior visual exposure' in z['reasons'] for z in cells))
    save('screen.json',dict(absolute='UNVERIFIED',relative='INCONCLUSIVE',terrain_reference='UNVERIFIED',
         radar_reference='UNVERIFIED',radar_radar='no independent blinded picks',accepted_sites=0,accepted_blocks=0,
         residuals=None,bootstrap=None,reason='No independent localization or bounded systematic reference uncertainty. No landmark picks attempted. No cells cleared by cloud screening alone.',
         native_RGB='B02 B03 B04 nominal 10 m, distributed mosaic lineage unresolved',cloud='OmniCloudMask 0 clear, exclude missing RGB or masked pixels',
         footprint_method='catalogue polygon vertices projected to UTM 32N, approximate intersection only, not seam location'))
    print('Physical correspondence INCONCLUSIVE. No landmark offsets estimated.')
    check('no_disjoint_sources',sum(z['zero_overlap'] for z in spatial),0)

if __name__=='__main__':
    require(cp.live,'Colab CPU only')
    baseline=sha(reg)
    source=guard()
    out.mkdir(parents=True)
    errors=[]
    try:audit()
    except Exception as exc:
        errors.append(type(exc).__name__)
        raise
    finally:
        files={str(p):sha(p) for p in out.iterdir() if p.is_file()}
        end=now()
        cp.runtime.update(cpu_seconds=time.process_time(),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,output_bytes=sum(P(k).stat().st_size for k in files))
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,parent=parent,scope='B footprint and reference eligibility only',device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(g.protocol),status='FAILED' if errors else 'PARTIAL',errors=errors,artifacts=files,seed=42,split='N/A')
        h=save('receipt.json',dict(row,source=source,checks=cp.checks,parent_sha256=pin))
        files[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'concurrent writer')
        with reg.open('a') as f:f.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,row['status'],h)
