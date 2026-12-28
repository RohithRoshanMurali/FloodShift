import csv,itertools,re
from collections import defaultdict,Counter
import numpy as np,scipy
from scipy.spatial import cKDTree
record['runtime'].update(numpy=np.__version__,scipy=scipy.__version__)
def write(name,rows):
 with (out/(name+'.csv')).open('x') as stream:
  w=csv.DictWriter(stream,fieldnames=list(rows[0]))
  w.writeheader();w.writerows(rows)
parent='20261227T090222Z_997275be5f'
base=P('02_data/manifests/stage03a')/parent
def read(name):return list(csv.DictReader(open(base/(name+'.csv'))))
verified=json.loads((out.parent/parent/'verified.json').read_text())
meta=next(P(k) for k in verified if k.endswith('/metadata.jsonl'))
assert digest(meta)==verified[str(meta)] and digest(meta) in cfg.read_text()
assert sha(b''.join(lines[:31]))==json.loads(P('05_configs/stage03a_v1.json').read_text())['registry_prefix_sha256']
checked={}
for line in lines[31:35]:
 rec=json.loads(line)
 for path,h in (rec['artifacts']|rec['source_sha256']).items():
  assert digest(path)==h
  checked[path]=h
  if path.endswith('/receipt.json'):
   copy=json.loads(line);del copy['artifacts'][path]
   assert json.load(open(path))==copy
assert all(h in checked.values() for h in ['1fa06b095bf791d6ca309970f47dcee2f68a8afa96d3a41510fb45ab043b9e2f','89da1123a1fd8693a59ecd0c9bf66e57a840a8486530846daed6cf10c2e0e4b9'])
docs=[next(P('00_project_management').glob('*/FloodShift_'+n)) for n in ['Master_Record_007.md','Scientific_Decisions_007.md','Stage_03B1_Prompt.txt','Stage_03A_Master_Review.md','Stage_03A_Design.md','Stage_03A_Handoff.md']]
for p in docs+[meta,P('05_configs/stage03a_v1.json')]:checked[str(p)]=digest(p)
assert checked['05_configs/stage03a_v1.json']==rec['config_sha256']
(out/'inputs.json').write_text(json.dumps(checked,indent=2))
G={r['event']:r for r in read('groups_DRAFT')}
pairs=read('boundaries_DRAFT')
assert len(G)==219 and len(pairs)==23871 and {(r['a'],r['b']) for r in pairs}==set(itertools.combinations(sorted(G),2))
E={r['event']:r for r in read('exposure')}
R=[{r['event']:r['proposal'] for r in read('roles_'+s+'_DRAFT')} for s in ['30','60']]
T=defaultdict(list);prod=defaultdict(lambda:defaultdict(set));keys=set()
fields=json.load(open('05_configs/stage03a_v1.json'))['fields'].split()
for line in meta.open():
 t=json.loads(line);assert set(t)==set(fields)
 e=t['event_id'];T[e].append(t);keys.add((e,t['tile_id'],t['bbox_id']))
 for k in fields[10:13]:
  for v in t[k]:
   parts=v.upper().removesuffix('.SAFE').removesuffix('_COG').split('_')
   key='_'.join(parts[:-1] if k.startswith('s1') else [parts[i] for i in [0,2,4,5]])
   prod[e][key].add((k,v))
assert len(keys)==sum(map(len,T.values()))==12236 and set(G)==set(T)==set(E)
def xyz(x):
 lon,lat=np.radians(x).T
 return np.stack([np.cos(lat)*np.cos(lon),np.cos(lat)*np.sin(lon),np.sin(lat)],-1)
radius=6371008.8
V={};trees={};inventory=[]
for e,g in G.items():
 assert len(T[e])==int(g['tiles'])
 x=np.array([[list(map(float,p.split())) for p in t['wkt'].split('((')[1].split('))')[0].split(',')[:-1]] for t in T[e]])
 V[e]=xyz(x.reshape(-1,2)).reshape(-1,4,3)
 trees[e]=cKDTree(V[e].reshape(-1,3))
 assert np.linalg.norm(V[e]-np.roll(V[e],1,axis=1),axis=-1).max()*radius<11000
 for key,vals in prod[e].items():
  for k,v in sorted(vals):inventory.append(dict(event=e,field=k,raw=v,signature=key))
 for k in fields[5:7]+fields[10:13]:
  dates=sorted({d for t in T[e] for d in ([str(t[k])] if k in fields[5:7] else [s for v in t[k] for s in re.findall(r'\d{8}T\d{6}',v)[:2 if k.startswith('s1') else 1]])})
  g[k]='|'.join(dates)
 g.update(prior=E[e]['pixels'],current='DENY',small=R[0][e],large=R[1][e],switch=R[0][e] in ('validation','test') and R[1][e]=='dev',utm='|'.join(sorted({t['utm_crs'] for t in T[e]})))
