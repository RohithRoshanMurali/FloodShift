"""Run from FloodShift root with python3.12 -B. CPU, private, DRAFT only."""
import csv,json,sys,hashlib,time,platform,uuid,traceback,resource,math
from pathlib import Path as P
from collections import Counter,defaultdict
from itertools import combinations
from datetime import datetime,timezone
import numpy as np
sys.path.insert(0,'04_src/data')
from final02_data_v1 import targets,cut

def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(b,msg):
    if not b:raise ValueError(msg)
def table(p,rows):
    with p.open('x') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def save(p,obj):
    with p.open('x') as f:json.dump(obj,f,indent=2,sort_keys=True)
def now():return datetime.now(timezone.utc)
reg=P('06_experiments/experiment_registry.jsonl')
cfg=P('05_configs/stage03a_v1.json')
C=json.loads(cfg.read_text())
old=reg.read_bytes()
records=list(map(json.loads,old.splitlines()))
check(P.cwd().name=='FloodShift' and hashlib.sha256(b''.join(old.splitlines(True)[:31])).hexdigest()==C['registry_prefix_sha256'],'root/registry')
check(len(set(r['run_id'] for r in records))==len(records) and old.endswith(b'\n'),'registry')
check(sha(cfg)=='cf13f80eea916c17532344a59ddc0898c0eaaac324724052435cea0036d26005','config')
start=now()
cpu=time.process_time()
rid=start.strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:10]
print(rid,flush=True)
A=P('11_verification/audit_reports')
M=A/'stage01/20261224T110203Z_ba565f191a'
pilot,scale=[r['run_id'] for r in records[29:31]]
W=P('02_data/manifests/windows_'+scale+'.json')
audit=A/'stage03'/rid
out=P('08_results/development/stage03a')/rid
fig=P('09_figures/stage03a')/rid
draft=W.parent/'stage03a'/rid
dirs=[audit,out,fig,draft]
for d in dirs:d.mkdir(parents=True)
inputs={}
def verify():
    pins={str(M/'receipt.json'):'3ee0fa46b0606d728dce46ad17c59be479c1590c619a58de3349dff8f9e0fe66',
          str(W):'d3713239b5d1e5e977f6cd853e4ceb57bb5991cc2dfc78b159a6b4093219fc8a',
          str(A/'stage02'/scale/'receipt.json'):'c23ce320eddd0de144a33d07537135c4e0e639478920774268f62a50490b3bf7',
          str(A/'stage02'/pilot/'receipt.json'):'3ec7905667e0a1274751855798f5078b684551ed5fa7f1c31303286ff3573493'}
    for r in records[:31]:
        for k,h in r['artifacts'].items():
            if k.startswith(('02_data/metadata/',str(M)+'/')) or r in records[29:31]:
                check(sha(k)==h==pins.get(k,h),k)
                inputs[k]=h
    check(pins.items()<=inputs.items(),'pins')
    for k in pins:
        if k.endswith('receipt.json'):check(json.load(open(k))['dataset_revision']==C['revision'],k)
    save(audit/'verified.json',inputs)
    w=json.loads(W.read_text())
    check(len(w)==len({r['id'] for r in w})==752 and len({r['tile'] for r in w})==47,'windows')
    for r in w:
        check(r['event_id']=='EMSR712' and r['tile'].startswith('EMSR712-') and r['parent']==pilot and r['stack_dir'] in [f"02_data/processed/stage02/{owner}/{r['tile']}" for owner in (pilot,scale)],'exposure')
    return w

