"""C. Aggregate diagnostics only. Inputs frozen before target access."""
import sys,json,csv,hashlib,time,platform,resource
from pathlib import Path as P
from collections import defaultdict,Counter
sys.path[:0]=['04_src/geospatial','tests/scientific']
import reference_v1 as ref
from checkpoint_v3 import check,require,read,save,sha,out,reg,rid,now
cp=ref.cp
g=ref.g
parent='20261226T133626Z_e09565f2c0'
pin='b62f91abd95100bd7a59c8ebfc3c16c80ed9e12db5eae2c191009f2ab87e199a'
prior={parent:pin,'20261226T133924Z_2b191993d5':'880ea3d9f2cad92a3919e6340b4dff89cf82ea6e1a54db1e869ce2cdb2a10361','20261226T133925Z_4a1f35b74e':'7c652dd2ac9b1774c85d6a92814fb5ca43d381cfc6b478923ca59525bfe156b4'}
def guard():
    source=ref.guard()
    registry={a['run_id']:a for a in map(json.loads,reg.read_text().splitlines())}
    for k,h in prior.items():
        p=out.parent/k/'receipt.json'
        require(k in registry and sha(p)==h==registry[k]['artifacts'][str(p)],'wait for Drive sync '+k)
        doc=read(p)
        for path,digest in (doc['source']|doc['artifacts']).items(): require(sha(path)==digest,'drift '+path)
        source.update(doc['source'])
    source['04_src/geospatial/coverage_v1.py']=sha(__file__)
    return source

