"""Private, inactive portfolio proposal. Default invocation verifies the registered draft."""
import csv, datetime, fcntl, hashlib, io, json, platform, random, sys, traceback, uuid
from collections import Counter, defaultdict, deque
from itertools import combinations
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run without optimization")
reg = Path('06_experiments/experiment_registry.jsonl')
cfg = Path('05_configs/stage03b2_v1.json')
src = Path(__file__).resolve().relative_to(Path.cwd().resolve())
root = Path('11_verification/audit_reports/stage03')
reports = Path('00_project_management/stage_reports')
sha = lambda b: hashlib.sha256(b).hexdigest()
digest = lambda p: sha(Path(p).read_bytes())
now = lambda: datetime.datetime.now(datetime.timezone.utc)
assert digest(cfg) == 'c3fd7bfedc77c02a6fcbeccdcc1749aa4055ee3b5effcea49b7007cfd6fe2f74'
c = json.loads(cfg.read_text())
base = root/c['parent']
fixture = c['fixture']
sizes = c['roles']
inputs = {str(cfg):digest(cfg), str(src):digest(src)}
for pattern, h in zip(['master_charter/*010.md','decision_logs/*010.md','execution_prompts/*03B2_Prompt.txt','stage_reports/*02_Finalization_QC.md'],
    ['708e02052cc54d5c6f9e00f5a199d798b493ff78b55a9010964a8d6d2f88ad77',
     '3699d22fc7db2c2af39d6bc87f0d790c2ba7da350b13f84a6ea7ddeca41566fd',
     'fbeb28a2916a87fee31ffe3da5d5c98d48dace9f4865569622295de2a92f0c7c',
     'b23cef214311d494411ddaf5b39e76d0dac8355dfd2eac99c754243a43cbe678']):
    p, = reports.parent.glob(pattern)
    inputs[str(p)] = h

def verify(old):
    lines = old.splitlines(True)
    assert sha(b''.join(lines[:52])) == c['prefix']
    rows = {r['run_id']:r for r in map(json.loads,lines)}
    assert len(rows)==len(lines)
    parent = rows[c['parent']]
    assert parent['status']=='PASS'
    inputs.update(parent['artifacts'] | parent['source_sha256'])
    check = json.loads((base/'receipt.json').read_text())
    assert check | {'artifacts':check['artifacts'] | {str(base/'receipt.json'):digest(base/'receipt.json')}} == parent
    for p,h in rows['20261224T110203Z_ba565f191a']['artifacts'].items():
        if p.endswith(('metadata.jsonl','intersections.csv')):
            inputs[p]=h
    assert all(digest(p)==h for p,h in inputs.items())
    assert json.loads((base/'inputs.json').read_text())[meta] == inputs[meta]
    return rows

meta='11_verification/audit_reports/stage01/20261224T110203Z_ba565f191a/metadata.jsonl'
def read(p):
    with open(p) as f:
        return list(csv.DictReader(f))

def allocate(pool, adj, region, country, tiles):
    def rank(i,e):
        return sha(f"{c['seed']}:{i}:{e}".encode()),e
    chosen=set()
    left=pool.copy()
    while left and len(chosen)<24:
        counts=Counter(region[e] for e in chosen)
        seen={country[e] for e in chosen}
        e=min(left,key=lambda x:(counts[region[x]],country[x] in seen,len(left & adj[x]),rank('pick',x)))
        chosen.add(e)
        left-=adj[e]|{e}
    def search(todo,used):
        nonlocal chosen
        if len(used)>len(chosen):
            chosen=used
        if len(chosen)>=24 or len(todo)+len(used)<=len(chosen):
            return
        x=min(todo,key=lambda e:rank('pick',e))
        search(todo-adj[x]-{x},used|{x})
        search(todo-{x},used)
    search(pool,set())
    assert len(chosen)==24, sorted(chosen)
    total=sum(tiles[e] for e in chosen)
    best=None
    labels=[k for k,n in sizes.items() for _ in range(n)]
    for i in range(c['rounds']):
        order=sorted(chosen,key=lambda e:rank(i,e))
        roles=dict(zip(order,labels))
        coverage=len({(roles[e],region[e]) for e in order})
        delta=[abs(24*sum(tiles[e] for e in order if roles[e]==k)-n*total) for k,n in sizes.items()]
        score=(-coverage,max(delta),sum(delta),i)
        if best is None or score<best:
            best,assignment=score,roles
    return assignment,best

