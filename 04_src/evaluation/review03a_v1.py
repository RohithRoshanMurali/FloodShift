"""Read-only verification and descriptive summaries of Stage 03A evidence."""
from pathlib import Path
import hashlib,json,csv,collections,itertools
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(b):
    if not b:raise ValueError('review mismatch')
def read(p):return list(csv.DictReader(open(p)))
rows=list(map(json.loads,open('06_experiments/experiment_registry.jsonl')))
check(len(set(r['run_id'] for r in rows))==len(rows))
for r in rows[31:]:
    if r['stage']!='03A':continue
    for p,h in (r['artifacts']|r['source_sha256']).items():check(sha(p)==h)
    check(sha('05_configs/stage03a_v1.json')==r['config_sha256'])
    if r['status']!='PASS' or r.get('split')!='DRAFT only':continue
    rid=r['run_id']
    root=Path('08_results/development/stage03a')/rid
    d=Path('02_data/manifests/stage03a')/rid
    pairs=read(d/'boundaries_DRAFT.csv')
    check(len(pairs)==len({(z['a'],z['b']) for z in pairs})==23871)
    for n in (30,60):
        g=read(d/f'roles_{n}_DRAFT.csv')
        roles={z['event']:z['proposal'] for z in g}
        check(len(roles)==len(g)==219 and roles['EMSR712']=='dev')
        check(all(roles[e]=='quarantine' for e in ['EMSR215','EMSR261','EMSR713']))
        used={e for e,v in roles.items() if v in ['dev','validation','test']}
        check(all(z['additional']=='False' for z in g if z['event'] in used))
        for z in pairs:
            a,b=z['a'],z['b']
            check(z['roles'+str(n)]==roles[a]+'/'+roles[b])
            if a in used and b in used:
                check(not z['block'] and not z['products'] and all(int(z[k])==0 for k in ['duplicate','touch','overlap']))
                if roles[a]!=roles[b] and float(z['gap_days'])<=14:print(n,a,b,z['nearest_km_if_close'])
        print(n,len(used),sum(int(z['tiles']) for z in g if z['event'] in used))
    w=read(root/'windows.csv')
    check(len(w)==len({z['id'] for z in w})==752)
    for t in read(root/'tiles.csv'):
        batch=[z for z in w if z['tile']==t['tile']]
        check({(int(z['row']),int(z['col'])) for z in batch}==set(itertools.product(range(0,1024,256),repeat=2)))
        for k,v in zip(['common','ignored','eligible','score','background','permanent','flood'],['common','ignored','eligible','score','score0','score1','score2']):
            check(sum(int(z[k]) for z in batch)==int(t[v]))
    for z in w:
        check(int(z['ignored'])+int(z['eligible'])==65536 and (int(z['score'])==0)==(int(z['ignored'])==65536))
    print(rid,collections.Counter((z['area'],'empty' if int(z['score'])==0 else 'wet' if int(z['flood']) else 'dry') for z in w))
    s=read(root/'support.csv')
    check([sum(int(z[k] or 0) for z in s) for k in ['zeros','nonfinite','extreme']]==[72382,2,1])
    for z in read(root/'distributions.csv'):
        check(float(z['minimum'])<=float(z['q25'])<=float(z['median'])<=float(z['q75'])<=float(z['maximum']))
print('Verified')
