"""D18 private DSM diagnostics. No derivative arrays written."""
import sys,json,csv,hashlib,time,platform,resource,ast,itertools
from pathlib import Path as P
from collections import defaultdict,Counter
sys.path[:0]=['04_src/geospatial','tests/scientific']
import coverage_v1 as c
from checkpoint_v3 import check,require,read,save,sha,out,reg,rid,now
cp=c.cp
g=c.g
parent='20261226T134211Z_7b7b476922'
pin='61cc0d84d25b05e52aa26205fad5ad1e1afd8288792b44d8ab9f9a23fa0b0de4'
base=out.parent/parent
prior={parent:pin}
def guard():
    source=c.guard()
    p=base/'receipt.json'
    row,=[x for x in map(json.loads,reg.read_text().splitlines()) if x['run_id']==parent]
    require(sha(p)==pin==row['artifacts'][str(p)],'Cell 9 record')
    for path,h in (read(p)['source']|row['artifacts']).items(): require(sha(path)==h,'Cell 9 drift '+path)
    for path in ['04_src/geospatial/terrain_v1.py','04_src/geospatial/terrain_math_v1.py','tests/scientific/test_d18_v1.py']:
        source[path]=sha(path)
    return source

def audit():
    import numpy as np
    import scipy,rasterio
    from scipy.ndimage import binary_erosion
    from terrain_math_v1 import steps,relation,derivative,quant
    from test_d18_v1 import controls
    from support_v1 import hashes,summaries
    cp.runtime.update(scipy=scipy.__version__,bytes_hashed=0)
    tests=controls()
    save('controls.json',tests)
    check('controls',sum(tests.values()),14)
    print('Synthetic terrain controls 14/14',flush=True)
    evidence=read(out.parent/g.parent/'evidence.json')
    def verified(path):
        p=out.parent/path
        require(sha(p)==evidence[str(p)],'history '+path)
        return p
    doc=P('02_data/metadata')/(cp.rev+'_README.md.bin')
    line=next(x for x in doc.read_text().splitlines() if x.startswith('| `dem`'))
    check('documented_metres','GLO-30 elevation in metres' in line and '30 m onto the 10 m' in line,True)
    save('provenance.json',dict(card_sha256=sha(doc),revision=cp.rev,source='COP-DEM-GLO-30-F edited surface, EGM2008 at source, vegetation, structures and water editing possible',units='metres per pinned publisher card',distributed_vertical_datum='UNVERIFIED',kernel='UNVERIFIED',halo='none, continuity unverified',url='https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM',quantiles=[.5,.9,.99,1],signed='east minus west or south minus north'))
    grids=read(verified('20261224T113531Z_ba0373c8d1/grids.json'))
    with verified('20261224T113301Z_856761113e/inventory.csv').open() as f:
        inv={x['tile']:x for x in csv.DictReader(f) if x['layer']=='dem'}
    check('D10',sorted(x['tile'] for x in grids if x['layer']=='dem' and x['label']['d10'] and x['radar']['d10']),sorted(inv))
    check('tile_count',len(inv),47)
    files=defaultdict(dict)
    for v in read('02_data/manifests/verified_'+cp.strict+'.json'):
        p=P(v['local_path'])
        if p.parent.name in ('dem','label','validity'):
            t=p.name.split('_')[0]
            files[t][p.parent.name]=(p,v['publisher_sha256'])
    def opened(t,k):
        p,h=files[t][k]
        require(p.resolve()==P.cwd()/p and sha(p)==h,'payload drift')
        cp.runtime['bytes_hashed']+=p.stat().st_size
        return rasterio.open(p)
    bounds={};strips={};spacing={};attributes={}
    for t in sorted(inv):
        with opened(t,'dem') as ds:
            tr=ds.transform
            require(ds.crs.to_epsg()==32632 and ds.crs.linear_units in ('metre','meter') and ds.shape==(1024,1024) and list(tr)==ast.literal_eval(inv[t]['transform']),'grid')
            require(abs(tr.a-10)<1e-9 and abs(tr.e+10)<1e-9 and tr.b==tr.d==0,'spacing')
            require(ds.units[0] in (None,'','metre','m','metres','meter','meters') and ds.scales[0]==1 and ds.offsets[0]==0,'vertical units')
            attributes[t]=dict(units=list(ds.units),tags=ds.tags(),band=ds.tags(1),spacing=[tr.a,-tr.e])
            bounds[t]=tuple(ds.bounds);spacing[t]=(tr.a,-tr.e)
            z=ds.read(1,masked=True).astype('float64').filled(np.nan)
            strips[t]={'W':z[:,:6].copy(),'E':z[:,-6:].copy(),'N':z[:6].T.copy(),'S':z[-6:].T.copy()}
    save('tags.json',attributes)
    pairs=[];seams=[];unresolved=[]
    for a,b in itertools.combinations(sorted(bounds),2):
        u,v=bounds[a],bounds[b]
        kind,x,y=relation(u,v)
        pairs.append(dict(a=a,b=b,kind=kind,x_overlap_m=x,y_overlap_m=y,gap_m=max(0,-x,-y),spacing_a=spacing[a],spacing_b=spacing[b]))
        if kind=='overlap': unresolved.append([a,b,kind])
        if kind not in ('EW','NS'):continue
        if kind=='EW':
            if u[0]>v[0]:a,b=b,a
            first,second='E','W';span=y
            starts=[-bounds[t][3] for t in (a,b)]
        else:
            if u[3]<v[3]:a,b=b,a
            first,second='S','N';span=x
            starts=[bounds[t][0] for t in (a,b)]
        delta=starts[1]-starts[0]
        shift=round(delta/10)
        if abs(shift*10-delta)>1e-6:
            unresolved.append([a,b,'off lattice']);continue
        n=1024-abs(shift)
        require(n>0 and abs(n*10-span)<=1e-6,'span')
        i,j=max(0,shift),max(0,-shift)
        result=steps(strips[a][first][i:i+n],strips[b][second][j:j+n])
        seams.append(dict(a=a,b=b,kind=kind,span_m=span,**result))
    check('pairs',len(pairs),1081)
    g.table('pairs.csv',pairs)
    save('seams.json',dict(edges=seams,unresolved=unresolved))
    print('Pairs',dict(Counter(p['kind'] for p in pairs)),'edges reviewed',len(seams),'flagged',sum(s['flag'] is True for s in seams),flush=True)
    check('geometric_exceptions',len(unresolved),0)
    require(all(s['flag'] is not None for s in seams),'insufficient edge evidence')
    # Separate no-halo tile interiors. Edge flags are retained for review, never used to edit pixels.
    excluded=defaultdict(list)
    with verified('20261224T113910Z_8e5a7a55ec/anomalies.csv').open() as f:
        for a in csv.DictReader(f):
            if int(a['invalid_bits']):excluded[a['tile']].append((int(a['row']),int(a['col'])))
    old=read(base/'input_hashes.json')
    def common(t):
        m=np.ones((1024,1024),bool)
        for y,x in excluded[t]:m[y,x]=False
        require(hashes(t,{'common':m})['common']==old[t]['common'],'prior support mismatch')
        return m
    stats=[];frozen={};validity={}
    for t in sorted(inv):
        with opened(t,'dem') as ds:z=ds.read(1,masked=True).astype('float64').filled(np.nan)
        dx,dy=spacing[t]
        _,_,s=derivative(z,dx,dy)
        ok=binary_erosion(np.isfinite(z),structure=np.ones((3,3),bool),border_value=0)
        require(np.array_equal(ok,np.isfinite(s)) and np.all((s[ok]>=0)&(s[ok]<90)),'slope')
        # Independent gradient on common interiors only.
        ref=np.degrees(np.arctan(np.hypot((z[1:-1,2:]-z[1:-1,:-2])/(2*dx),(z[2:,1:-1]-z[:-2,1:-1])/(2*dy))))
        error=float(np.max(np.abs(ref[ok[1:-1,1:-1]]-s[ok])))
        require(error<=1e-6,'interior')
        stats.append(dict(tile=t,supported=int(ok.sum()),excluded=int((~ok).sum()),border=4092,interior_invalid=int((~ok[1:-1,1:-1]).sum()),degrees=quant(s),interior_error=error))
        validity[t]=np.packbits(ok)
        m=common(t)
        frozen[t]=hashes(t,{'common':m,'slope_only':ok,'with_slope':m&ok})
        del z,s,ref
    save('support_hashes.json',frozen)
    g.table('slope_stats.csv',stats)
    print('47 DSM interiors tested. Support hashes frozen before targets.',flush=True)
    results=[];rng=np.random.default_rng(42)
    for t in sorted(inv):
        ok=np.unpackbits(validity.pop(t)).reshape(1024,1024).astype(bool)
        def inputs():
            m=common(t)
            return {'common':m,'slope_only':ok,'with_slope':ok&m}
        masks=inputs()
        require(hashes(t,masks)==frozen[t],'absent')
        results.extend(summaries(t,masks))
        with opened(t,'label') as ds:y=ds.read(1)
        with opened(t,'validity') as ds:v=ds.read(1)
        for perm in (False,True):
            if perm:
                idx=rng.permutation(y.size)
                y=y.ravel()[idx].reshape(y.shape);v=v.ravel()[idx].reshape(v.shape)
            masks=inputs()
            cross=list(summaries(t,masks,y,v))
            require(hashes(t,masks)==frozen[t],'leakage')
            require(np.array_equal(masks['with_slope'],masks['common']&ok),'paired')
            if not perm:results.extend(cross)
    g.table('post_slope.csv',results)
    totals=defaultdict(Counter)
    for a in results:
        for area in ('all',a['area']):
            q=totals[area,a['group'],a['scenario']]
            for k in ('n','retained','lost','recovered','additional_loss','border5','components'):q[k]+=a[k]
    summary=[dict(area=k,group=j,scenario=s,**v,delta_pp=100*(v['recovered']-v['additional_loss'])/v['n'] if v['n'] else None) for (k,j,s),v in totals.items()]
    g.table('post_summary.csv',summary)
    check('prior_eligible',totals['all','eligible','common']['retained'],30104510)
    check('slope_recovered',totals['all','input','with_slope']['recovered'],0)
    check('mask_checks',len(results),705)
    for name in ('input','eligible','0','1','2'):
        q=totals['all',name,'with_slope']
        print(name,'additional excluded',q['additional_loss'],'retained',q['retained'])
    print('Halo withheld. No real derivative saved.')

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
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,parent=parent,scope='D18 seam audit, conditional DSM-only slope and support accounting',device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(g.protocol),status='FAILED' if errors else 'PARTIAL',errors=errors,artifacts=files,seed=42,split='N/A')
        h=save('receipt.json',dict(row,source=source,checks=cp.checks,parent_sha256=pin,dependencies=prior))
        files[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'concurrent writer')
        with reg.open('a') as f:f.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,row['status'],h)