def utm(pt,crs):
    # WGS84 forward transverse Mercator series. Diagnostic only.
    lon,lat=pt
    code=int(crs.split(':')[1])
    zone=code%100
    check(code//100 in [326,327] and 1<=zone<=60 and abs(lat)<84 and abs(lon)<=180,'bounds')
    p=math.radians(lat)
    e=.0066943799901413165
    u=e/(1-e)
    t=math.tan(p)**2
    c=u*math.cos(p)**2
    a=math.cos(p)*math.radians(lon-6*zone+183)
    n=6378137/math.sqrt(1-e*math.sin(p)**2)
    m=6378137*((1-e/4-3*e**2/64-5*e**3/256)*p-(3*e/8+3*e**2/32+45*e**3/1024)*math.sin(2*p)+(15*e**2/256+45*e**3/1024)*math.sin(4*p)-35*e**3/3072*math.sin(6*p))
    x=500000+.9996*n*(a+(1-t+c)*a**3/6+(5-18*t+t*t+72*c-58*u)*a**5/120)
    y=(10000000 if code//100==327 else 0)+.9996*(m+n*math.tan(p)*(a*a/2+(5-t+9*c+4*c*c)*a**4/24+(61-58*t+t*t+600*c-330*u)*a**6/720))
    return x,y

def edges(p):return zip(p,p[1:]+p[:1])
def side(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def topology(p,q):
    touch=False
    for s,o in [(p,q),(q,p)]:
        for a,b in edges(s):
            v=min(side(a,b,c) for c in o)
            if v>0:return None
            touch |= v==0
    return 'touch' if touch else 'duplicate' if set(p)==set(q) else 'overlap'

def key(r):return '-'.join(r[k] for k in ['event_id','tile_id','bbox_id'])
def part(r):return r['catalog']+'/'+r['split']
def metadata(w):
    R=list(map(json.loads,(M/'metadata.jsonl').read_text().splitlines()))
    check(all(set(r)==set(C['fields'].split()) for r in R),'fields')
    groups=defaultdict(list)
    prod=defaultdict(set)
    sar=[]
    centers=[]
    boxes=[]
    polys=[]
    cr=[]
    grid={r['tile']:r['affine'] for r in w if r['row']==r['col']==0}
    for i,r in enumerate(R):
        e=r['event_id']
        groups[e].append(i)
        s=set(r['s1_pre_products']+r['s1_post_products'])
        sar.append(s)
        for v in s.union(r['s2_pre_products']):prod[v].add(e)
        from decimal import Decimal
        pp=[tuple(int(Decimal(x)*10**12) for x in pair.split()) for pair in r['wkt'][10:-2].split(',')]
        check(len(pp)==5 and pp[0]==pp[-1],'ring')
        p=pp[:4]
        if side(*p[:3])>0:p.reverse()
        check(all(side(p[j-2],p[j-1],p[j])<0 for j in range(4)),'convex')
        polys.append(p)
        x,y=zip(*p)
        boxes.append((min(x),max(x),min(y),max(y)))
        centers.append([sum(x)/4e12,sum(y)/4e12])
        xy=[utm((a/1e12,b/1e12),r['utm_crs']) for a,b in p]
        err=max(abs(math.dist(a,b)-10240) for a,b in edges(xy))
        res=0
        if key(r) in grid:
            _,_,l,_,_,t=grid[key(r)]
            res=max(min(math.dist(pt,(l+dx,t-dy)) for dx in (0,10240) for dy in (0,10240)) for pt in xy)
        cr.append(dict(key=key(r),crs=r['utm_crs'],side_error_m=err,anchor_error_m=res if key(r) in grid else ''))
    table(out/'crs.csv',cr)
    print('max errors',max(a['side_error_m'] for a in cr),max(a['anchor_error_m'] or 0 for a in cr),flush=True)
    check(all(max(a['side_error_m'],a['anchor_error_m'] or 0)<=2 for a in cr),'CRS screen')
    events=sorted(groups)
    countries={e:set().union(*(R[i]['countries_set'] for i in ids)) for e,ids in groups.items()}
    splits={e:{R[i]['split'] for i in ids} for e,ids in groups.items()}
    dates={e:sorted(datetime.fromisoformat(R[i]['event_time']) for i in ids) for e,ids in groups.items()}
    held={r['event_id'] for r in R if r['catalog'].endswith('heldout')}
    totals=[len(R),len(set(map(key,R))),len(events),len({(r['event_id'],r['tile_id']) for r in R}),len(set.union(*countries.values())),sum(len(s)>1 for s in splits.values()),sum({'train','test'}<=s for s in splits.values()),len(held)]
    check(totals==[12236,12236,219,964,65,50,41,9],'totals')
    check({key(r) for r in R if r['event_id']=='EMSR712'}>=set(grid),'sample')
    table(draft/'exposure.csv',[dict(event=e,status=C['exposure'].get(e,C['exposure']['*']),pixels='47 manifest only' if e=='EMSR712' else 'denied') for e in events])
    hit={}
    active=[]
    for i in sorted(range(len(R)),key=lambda i:boxes[i][0]):
        l,h,b,t=boxes[i]
        active=[j for j in active if boxes[j][1]>=l]
        for j in active:
            if boxes[j][2]>t or boxes[j][3]<b:continue
            typ=topology(polys[i],polys[j])
            if typ:hit[tuple(sorted((i,j)))]=typ
        active.append(i)
    previous={(int(r['i']),int(r['j'])):('touch' if r['touches']=='True' else 'duplicate' if r['equal']=='True' else 'overlap') for r in csv.DictReader(open(M/'intersections.csv'))}
    delta=[dict(i=i,j=j,before=previous.get((i,j)),after=hit.get((i,j))) for i,j in sorted(hit.keys()|previous.keys()) if hit.get((i,j))!=previous.get((i,j))]
    save(audit/'topology_delta.json',delta)
    pts=defaultdict(Counter)
    links=defaultdict(list)
    for v,es in sorted(prod.items()):
        for pair in combinations(sorted(es),2):links[pair].append(v)
    tiles=[]
    for (i,j),typ in sorted(hit.items()):
        a,b=R[i],R[j]
        pair=tuple(sorted([a['event_id'],b['event_id']]))
        cross=part(a)!=part(b)
        shared=sorted(sar[i]&sar[j])
        if pair[0]!=pair[1]:pts[pair][typ]+=1
        tiles.append(dict(i=i,j=j,left=key(a),right=key(b),relation=typ,cross_event=pair[0]!=pair[1],cross_partition=cross,partition1=part(a),partition2=part(b),S1=' '.join(shared)))
    table(out/'tile_edges.csv',tiles)
    pos=[r for r in tiles if r['cross_event'] and r['relation']!='touch']
    summary=dict(totals=totals,partitions=Counter(map(part,R)),delta=len(delta),positive=len(pos),pairs=sum(bool(c['duplicate']+c['overlap']) for c in pts.values()),cross=sum(r['cross_partition'] for r in pos),cross_equal=sum(r['cross_partition'] and r['relation']=='duplicate' for r in pos),shared_s1=sum(bool(r['S1']) for r in pos),products=sum(len(es)>1 for es in prod.values()),relations=Counter(r['relation'] for r in tiles if r['cross_event']))
    print(summary,flush=True)
    save(out/'metadata.json',summary)
    check([summary[k] for k in ['positive','pairs','cross','cross_equal','shared_s1']]==[1864,118,266,245,239],'prior overlap')
    blocked=set(C['exposure'])-{'*'}
    ledger=[]
    coords=np.radians(centers)
    for a,b in combinations(events,2):
        gap=max(0,(max(dates[a][0],dates[b][0])-min(dates[a][-1],dates[b][-1])).total_seconds()/86400)
        c=pts[a,b]
        km=''
        reasons=[]
        if gap<=14:
            x,y=coords[groups[a]].T
            u,v=coords[groups[b]].T
            d=np.sin((y[:,None]-v)/2)**2+np.cos(y[:,None])*np.cos(v)*np.sin((x[:,None]-u)/2)**2
            km=12742*math.asin(math.sqrt(d.min()))
            if km<=500 or countries[a]&countries[b]:reasons.append('possible incident')
        if c:reasons.append('ground')
        if links[a,b]:reasons.append('product')
        if {a,b}=={'EMSR712','EMSR713'}:reasons.append('prior hold')
        if reasons:blocked.update([a,b])
        ledger.append(dict(a=a,b=b,gap_days=gap,nearest_km_if_close=km,common_country='|'.join(sorted(countries[a]&countries[b])),touch=c['touch'],duplicate=c['duplicate'],overlap=c['overlap'],products=' '.join(links[a,b]),block='|'.join(reasons)))
    rows=[]
    for e in events:
        sub=[R[i] for i in groups[e]]
        row=dict(event=e,tiles=len(sub),areas=len(set(r['tile_id'] for r in sub)),countries='|'.join(sorted(countries[e])),regions='|'.join(sorted(set().union(*(r['macro_areas_set'] for r in sub)))),first=str(dates[e][0]),last=str(dates[e][-1]),splits='|'.join(sorted(splits[e])),additional=e in held,status='development only' if e=='EMSR712' else 'quarantine' if e in blocked else 'unverified singleton')
        rows.append(row)
    table(draft/'groups_DRAFT.csv',rows)
    pool=sorted(set(events)-blocked-held,key=lambda e:hashlib.sha256(('D03A'+e).encode()).digest())
    for size in [30,60]:
        chosen=['EMSR712']+pool[:size-1]
        n=round(len(chosen)/5)
        role={e:('quarantine' if e in blocked else 'chronology reserve' if e in held else 'protected') for e in events}
        for i,e in enumerate(chosen):role[e]='dev' if i<len(chosen)-2*n else 'validation' if i<len(chosen)-n else 'test'
        table(draft/f'roles_{size}_DRAFT.csv',[dict(**r,proposal=role[r['event']]) for r in rows])
        print(size,Counter(role.values()),flush=True)
        for r in ledger:
            a,b=r['a'],r['b']
            r['roles'+str(size)]=role[a]+'/'+role[b]
            if a in chosen and b in chosen:check(not r['block'],'leakage')
    table(draft/'boundaries_DRAFT.csv',ledger)
    svg('locations','Catalog tile centers | orange = held for review, blue = other protected, black = development',
        ''.join(f'<circle cx="{480+x*2.5}" cy="{240-y*2.5}" r="1.6" fill="{color}"/>' for e in sorted(events,key=lambda e:e=='EMSR712') for color in ['#111' if e=='EMSR712' else '#bd5728' if e in blocked else '#07748a'] for i in groups[e] for x,y in [centers[i]]),
        'Longitude -180 to 180 | Latitude 90 to -90 | Geographic interpretation provisional')

def svg(name,title,body,note):
    (fig/(name+'.svg')).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 510"><rect width="960" height="510" fill="#f7faf8"/><g font-family="Helvetica, sans-serif" fill="#153848"><text x="20" y="24" font-weight="bold">{title}</text>{body}<text x="20" y="490" font-size="13">{note} | Private GEOID-Flood v1.1</text></g></svg>')

def development(w):
    tiles=defaultdict(list)
    for r in w:tiles[r['tile']].append(r)
    def read(t,name):
        p=tiles[t][0]['stack_dir']+'/'+name+'.npy'
        check(p in inputs,'unverified')
        return np.load(p,'r')
    counts=[]
    windows=[]
    stats=[]
    missing=[]
    areas=['10','3']
    for area in areas:
        unit=[t for t in tiles if t.split('-')[1]==area]
        for t in unit:
            f=read(t,'flags')
            y,v=read(t,'target')
            ok=f[6]
            check(np.array_equal(f[:6].all(0),ok),'paired')
            eligible,score=targets(y,v,ok)
            before=f[:5].all(0)&eligible
            row=dict(area=area,tile=t,total=y.size,ignored=int((y==255).sum()),conflicts=int(((y==255)&(v==1)).sum()),eligible=int(eligible.sum()),common=int(ok.sum()),before=int(before.sum()),score=int(score.sum()))
            for name,m in [('eligible',eligible),('before',before),('score',score)]:
                for j,n in enumerate(np.bincount(y[m],minlength=3)):row[name+str(j)]=int(n)
            counts.append(row)
            for k,ch in enumerate(w[0]['channels']):
                missing.append(dict(area=area,tile=t,channel=ch,total=y.size,native=int(f[7+k].sum()) if k<5 else '',supported=int(f[k].sum()),zeros=int(f[12+k].sum()) if k<4 else '',nonfinite=int(f[16+k].sum()) if k<4 else '',extreme=int(f[20+k].sum()) if k<4 else ''))
            for r in tiles[t]:
                check(cut(f[:7],r).sum((1,2)).tolist()==r['support_counts'],'window')
                z=cut(score,r)
                a=cut(y,r)
                n=np.bincount(a[z],minlength=3)
                windows.append(dict(id=r['id'],area=area,tile=t,row=r['row'],col=r['col'],common=r['support_counts'][6],ignored=int((a==255).sum()),eligible=int(cut(eligible,r).sum()),score=int(z.sum()),background=int(n[0]),permanent=int(n[1]),flood=int(n[2])))
        for k,ch in enumerate(w[0]['channels']+['power_'+c for c in w[0]['channels'][:4]]):
            j=k if k<6 else k-6
            vals=defaultdict(list)
            for t in unit:
                x=read(t,'x' if k<6 else 'power')[j]
                f=read(t,'flags')
                y,v=read(t,'target')
                if k<6:check(np.array_equal(np.isfinite(x),f[j]),'NaN')
                masks={'own':f[j],'paired':f[6]}
                for c in range(3):masks['score'+str(c)]=f[6]&(y==c)&(v==1)
                for domain,m in masks.items():
                    b=x[m]
                    vals[domain].append(b)
                    describe(stats,area,t,ch,domain,b)
            for domain,b in vals.items():describe(stats,area,'ALL',ch,domain,np.concatenate(b))
            del vals
        print('area',area,flush=True)
    table(out/'windows.csv',windows)
    table(out/'distributions.csv',stats)
    table(out/'support.csv',missing)
    table(out/'tiles.csv',counts)
    sums=[dict(area=a,**{k:sum(r[k] for r in counts if a in ('all',r['area'])) for k in counts[0] if k not in ['area','tile']}) for a in areas+['all']]
    table(out/'areas.csv',sums)
    s=sums[-1]
    check([s[k] for k in 'common eligible before score score0 score1 score2 conflicts ignored'.split()]==[49018846,30158841,30104510,29993531,28257670,536957,1198904,17,19124231],'counts')
    check(sum(r['score']==0 for r in windows)==sum(r['ignored']==65536 for r in windows)==205 and min(r['common'] for r in windows)>0,'empty')
    body=''
    for i,a in enumerate(areas):
        sub=[r for r in windows if r['area']==a]
        ns=[sum(r['score']==0 for r in sub),sum(0==r['flood']<r['score'] for r in sub),sum(r['flood']>0 for r in sub)]
        for j,(n,label) in enumerate(zip(ns,['No score','Flood-free','Flood present'])):
            y=85+i*202+j*50
            body+=f'<text x="26" y="{y}">{a} / {label}</text><rect x="205" y="{y-20}" width="{n*2}" height="25" fill="{["#8d9899","#338985","#17537c"][j]}"/><text x="{217+n*2}" y="{y}">{n}</text>'
    svg('windows','EMSR712 | Number of windows by area and scoring status',body,'256 × 256 cells. Flood-free requires at least one scored cell.')
def describe(stats,a,t,ch,domain,b):
    if b.size:
        q=np.quantile(b,[0,.25,.5,.75,1])
        stats.append(dict(area=a,tile=t,channel=ch,domain=domain,n=b.size,minimum=q[0],q25=q[1],median=q[2],q75=q[3],maximum=q[4]))

def execute():
    w=verify()
    metadata(w)
    development(w)

errors=[]
try:execute()
except Exception:
    errors.append(traceback.format_exc())
    print(errors[0])
art={str(p):sha(p) for d in dirs for p in d.iterdir() if p.is_file() and not p.name.startswith('.')}
sources={str(p):sha(p) for p in [P('04_src/evaluation')/P(__file__).name,P('04_src/data/final02_data_v1.py')]}
run=dict(schema=1,stage='03A',run_id=rid,batch_id=rid,parent=scale,parents=[M.name,pilot,scale],scope=C['scope'],device='cpu',platform=platform.platform(),runtime=dict(python=platform.python_version(),numpy=np.__version__),start_utc=start.isoformat(),end_utc=now().isoformat(),duration_seconds=(now()-start).total_seconds(),cpu_seconds=time.process_time()-cpu,maxrss_native=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,cost_usd=0,dataset_revision=C['revision'],source_sha256=sources,config_sha256=sha(cfg),status='FAILED' if errors else 'PASS',errors=errors,artifacts=art,seed=None,split='DRAFT only')
receipt=audit/'receipt.json'
save(receipt,run)
art[str(receipt)]=sha(receipt)
check(all(sha(p)==h for p,h in art.items()) and reg.read_bytes()==old,'readback or concurrency')
with reg.open('a') as f:f.write(json.dumps(run)+'\n')
check(reg.read_bytes().startswith(old) and json.loads(reg.read_bytes().splitlines()[-1])==run,'append')
print(run['status'],sha(receipt))
sys.exit(bool(errors))