write('products',inventory)
assert sum(g['switch'] for g in G.values())==12 and sum(g['prior']=='denied' for g in G.values())==218 and G['EMSR712']['tiles']=='207'
def dot(x,y):return (x*y).sum(-1)
def vertex_arc(p,q):
 a=q;b=np.roll(q,-1,axis=1)
 n=np.cross(a,b);n/=np.linalg.norm(n,axis=-1,keepdims=True)
 p=p[:,:,None,:]
 inside=(dot(p,np.cross(n,a)[:,None])>=0)&(dot(p,np.cross(b,n)[:,None])>=0)&(dot(p,a[:,None])>0)
 d=np.where(inside,np.abs(dot(p,n[:,None])),2.)
 return np.arcsin(d.min()) if d.min()<=1 else np.inf
def gap(a,b):
 if len(V[a])>len(V[b]):a,b=b,a
 p=V[a].reshape(-1,3)
 d=trees[b].query(p)[0].min()
 # Both nearest arc points have vertices within 5.51 km each.
 links=trees[b].query_ball_point(p,d+11200/radius)
 ij={(i//4,k//4) for i,js in enumerate(links) for k in js}
 i,j=map(list,zip(*ij))
 u,v=V[a][i],V[b][j]
 return radius*min(2*np.arcsin(min(1,d/2)),vertex_arc(u,v),vertex_arc(v,u))
def cross(s):
 x=set(s.split('/'));return len(x)==2 and x<={'dev','validation','test'}
def components(edges):
 ids={e:e for e in G}
 for a,b in edges:
  x,y=sorted([ids[a],ids[b]])
  if x!=y:ids={k:x if v==y else v for k,v in ids.items()}
 return ids
url='https://huggingface.co/datasets/links-ads/geoid-flood/tree/'+record['dataset_revision']
for r in pairs:
 a,b=r['a'],r['b'];A,B=G[a],G[b]
 assert all(r['roles'+s]==m[a]+'/'+m[b] for s,m in zip(['30','60'],R))
 positive=int(r['overlap'])+int(r['duplicate'])>0
 touch=int(r['touch'])>0 and not positive
 m=0 if positive or touch else gap(a,b)
 common=sorted(prod[a].keys()&prod[b].keys())
 reuse=sorted((k,l,v,w) for key in common for k,v in prod[a][key] for l,w in prod[b][key])
 assert set(r['products'].split())=={v for k,l,v,w in reuse if v==w}
 days=float(r['gap_days'])
 extended=days<=14 or days<=45 and (m<=1500000 or bool(r['common_country'])) or bool(common)
 priority=days<=14 and any(cross(r['roles'+s]) for s in ['30','60']) or ('EMSR712' in (a,b) and bool(r['block']))
 r.update(edge_m=round(m,3),positive=positive,contact_only=touch,near50=m<=50000,near100=m<=100000,border='|'.join(str(z) for z in [50000,100000] if abs(m-z)<=z*.01),radar='|'.join(sorted({k+'/'+l for k,l,v,w in reuse if k.startswith('s1')})),optical=any(k.startswith('s2') for k,l,v,w in reuse),variant='|'.join(v+'/'+w for k,l,v,w in reuse if v!=w),extended=extended,priority=priority,dates=A['first']+'..'+A['last']+' / '+B['first']+'..'+B['last'],places=A['countries']+' / '+B['countries'],same='unknown',recurrence='candidate' if days>45 and positive else 'unknown',incident='unresolved',basin='unknown',weather='unverified',dependence='repeated' if positive else 'touch' if touch else 'near' if m<=100000 else 'unknown',confidence='catalog only',action='hold' if r['block'] or extended else 'sealed unverified',source=url,reviewed='2026-12-28')
flags=[r for r in pairs if r['block']]
assert len(flags)==190
write('pairs',pairs);write('flagged',flags);write('priority',[r for r in pairs if r['priority']])
Q={e for e,g in G.items() if g['status']=='quarantine'}
assert len(Q)==155 and Q|{'EMSR712'}=={r[k] for r in flags for k in 'ab'}
for e,g in G.items():
 links=[r for r in flags if e in (r['a'],r['b'])]
 g['ground_only']=bool(links) and all(r['block']=='ground' for r in links)
 g['touch_only']=g['ground_only'] and all(r['contact_only'] for r in links)
assert [sum(G[e][k] for e in Q) for k in ['ground_only','touch_only']]==[69,4]
for name,sel in [('original',lambda r:r['block']),('expanded',lambda r:r['block'] or r['extended']),('geo50',lambda r:r['near50']),('geo100',lambda r:r['near100']),('joint100',lambda r:r['near100'] or r['extended'] or r['block'])]:
 c=components((r['a'],r['b']) for r in pairs if sel(r))
 print(name,len(set(c.values())),Counter(c.values()).most_common(1))
 for e,g in G.items():g[name]=c[e]
for e,g in G.items():g['expanded_hold']=sum(h['expanded']==g['expanded'] for h in G.values())>1
write('union',list(G.values()))
add=sorted([g for g in G.values() if g['additional']=='True'],key=lambda g:g['first'])
assert len(add)==9 and sum(int(g['tiles']) for g in add)==1301
write('chronology',add)
rep=[]
for k in ['regions','countries']:
 for tag in sorted({t for g in G.values() for t in g[k].split('|')}):
  sub=[g for g in G.values() if tag in g[k].split('|')]
  rep.append(dict(field=k,tag=tag,total=len(sub),held=sum(g['event'] in Q for g in sub),expanded=sum(g['expanded_hold'] for g in sub),touch_only=sum(g['touch_only'] for g in sub),positive=sum(any(r['positive'] and g['event'] in (r['a'],r['b']) for r in flags) for g in sub)))
write('representation',rep)
for s in ['30','60']:
 x=sorted([r for r in pairs if cross(r['roles'+s])],key=lambda r:r['edge_m'])
 write('cross'+s,x)
 print(s,len(x),[(r['a'],r['b'],r['edge_m']) for r in x[:5]])
print('new',sum(r['extended'] and not r['block'] for r in pairs),'expanded',sum(g['expanded_hold'] for g in G.values()),'variant',sum(bool(r['variant']) for r in pairs))
previous=out.parent/'20261228T070507Z_3201b2ebd7'
assert digest(previous/'receipt.json')=='f64855aa730ee51c649dad43d3d2c1726334ede65896060ecb450dadbe9212fb'
prior=list(csv.DictReader(open(previous/'pairs.csv')))
delta=[dict(a=r['a'],b=r['b'],old=q['edge_m'],corrected=r['edge_m']) for r,q in zip(pairs,prior) if r['edge_m']!=float(q['edge_m'])]
assert all(r['old']=='10007557.221' and r['corrected']>10007557.221 for r in delta)
write('superseded_distances',delta);print('corrected',len(delta))
assert max(r['edge_m'] for r in pairs)>18000000
assert all(abs(r['edge_m']-float(r['nearest_km_if_close'])*1000)<130000 for r in pairs if r['nearest_km_if_close'])
# Distinguish screening from physical identity.
for r in pairs:
 r['evidence']=('calendar gap only across remote regions' if float(r['gap_days'])<=14 and r['edge_m']>1500000 else 'regional timing review' if r['extended'] else 'historical ground review' if r['block'] else 'no positive screen')
 r['source_gap']='CEMS activation narrative and basin ID absent. No independent forcing attribution.'
 r['chronology']=('overlapping event intervals' if not float(r['gap_days']) else 'separated event intervals')
 r['alias_status']='signature candidate' if r['variant'] else 'no additional matched signature, unresolved lineage'
 r['weather_context']={('EMSR496','EMSR498'):'F1',('EMSR712','EMSR713'):'M1'}.get((r['a'],r['b']),'unknown')
write('review',[r for r in pairs if r['block'] or r['extended']])
for name,sel in [('regional',lambda r:r['block'] or r['extended'] and (r['edge_m']<=1500000 or r['common_country'])),('confirmed',lambda r:r['same']=='yes')]:
 c=components((r['a'],r['b']) for r in pairs if sel(r))
 print(name,len(set(c.values())),Counter(c.values()).most_common(1))
 for e,g in G.items():g[name]=c[e]
assert all(G[r['a']]['confirmed']!=G[r['b']]['confirmed'] for r in pairs if r['same']!='yes')
write('components',list(G.values()))
for s in ['30','60']:
 for k in ['geo50','geo100','expanded','joint100']:
  print(s,k,sum(cross(r['roles'+s]) and G[r['a']][k]==G[r['b']][k] for r in pairs))
for a in ('True','False'):
 for k in ['s1_pre_products','s1_post_products','delineation_time_post']:
  ds=[v for g in G.values() if g['additional']==a for v in g[k].split('|')]
  print(a,k,min(ds),max(ds))
