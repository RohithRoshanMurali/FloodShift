import csv,itertools,math
from collections import Counter,defaultdict
import numpy as np
record['runtime'].update(numpy=np.__version__)
def save(n,rows):
 with (out/(n+'.csv')).open('x') as stream:
  w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def read(p):return list(csv.DictReader(open(p)))
base=out.parent/'20261228T070608Z_9640dc6a00'
docs=[*P('00_project_management').glob('*/*008*'),*P('00_project_management').glob('*/*03B1*')]
meta=next(P(k) for k in json.load(open(base/'inputs.json')) if k.endswith('metadata.jsonl'))
assert digest(meta)==json.load(open(base/'inputs.json'))[str(meta)]
review=next(p for p in docs if 'Master_Review' in p.name).read_text()
for i in range(35,42):
 row=json.loads(lines[i]);path=out.parent/row['run_id']/'receipt.json'
 assert row['artifacts'].pop(str(path))==digest(path) in review and row==json.load(open(path)) and row['registry_before']==sha(b''.join(lines[:i]))
(out/'inputs.json').write_text(json.dumps({str(p):digest(p) for p in docs+[meta,base/'components.csv',base/'pairs.csv']},indent=2))
(out/'access.md').write_text("""28 Dec 2026. Private CPU. No protected opens, external identifiers or coordinates submitted, or downloads. Source versions are live unless pinned. Only schema searches, no event response or activation page requested.
G1 GEOID-Flood v1.1 https://huggingface.co/datasets/links-ads/geoid-flood/tree/5952ee373f64fdb2a8f45705d78e78d44a62afcd approved local projection, date strings without certified precision. Corrected B1 tables. No incident, basin, forcing or reference IDs. No redacted local crosswalk found.
G2 https://github.com/links-ads/geoid-flood publisher repository search excerpt lacks authoritative footprint WKT datum/axes. No outcome files opened.
C1 https://mapping.emergency.copernicus.eu/about/how-to-harvest-cems-mapping-data/emergency-response-data/ documentation filter check. No verified field-only projection. Mixed activation details unsafe. Skip all such endpoints.
H1 https://www.hydrosheds.org/products/hydrobasins and https://data.hydrosheds.org/file/technical-documentation/HydroBASINS_TechDoc_v1c.pdf technical snippets describe hierarchy, no screened event crosswalk. No basin layer or point upload.
Other earlier sources remain context only. Hold all unresolved. No role or exposure change.
Pre-execution shell writer generation failed on BSD sed insert syntax. Empty b1crun.py preserved, never invoked. Created separate b1cwriter.py via Python. No scientific job attempted by sed.""")
extra.append(src.with_name('b1crun.py'))
G={r['event']:r for r in read(base/'components.csv')}
pairs=read(base/'pairs.csv')
assert len(G)==219 and len(pairs)==23871 and {(r['a'],r['b']) for r in pairs}==set(itertools.combinations(sorted(G),2))
assert all(g['current']=='DENY' for g in G.values()) and sum(g['switch']=='True' for g in G.values())==12
areas=defaultdict(list);coords=defaultdict(list);times=defaultdict(set);keys=set()
for line in meta.open():
 t=json.loads(line);e=t['event_id'];a=t['tile_id']
 keys.add((e,a,t['bbox_id']));areas[e,a].append(t);times[e].add(t['event_time'])
 coords[e].append([[float(v) for v in xy.split()] for xy in t['wkt'].split('((')[1].split('))')[0].split(',')[:-1]])
assert len(keys)==12236 and len(areas)==964 and sum(len(v)>1 for v in times.values())==17
ar=[]
for (e,a),ts in sorted(areas.items()):
 r=dict(event=e,area=a,tiles=len(ts),multidate=len(times[e])>1,source='G1',precision='timestamp as stored, precision unknown',basin='unknown',forcing='unknown',incident='unknown')
 for field in ['event_time','delineation_time_pre','delineation_time_post','utm_crs','s1_pre_products','s1_post_products','s2_pre_products']:
  r[field]='|'.join(sorted({str(v) for t in ts for v in (t[field] if isinstance(t[field],list) else [t[field]])}))
 ar.append(r)
save('areas',ar)
print('multi',sum(r['multidate'] for r in ar),sum('|' in r['event_time'] for r in ar),[(r['area'],r['event_time']) for r in ar if r['event']=='EMSR261'])
def cross(s):
 v=set(s.split('/'));return len(v)==2 and v<={'dev','validation','test'}
def priority(r):
 if r['priority']=='True':return 0 if 'EMSR712' in [r['a'],r['b']] or r['a']=='EMSR496' else 1
 if cross(r['roles60']) and float(r['edge_m'])<=100000:return 2
 return 3 if r['border'] else 4