def plan(exposure,universe,union,metadata,contacts):
    g={r['event']:r for r in exposure}
    ids=sorted(g)
    pair=lambda r:(r['a'],r['b'])
    allpairs={pair(r):r for r in universe}
    edges={pair(r) for r in union}
    assert len(g)==len(exposure)==219 and len(universe)==23871
    assert set(allpairs)==set(combinations(ids,2))
    assert len(edges)==len(union)==740 and edges=={p for p,r in allpairs.items() if r['direct']}
    assert all(allpairs[pair(r)]==r for r in union)
    adj=defaultdict(set)
    for a,b in edges:
        adj[a].add(b)
        adj[b].add(a)
    q={e for e in ids if g[e]['status']=='quarantine'}
    extra={e for e in ids if g[e]['additional']=='True'}
    main=set(ids)-q-extra-{fixture}
    assert (len(q),len(extra),len(q&extra),len(main))==(155,9,6,60)
    assert all(g[e]['current']=='DENY' and g[e]['prior']==('47 manifest only' if e==fixture else 'denied') for e in ids)
    assert all(g[e]['status']=='unverified singleton' for e in main)
    assert sum(g[e]['switch']=='True' for e in ids)==12
    assert all((r['switch']=='True')==(r['small'] in ('validation','test') and r['large']=='dev') for r in exposure)
    tiles={e:int(g[e]['tiles']) for e in ids}
    region={e:g[e]['regions'] for e in ids}
    country={e:g[e]['countries'] for e in ids}
    size={e:'small' if tiles[e]<c['min_tiles'] else 'large' if tiles[e]>c['max_tiles'] else 'eligible' for e in ids}
    pre={e for e in main if size[e]=='eligible'}
    assert len(pre)==40 and sum(tiles[e] for e in pre)==893
    pool=pre-adj[fixture]
    roles,score=allocate(pool,adj,region,country,tiles)
    selected=set(roles)
    assert Counter(roles.values())==sizes and selected<=pool
    audited=selected|{fixture}
    assert not edges.intersection(combinations(sorted(audited),2))
    ledger=[]
    for e in ids:
        r=g[e]
        reason=('fixture' if e==fixture else 'quarantine' if e in q else 'reserve' if e in extra else
                size[e] if e not in pre else 'fixture link' if e not in pool else 'selected' if e in roles else
                'selected neighbor' if adj[e]&selected else 'capacity')
        ledger.append(dict(event=e,proposed=roles.get(e,''),active=False,reason=reason,size=size[e],
            fixture_link=e in adj[fixture],selected_neighbors='|'.join(sorted(adj[e]&selected)),windows=16*tiles[e],
            **{k:r[k] for k in 'tiles areas regions countries first last splits status additional small large switch prior current'.split()}))
    products=defaultdict(set)
    footprints=defaultdict(set)
    owners={}
    areas=defaultdict(set)
    manifest=[]
    for t in metadata:
        e,a,b=t['event_id'],t['tile_id'],t['bbox_id']
        assert (e,a,b) not in owners
        owners[e,a,b]=e
        areas[e].add(a)
        if e in audited:
            footprints[e].add(t['wkt'])
            for k in ('s1_pre_products','s1_post_products','s2_pre_products'):
                products[e].update(t[k])
        if e in roles:
            manifest.append(dict(event=e,area=a,bbox=b,proposed=roles[e],active=False,access='DENY',
                                 catalog=t['catalog'],vendor_split=t['split'],utm=t['utm_crs'],windows=16))
    assert len(owners)==12236 and Counter(owners.values())==tiles and sum(map(len,areas.values()))==964
    assert all(len(areas[e])==int(g[e]['areas']) for e in ids)
    assert Counter(r['event'] for r in manifest)=={e:tiles[e] for e in roles}
    for fields in [('event',),('event','area'),('event','area','bbox')]:
        sets=[{tuple(r[k] for k in fields) for r in manifest if r['proposed']==role} for role in sizes]
        assert all(a.isdisjoint(b) for a,b in combinations(sets,2))
    assert all(a==b or not {a,b}<=audited for a,b in contacts)
    audit=[]
    for a,b in combinations(sorted(audited),2):
        r=allpairs[a,b]
        assert not any(int(r[k]) for k in ('touch','duplicate','overlap'))
        assert not any(r[k] for k in ('products','block','direct','radar','variant'))
        assert r['optical']=='False' and float(r['edge_m'])>100000
        assert not products[a]&products[b] and not footprints[a]&footprints[b]
        queue=deque([[a]])
        seen={a}
        path=[]
        while queue:
            chain=queue.popleft()
            if chain[-1]==b:
                path=chain
                break
            for x in sorted(adj[chain[-1]]-seen):
                seen.add(x)
                queue.append(chain+[x])
        assert bool(path)==(r['path_joint']=='True')
        ra,rb=roles.get(a,'fixture'),roles.get(b,'fixture')
        audit.append(dict(a=a,b=b,role_a=ra,role_b=rb,group='fixture' if fixture in (a,b) else 'within' if ra==rb else 'cross',
            edge_m=r['edge_m'],direct=False,ground_contact=False,product_match=False,indirect=bool(path),
            shortest_path='|'.join(path),excluded_intermediates='|'.join(x for x in path[1:-1] if x not in audited),
            **{k:v for k,v in r.items() if k.startswith('path_')}))
    return ledger,sorted(manifest,key=lambda r:(r['event'],r['area'],r['bbox'])),audit,score

