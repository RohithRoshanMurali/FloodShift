import csv,numpy as np
from collections import Counter
record['runtime'].update(numpy=np.__version__)
a=out.parent/'20261228T070608Z_9640dc6a00'
b=out.parent/'20261228T070700Z_751841a681'
for line in lines[35:]:
 r=json.loads(line)
 for p,h in (r['artifacts']|r['source_sha256']).items():assert digest(p)==h
def get(p):return list(csv.DictReader(p.open()))
def save(n,rows):
 with (out/(n+'.csv')).open('x') as stream:
  w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
G={g['event']:g for g in get(a/'components.csv')}
q=get(a/'review.csv')
assert len(q)==547 and len(get(b/'checks.csv'))==25
for r in q:
 x,y=[G[r[k]] for k in 'ab']
 for k in ('s1_pre_products','s1_post_products','delineation_time_post','delineation_time_pre'):
  u,v=[g[k].split('|') for g in (x,y)]
  r[k]='..'.join([min(u),max(u)])+' / '+'..'.join([min(v),max(v)])
  r[k+'_ranges_intersect']=max(min(u),min(v))<=min(max(u),max(v))
 r['shared_utm']='|'.join(sorted(set(x['utm'].split('|'))&set(y['utm'].split('|'))))
 r['basin_review']='no hydrologic ID in whitelist, UTM and country are not drainage units'
 r['incident_conflict']='no asserted identity or distinctness to contradict'
save('intervals',q)
for k in ['s1_pre_products','s1_post_products','delineation_time_post']:
 print(k,sum(r[k+'_ranges_intersect'] for r in q if r['block']))
print('border',[(r['a'],r['b'],r['edge_m']) for r in get(a/'pairs.csv') if r['border']])
print('priority',[(r['a'],r['b'],r['edge_m']) for r in get(a/'priority.csv')])
print('tiles',sum(int(g['tiles']) for g in G.values() if g['status']=='quarantine'),sum(int(g['tiles']) for g in G.values() if g['large']=='test'))
assert sum(int(g['tiles']) for g in G.values() if g['status']=='quarantine')==8810
print('held',Counter(r['block'] for r in q))
print('eligible ceiling',Counter((g['status'],g['additional']) for g in G.values() if Counter(h['regional'] for h in G.values())[g['regional']]==1))
rows=[]
for n in [262,1266,1555,3295,10935]:
 for factor in [.5,1,2]:
  rows.append(dict(tiles=n,factor=factor,source_GB=1.281022251*n/47*factor,working_GB=374.1*n/3295*factor,hours=16.5*n/3295*factor))
save('resources',rows)
rng=np.random.default_rng(42);rows=[]
for n in (6,12,20,46):
 for clustered in (False,True):
  sizes=np.array([3]*(n//4)+[1]*(n//4+n%4) if clustered else [1]*n)
  k=len(sizes)
  for skew in (False,True):
   success=0
   for j in range(1000):
    v=(rng.binomial(1,.1,k)-.1)/3 if skew else rng.normal(0,.1,k)
    idx=rng.integers(k,size=(499,k))
    means=(sizes*v)[idx].sum(1)/sizes[idx].sum(1)
    l,h=np.quantile(means,[.025,.975])
    success+=int(l<=0<=h)
   rows.append(dict(n=n,blocks=k,clustered=clustered,skew=skew,percentile_coverage=success/1000))
save('bootstrap',rows);print(rows[8:12])