pairs.sort(key=priority)
for r in pairs:
 d=float(r['edge_m']);days=float(r['gap_days'])
 regional=days<=45 and (d<=1500000 or bool(r['common_country']))
 broad=regional or days<=14 or bool(r['products'])
 assert (r['extended']=='True')==broad
 r['tier']='original' if r['block'] else 'regional' if regional else 'global' if broad else 'spatial' if d<=100000 else 'outside'
 r['direct']='|'.join(k for k,b in [('original',bool(r['block'])),('regional',bool(r['block']) or regional),('broad',broad or bool(r['block'])),('km50',d<=50000),('km100',d<=100000),('joint',r['tier']!='outside')] if b)
 r['priority_order']=priority(r)
 r['spatial_action']='hold overlap' if r['positive']=='True' else 'hold contact' if r['contact_only']=='True' else 'hold <=50' if d<=50000 else 'hold <=100' if d<=100000 else 'boundary hold' if r['border'] else 'outside 100, no clearance'
 r['decision']='DENY, pending attribution and signoff'
 r['action']='sealed hold'
 r['shared_forcing']=r['reference_reuse']=r['drainage']=r['signoff']='unknown'
 r['source_checks']='G1 G2 C1 H1'
 x,y=[times[r[k]] for k in 'ab']
 r['area_min_days']=min(abs((dt.datetime.fromisoformat(a)-dt.datetime.fromisoformat(b)).total_seconds()) for a in x for b in y)/86400
 r['shared_timestamp']=bool(x&y)
 r['area_review']='multiple timestamps' if max(len(x),len(y))>1 else 'single per ID'
 r['reference_date_match']=bool(set(G[r['a']]['delineation_time_post'].split('|'))&set(G[r['b']]['delineation_time_post'].split('|')))
assert Counter(r['tier'] for r in pairs)=={'original':190,'regional':223,'global':134,'spatial':193,'outside':23131}
screens=[];rep=[]
for name,expected in zip(['original','regional','broad','km50','km100','joint'],[(190,91,58,60,0,0),(413,50,143,35,15,53),(547,15,200,10,135,476),(222,93,19,55,1,2),(336,66,68,42,5,13),(740,11,208,9,145,730)]):
 edge=[r for r in pairs if name in r['direct'].split('|')]
 c={e:e for e in G}
 for r in edge:
  u,v=sorted(c[r[k]] for k in 'ab')
  if u!=v:c={e:u if x==v else x for e,x in c.items()}
 count=Counter(c.values())
 for e,g in G.items():g['map_'+name]=c[e]
 for r in pairs:r['path_'+name]=c[r['a']]==c[r['b']]
 pool=[e for e in G if G[e]['additional']=='False' and e!='EMSR712' and count[c[e]]==1]
 vals=(len(edge),len(count),max(count.values()),len(pool),*[sum(cross(r['roles'+s]) and r['path_'+name] for r in pairs) for s in ['30','60']])
 assert vals==expected,(name,vals)
 weights=sorted([int(G[e]['tiles']) for e in pool],reverse=True)
 screens.append(dict(screen=name,edges=vals[0],components=vals[1],largest=vals[2],main=vals[3],path30=vals[4],path60=vals[5],direct30=sum(cross(r['roles30']) for r in edge),direct60=sum(cross(r['roles60']) for r in edge),tiles=sum(weights),top2=sum(weights[:2])/sum(weights),europe=sum('Europe' in G[e]['regions'] for e in pool),verified='unknown'))
 for k in ['regions','countries']:
  for tag in sorted({v for g in G.values() for v in g[k].split('|')}):
   ids=[e for e,g in G.items() if tag in g[k].split('|')]
   rep.append(dict(screen=name,field=k,tag=tag,total=len(ids),connected=sum(count[c[e]]>1 for e in ids),main_singletons=sum(e in pool for e in ids),tiles=sum(int(G[e]['tiles']) for e in ids if e in pool)))
save('screens',screens);save('representation',rep);save('exposure',list(G.values()))
save('chronology',sorted([g for g in G.values() if g['additional']=='True'],key=lambda g:g['first']))
print(screens)
# Local ellipsoidal tangent projection on angular WKT segments.
def scales(lat):
 p=np.radians(lat);e2=0.0066943799901413165
 w=1-e2*np.sin(p)**2
 return np.array([6378137*np.cos(p)/np.sqrt(w),6378137*(1-e2)/w**1.5])*np.pi/180
def point_edge(p,q):
 v=np.roll(q,-1,axis=1)-q
 w=p[:,:,None]-q[:,None]
 u=np.clip((w*v[:,None]).sum(-1)/(v*v).sum(-1)[:,None],0,1)
 return np.linalg.norm(w-u[...,None]*v[:,None],axis=-1).min()
def projected(a,b):
 x,y=np.array(coords[a]),np.array(coords[b])
 origin=np.vstack([x.reshape(-1,2),y.reshape(-1,2)]).mean(0)
 assert np.ptp(np.r_[x[:,:,0].flatten(),y[:,:,0].flatten()])<180
 scale=scales(origin[1])
 x=(x-origin)*scale;y=(y-origin)*scale
 i,j=np.where(np.linalg.norm(x.mean(1)[:,None]-y.mean(1),axis=-1)<160000)
 assert len(i)
 return min(point_edge(x[i],y[j]),point_edge(y[j],x[i]))
for r in pairs:
 d=float(r['edge_m'])
 r['metric_lower_m']=d*.994-0.001 if d else 0
 r['metric_upper_m']=d*1.005+.001 if d else 0
 r['projected_m']=0 if not d else round(projected(r['a'],r['b']),3) if d<=101000 else ''
 r['projection_delta_m']=round(r['projected_m']-d,3) if r['projected_m']!='' else ''
 r['cutoff_uncertain']='|'.join(str(z) for z in (50000,100000) if r['metric_lower_m']<=z<=r['metric_upper_m'])
save('universe',pairs)
for name,rows in [('union740',[r for r in pairs if r['tier']!='outside']),('spatial193',[r for r in pairs if r['tier']=='spatial']),('priority',[r for r in pairs if priority(r)<4])]:save(name,rows)
print('spatial',Counter(r['spatial_action'] for r in pairs if r['tier']=='spatial'), 'delta',max(abs(r['projection_delta_m'] or 0) for r in pairs))
print([(r['a'],r['b'],r['projected_m'],r['cutoff_uncertain']) for r in pairs if priority(r) in [2,3]])