def build(rid):
    data=[read(base/(n+'.csv')) for n in ('exposure','universe','union740')]
    metadata=list(map(json.loads,Path(meta).read_text().splitlines()))
    contacts=[tuple(metadata[int(r[k])]['event_id'] for k in ('i','j'))
              for r in read(Path(meta).with_name('intersections.csv'))]
    data.extend([metadata,contacts])
    result=plan(*data)
    rng=random.Random(42)
    for rows in data:
        rng.shuffle(rows)
    assert plan(*data)==result
    ledger,manifest,audit,score=result
    chosen=[r for r in ledger if r['proposed']]
    excluded=[r for r in ledger if not r['proposed']]
    files={}
    def table(name,rows):
        buf=io.StringIO()
        w=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
        files[name+'.csv']=buf.getvalue()
    def dump(name,obj):
        files[name+'.json']=json.dumps(obj,sort_keys=True,indent=2)+'\n'
    table('inactive_activations',chosen)
    table('inactive_tiles',manifest)
    table('exclusions',excluded)
    table('leakage',audit)
    dump('inputs',inputs)
    def count(rows):
        return len(rows),sum(int(r['tiles']) for r in rows)
    def tally(rows):
        return '%d / %d'%count(rows)
    distribution=[]
    for region in sorted({r['regions'] for r in ledger})+['All']:
        group=[r for r in ledger if region=='All' or r['regions']==region]
        main=[r for r in group if r['status']=='unverified singleton' and r['additional']=='False']
        distribution.append(dict(region=region,catalog=tally(group),main=tally(main),
            **{k:tally([r for r in main if r['size']==k]) for k in ('small','eligible','large')},
            draft=tally([r for r in group if r['proposed']]),excluded=tally([r for r in group if not r['proposed']])))
    table('representation',distribution)
    costs=[]
    lists=[]
    for role in [*sizes,'total']:
        group=[r for r in chosen if role=='total' or r['proposed']==role]
        n,t=count(group)
        source=1281022251*t/47/1e9
        work=(172937242+3882657840)*t/47/1e9
        costs.append(dict(role=role,ids=n,areas=sum(int(r['areas']) for r in group),tiles=t,windows=t*16,
            source_GB=round(source,3),outputs_GB=round(work,3),drive_GB=round(source+work,3),
            wall_h=round(849.654*t/47/3600,3),cpu_h=round(563.642*t/47/3600,3)))
        if role!='total':
            lists.append(role.capitalize()+' · '+', '.join(r['event']+' ('+r['regions']+', '+r['tiles']+')' for r in group))
    table('costs',costs)
    last=costs[-1]
    gb,h=last['drive_GB'],last['wall_h']
    summary=[]
    for key in ('cross','within','fixture','train/validation','test/train','test/validation'):
        group=[r for r in audit if r['group']==key or '/'.join(sorted((r['role_a'],r['role_b'])))==key]
        nearest=min(group,key=lambda r:float(r['edge_m']))
        summary.append(dict(comparison=key,pairs=len(group),direct=0,indirect=sum(r['indirect'] for r in group),
            nearest=nearest['a']+' / '+nearest['b'],gap_km=round(float(nearest['edge_m'])/1000,3)))
    table('summary',summary)
    dump('checks',dict(shuffle_equal=True,round_index=score[-1],objective=score,denials=219,
        alternate_switches_selected=sum(r['switch']=='True' for r in chosen),
        excluded_reasons=Counter(r['reason'] for r in excluded),cross=summary[0],fixture=summary[2]))
    def md(rows):
        return '\n'.join('| '+' | '.join(map(str,v))+' |' for v in [rows[0].keys(),['---']*len(rows[0])]+[r.values() for r in rows])
    files['Design.md']=f"""# FloodShift Stage 03B2 | Portfolio design v1

28 December 2026 IST · Private · Framework v2.0 · D46–D49 · Inactive

The proposed demonstration holds out entire GEOID-Flood v1.1 activations. A future paired E4 minus E2 comparison would describe agreement with distributed flood references on common support. No model has run. Neither historical draft grants access.

## Selection

All 219 entries deny opening. The 155 quarantines include six of nine additional IDs. Three more remain in reserve. EMSR712 stays separate with 47 historical engineering tiles and 160 sealed. The remaining 60 main singletons have unverified incident identity. Apply inclusive 5–60 whole tiles to these only. EMSR287 leaves the 40-ID, 893-tile screen because of its direct fixture link. Select from 39. No outcomes, vendor roles or label prevalence enter selection.

Frozen planning rule in 05_configs/stage03b2_v1.json, SHA-256 {digest(cfg)}.

{c['algorithm']}

Winning round {score[-1]} covers {-score[0]} role and region combinations. This is a deterministic search with a fixed budget. It establishes feasibility without proving optimality. Counts in parentheses below give region and whole tiles.

{chr(10).join(x+chr(10) for x in lists)}
## Representation

Cells show activations / tiles. Main is the 60-ID pool. Small, eligible and large divide main at 5 and 60. Excluded covers the entire catalogue outside this draft.

{md(distribution)}

The resource screen omits both short activations and extensive mapping campaigns. Quarantine already removes 129 of 149 Europe-tagged IDs. Regional balancing favors rarer tags. A tag gives no assurance of basin, climate or terrain diversity. Class mix, dry cases and usable support remain unknown. Five proposed tests give little scope for subgroup summaries. No inference, independent-disaster, geographic transfer, forward-time, physical accuracy or causal claim.

## Leakage and history

{md(summary)}

The last three rows partition cross-role comparisons. All gaps use the corrected archived minimum spherical footprint distance across all dates. WKT datum, axis order and edge conventions remain provisional. D17 remains inconclusive. Stage 01 indexed intersections and exact WKT checks, full pre/post radar and pre-optical product IDs, archived signatures, flags and 740 direct relationships agree on zero known collisions across the 25 IDs. Different slices and undocumented reference reuse remain unresolved.

Breadth-first search on all 219 nodes matches archived joint connectivity. leakage.csv retains shortest witnesses, excluded intermediates and individual screen flags. Every indirect route here needs an excluded ID. Long chains do not prove shared disasters. Keep every historical hold.

Vendor tile_id identifies an area within event_id. bbox_id completes the tile key. All 12,236 keys and 964 areas reconcile. Every selected area and tile has one proposed role. Vendor splits remain provenance only. The two manifests and exclusions retain denial. Of 12 historical validation or test to development switches, {sum(r['switch']=='True' for r in chosen)} are selected. All selected prior access entries say denied. Old role proposals are distinct from recorded access. External logs were unavailable. Hold unexpected exposure and return for review.

## Resource scenarios

{md(costs)}

Each 1024-square tile contributes sixteen planned 256-square windows at stride 256. Retain all windows including empty ones. No extracted patches. Neither scored support nor unique ground area follows from these totals.

Stage 01 archived 1,281,022,251 source bytes for 47 tiles. Stage 02 Finalization QC measured 172,937,242 plus 3,882,657,840 indexed output bytes, 849.654 elapsed seconds and 563.642 process CPU seconds across pilot and scale. Multiply each by tiles / 47. Decimal GB. The same engineering workflow includes checks and reconstruction. It is a single-fixture extrapolation.

Allow {gb/2:.2f}–{2*gb:.2f} GB combined and {h/2:.2f}–{h*2:.2f} elapsed hours at half to double the per-tile cost. One full backup at baseline totals {gb*2:.2f} GB. Scale scratch sampled 6.38 GB, with peak unknown. Budget scratch separately. Source equivalent assumes selective retrieval. If all documented shards must be retained, allow roughly 329 GB archive plus {gb:.2f} GB extracted and working, before caches and backup. Confirm retrieval granularity, rights, free space and scratch before acquisition. No transfer, training or throughput guarantee.
"""
    files['Handoff.md']=f"""# FloodShift Stage 03B2 | Master handoff

28 December 2026 IST · Planning complete · Awaiting Master review · Private

Run {rid}. Parent {c['parent']}. Registry prefix through 52 matched {c['prefix']}. All parent artifacts, receipt, source hashes and pinned metadata verified. The shuffled exposure, universe, union, tile and contact records reproduced the same sorted outputs and winning round.

{md(costs)}

{md(summary)}

Review the 24-ID proposal, size bias, indirect paths, prior roles and Drive scenarios in the companion Design. All 219 denials remain. No unlock, acquisition, imagery or label reads, fitting, inference, evaluation, external request, paid compute or Stage 04. Gate 1 conditional, Gate 2 pending, D17 inconclusive. D30, D36 and original study holds remain. Retain future prediction locking, independent custody, training-only scaling, common support, ignored labels, dry and support-loss reporting.

Evidence directory {root/rid}. Read inactive_activations.csv and inactive_tiles.csv together. exclusions.csv covers every other ID. representation.csv, leakage.csv, summary.csv, costs.csv, checks.json and inputs.json provide the audit. checksums.json covers generated content including reports. The registry anchors receipt.json.

From the repository root run python3 -B {src} for read-only replay. The script checks archived hashes and rebuilds the draft in memory. Stop on drift. No historical writer required. Any freeze, access or progression needs a separate decision.
"""
    dump('checksums',{k:sha(v.encode()) for k,v in files.items()})
    return files