def audit():
    import numpy as np
    import scipy,rasterio
    from scipy import ndimage
    from support_v1 import BANDS,scenarios,hashes,summaries,clusters
    from test_support_cont_v2 import test_scenarios
    cp.runtime['scipy']=scipy.__version__
    require(__debug__,'assertions disabled')
    test_scenarios()
    check('synthetic','PASS','PASS')
    _,links,order=ref.inputs()
    files=defaultdict(dict)
    for v in read('02_data/manifests/verified_'+cp.strict+'.json'):
        p=P(v['local_path'])
        if p.parent.name not in ('label','validity','s1grd','dem'):continue
        tile,k=p.stem.split('_',1)
        files[tile][k.split('_20')[0]]=(p,v['publisher_sha256'])
    check('paths',set(files)==set(order) and all(len(v)==5 for v in files.values()),True)
    cp.runtime['bytes_hashed']=0
    def open_verified(t,k):
        p,h=files[t][k]
        require(p.resolve()==P.cwd()/p and sha(p)==h,'digest '+p.name)
        cp.runtime['bytes_hashed']+=p.stat().st_size
        return rasterio.open(p)
    frozen={};tails=[];parts=[];states={};rows=[];patterns=[];conflicts=[];tot=Counter()
    for i,t in enumerate(order):
        if i%10==0:print('Input masks',i+1,'of 47',flush=True)
        bits=np.zeros((1024,1024),np.uint8)
        native=bits.copy();zero=bits.copy()
        with open_verified(t,'dem') as ds:
            dem=np.isfinite(ds.read(1))&(ds.read_masks(1)>0)
        for phase in ('pre','post'):
            names=json.loads(links[t][phase+'_ids'])
            with open_verified(t,'s1grd_'+phase) as ds:
                require(ds.descriptions==('VV','VH') and ds.dtypes==('float32','float32'),'bands')
                for idx,pol in enumerate(ds.descriptions,1):
                    k=phase+'_'+pol
                    bit=1<<BANDS.index(k)
                    a=ds.read(idx)
                    valid=ds.read_masks(idx)>0
                    finite=np.isfinite(a)
                    ok=valid&finite&(a>0)
                    z=a==0
                    bits[~ok]|=bit
                    native[~valid]|=bit
                    zero[z&valid]|=bit
                    tot['zeros']+=int(z.sum());tot['nonfinite']+=int((~finite).sum())
                    vals=a[ok]
                    require(vals.size>0,'empty band')
                    q=np.quantile(vals,[.999,.9999])
                    peak=float(vals.max())
                    y,x=np.unravel_index(np.argmax(np.where(ok,a,-np.inf)),a.shape)
                    neighbors=ndimage.binary_dilation(z,structure=np.ones((3,3),bool))&ok
                    quantized=int(np.count_nonzero((vals.view(np.uint32)&8191)==0))
                    tails.append(dict(tile=t,band=k,products=names,multiple=len(names)>1,positive=int(vals.size),zeros=int(z.sum()),
                        zero_native_invalid=int((z&~valid).sum()),nonfinite=int((~finite).sum()),negative=int((finite&(a<0)).sum()),
                        positive_low13bits_zero=quantized,neighbor_n=int(neighbors.sum()),neighbor_median=float(np.median(a[neighbors])) if neighbors.any() else None,
                        positive_median=float(np.median(vals)),q999=float(q[0]),q9999=float(q[1]),maximum=peak,row=int(y),col=int(x),
                        north=int(z[0].sum()),south=int(z[-1].sum()),west=int(z[:,0].sum()),east=int(z[:,-1].sum()),**clusters(z)))
                    if t=='EMSR712-3-10' and k=='post_VV':check('peak',[peak,float(a[667,193])],[15928.,15928.])
        tot['unique']+=int((bits!=0).sum())
        masks=scenarios(bits,native,zero,dem)
        frozen[t]=hashes(t,masks)
        # Keep only transient per-tile diagnostic flags. No imagery or feature arrays are cached.
        states[t]=(bits,native,zero,dem)
        rows.extend(summaries(t,masks))
    check('invalid_counts',[tot['zeros'],tot['nonfinite'],tot['unique']],[72382,2,72193])
    check('maximum',max(x['maximum'] for x in tails),15928.)
    save('input_hashes.json',frozen)
    g.table('signals.csv',tails)
    print('Input hashes frozen before target reads',flush=True)
    rng=np.random.default_rng(42)
    for i,t in enumerate(order):
        if i%10==0:print('Target cross',i+1,'of 47',flush=True)
        state=states.pop(t)
        bits,native,zero,dem=state
        masks=scenarios(*state)
        require(hashes(t,masks)==frozen[t],'target absent')
        with open_verified(t,'label') as ds:y=ds.read(1)
        with open_verified(t,'validity') as ds:v=ds.read(1)
        def with_targets(labels,validity):
            m=scenarios(*state)
            require(hashes(t,m)==frozen[t],'input hash drift')
            return list(summaries(t,m,labels,validity))
        actual=with_targets(y,v)
        perm=rng.permutation(y.size)
        yp=y.ravel()[perm].reshape(y.shape);vp=v.ravel()[perm].reshape(v.shape)
        permuted=scenarios(*state)
        # Exercise the same scoring operation on a jointly shuffled target and validity pair.
        require(not np.array_equal(y,yp) or np.unique(y).size==1,'permutation')
        shuffle_score=permuted['common']&(yp!=255)&(vp==1)
        require(hashes(t,permuted)==frozen[t],'permutation changed support')
        paired=(bits==0)&dem
        require(np.array_equal(paired,masks['common']),'paired drift')
        parts.append(dict(tile=t,absent=True,original=True,permuted=True,paired_difference=int(np.count_nonzero(paired!=masks['common'])),permuted_score_count=int(shuffle_score.sum())))
        rows.extend(actual)
        mismatch=(y==255)==(v==1)
        for u,w in np.argwhere(mismatch):
            conflicts.append(dict(tile=t,row=int(u),col=int(w),label=int(y[u,w]),validity=int(v[u,w]),invalid_bits=int(bits[u,w])))
        keys=y.astype('int32')*64+v.astype('int32')*32+bits.astype('int32')+16*(~dem).astype('int32')
        for n,count in enumerate(np.bincount(keys.ravel())):
            if count:patterns.append(dict(tile=t,label=n//64,validity=(n//32)%2,invalid_bits=n%32,n=int(count)))
    check('discord',dict(Counter(a['tile'] for a in conflicts)),{'EMSR712-3-21':1,'EMSR712-3-23':16})
    check('disjoint',sum(a['n'] for a in patterns),49283072)
    check('no_leakage',len(parts),47)
    check('paired_difference',sum(a['paired_difference'] for a in parts),0)
    groups=defaultdict(Counter)
    for a in rows:
        for area in ('all',a['area']):
            acc=groups[area,a['group'],a['scenario']]
            for k in ('n','lost','retained','recovered','additional_loss','components','border5'):
                acc[k]+=a[k]
            acc['largest']=max(acc['largest'],a['largest'])
    summary=[]
    for (area,group,scenario),a in sorted(groups.items()):
        n=a['n']
        summary.append(dict(area=area,group=group,scenario=scenario,**a,
          loss_pct=100*a['lost']/n if n else None,delta_retained_pp=100*(a['recovered']-a['additional_loss'])/n if n else None))
    check('rows',len(rows),47*18*5)
    g.table('coverage.csv',rows)
    g.table('summary.csv',summary)
    g.table('combinations.csv',patterns)
    g.table('conflicts.csv',conflicts)
    g.table('invariance.csv',parts)
    c=groups['all','eligible','common']
    check('common',[c[k] for k in ('n','lost','retained')],[30158841,54331,30104510])
    check('classes',[groups['all',k,'common']['lost'] for k in ('0','1','2')],[15785,26895,11651])
    check('areas',[groups[k,'2','common']['lost'] for k in ('EMSR712-10','EMSR712-3')],[10563,1088])
    for k in ['pre','post','four','common','nonnegative']+['omit_'+b for b in BANDS]:
        a=groups['all','eligible',k]
        print(k,'eligible lost',a['lost'],'flood lost',groups['all','2',k]['lost'])
    print('Target invariance 47/47. Paired pre-slope difference 0. Slope pending D18.')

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
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,parent=parent,scope='C signal and support before slope',device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(g.protocol),status='FAILED' if errors else 'PARTIAL',errors=errors,artifacts=files,seed=42,split='N/A')
        h=save('receipt.json',dict(row,source=source,checks=cp.checks,parent_sha256=pin,dependencies=prior))
        files[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'concurrent writer')
        with reg.open('a') as f:f.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,row['status'],h)