def location(rid,name):
    if name.endswith('.md'):
        return reports/('FloodShift_Stage_03B2_'+name)
    return root/rid/name

def run():
    create=sys.argv[1:]==['--register']
    assert create or len(sys.argv)==1
    with reg.open('ab' if create else 'rb') as f:
        fcntl.flock(f,(fcntl.LOCK_EX if create else fcntl.LOCK_SH)|fcntl.LOCK_NB)
        old=reg.read_bytes()
        rows=verify(old)
        if not create:
            row,=[r for r in rows.values() if r.get('stage')=='03B2' and r['status']=='PASS']
            rid=row['run_id']
            assert all(digest(k)==v for k,v in (row['artifacts']|row['source_sha256']).items())
            for name,content in build(rid).items():
                assert location(rid,name).read_bytes()==content.encode(),name
            print('Read-only replay PASS',rid)
            return
        assert len(rows)==52 and not any(location('',n+'.md').exists() for n in ('Design','Handoff'))
        start=now()
        rid=start.strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:10]
        out=root/rid
        out.mkdir()
        record=dict(schema=1,stage='03B2',run_id=rid,batch_id=rid,start_utc=start.isoformat(),
            parent=c['parent'],device='cpu',cost_usd=0,seed=42,split='none',scope='inactive portfolio planning v1',
            platform=platform.platform(),runtime=dict(python=platform.python_version()),source_sha256={str(src):digest(src)},
            config_sha256=digest(cfg),dataset_revision=rows[c['parent']]['dataset_revision'],errors=[],
            status='FAILED',registry_before=sha(old))
        paths=[cfg]
        try:
            files=build(rid)
            assert reg.read_bytes()==old and all(digest(k)==v for k,v in inputs.items())
            for name,content in files.items():
                path=location(rid,name)
                with path.open('xb') as stream:
                    paths.append(path)
                    stream.write(content.encode())
                assert digest(path)==sha(content.encode())
            record['status']='PASS'
        except BaseException:
            record['errors']=[traceback.format_exc()]
            print(record['errors'][0])
        end=now()
        record.update(end_utc=end.isoformat(),duration_seconds=(end-start).total_seconds(),
                      artifacts={str(p):digest(p) for p in paths})
        receipt=out/'receipt.json'
        with receipt.open('x') as stream:
            json.dump(record,stream,indent=2)
        record['artifacts'][str(receipt)]=digest(receipt)
        assert reg.read_bytes()==old
        f.write((json.dumps(record)+'\n').encode())
        print(rid,record['status'],digest(receipt))
        return record['status']=='FAILED'

if __name__=='__main__':
    sys.exit(run())
