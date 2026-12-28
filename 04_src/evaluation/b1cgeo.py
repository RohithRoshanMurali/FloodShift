import csv,numpy as np
from collections import defaultdict,Counter
record['runtime'].update(numpy=np.__version__)
base=out.parent/'20261228T072300Z_2cb40f97e5'
rows=list(csv.DictReader(open(base/'universe.csv')))
meta=next(P(p) for p in json.load(open(base/'inputs.json')) if p.endswith('metadata.jsonl'))
assert digest(meta)==json.load(open(base/'inputs.json'))[str(meta)]
coords=defaultdict(list)
for line in meta.open():
 t=json.loads(line)
 coords[t['event_id']].append([[float(v) for v in xy.split()] for xy in t['wkt'].split('((')[1].split('))')[0].split(',')[:-1]])
def save(n,rows):
 with (out/(n+'.csv')).open('x') as stream:
  w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
# Compare each tile pair at its own latitude, keeping every plausible pair.
def project(p,q):
 phi=np.radians((p[:,:,1].mean(1)+q[:,:,1].mean(1))/2)
 e=0.0066943799901413165;w=1-e*np.sin(phi)**2
 S=np.stack([np.cos(phi)/np.sqrt(w),(1-e)/w**1.5],1)*6378137*np.pi/180
 return (p-p[:,:1])*S[:,None],(q-p[:,:1])*S[:,None]
def edge(p,q):
 v=np.roll(q,-1,axis=1)-q
 w=p[:,:,None]-q[:,None]
 h=np.clip((w*v[:,None]).sum(-1)/(v*v).sum(-1)[:,None],0,1)
 return np.linalg.norm(w-h[...,None]*v[:,None],axis=-1).min(axis=(1,2))
def metric(x,y):
 x,y=map(np.array,(x,y))
 i,j=np.where(np.abs(x[:,:,1].mean(1)[:,None]-y[:,:,1].mean(1))<1.5)
 p,q=project(x[i],y[j])
 within=np.linalg.norm(p.mean(1)-q.mean(1),axis=-1)<140000
 p,q=p[within],q[within]
 return min(edge(p,q).min(),edge(q,p).min())
checks=[]
for r in rows:
 d=float(r['edge_m'])
 if d>101000:continue
 a,b=r['a'],r['b'];m=metric(coords[a],coords[b]) if d else 0
 checks.append(dict(a=a,b=b,spherical=d,activation_projection=r['projected_m'],tile_projection=round(m,3),delta=round(m-d,3),lower=r['metric_lower_m'],upper=r['metric_upper_m'],boundary=r['border'],method='archived topology' if not d else 'tile tangent',cutoff_change=(d<=50000)!=(m<=50000) or (d<=100000)!=(m<=100000)))
save('tile_check',checks)
print(len(checks),max(abs(r['delta']) for r in checks),sum(r['cutoff_change'] for r in checks),[r for r in checks if r['boundary'] or abs(r['delta'])>600][:6])
print('area',Counter(r['tier'] for r in rows if r['tier']!='outside' and float(r['area_min_days'])>float(r['gap_days'])+1e-7))
print('limits',[(r['a'],r['b']) for r in rows if r['cutoff_uncertain']])
tests=[]
def test(n,c):
 assert c,n
 tests.append(dict(name=n,result='PASS'))
def rect(l,r,b=0,t=3):return (l,r,b,t)
def contains(box,x,y):
 l,r,b,t=box;return l<=x<r and b<=y<t
def own(items,x,y):
 if len({i[3] for i in items})!=1:raise ValueError()
 return min((key for key,box,holes,z in items if contains(box,x,y) and not any(contains(h,x,y) for h in holes)),default=None)
A=((2,10),rect(0,4),[rect(1,2,1,2)],31);B=((10,1),rect(0,4),[],31);C=((2,2),rect(3,5),[],31)
test('numeric area and duplicate',own([B,A],2,1)==A[0])
test('numeric bbox partial',own([A,B,C],3,2)==C[0])
test('hole',own([A,B],1,1)==B[0] and own([A],1,1)==None)
test('shared boundary',own([A,((3,1),rect(4,7),[],31)],4,0)==(3,1))
bad={A[0]};owner=own([A,B],2,2)
test('invalid remains unscored',owner in bad and own([B,A],2,2)==owner)
try:own([A,(*B[:3],32)],0,0)
except ValueError:test('cross zone incompatible held',True)
else:raise AssertionError()
def box(l):return [[[l,-.001],[l,.001],[l+.01,.001],[l+.01,-.001]]]
for z in [50000,100000]:
 for change in [-1,0,1]:
  m=metric(box(5.99),box(6+np.degrees((z+change)/6378137)))
  test(str(z)+'m zone crossing '+str(change),abs(m-z-change)<.001 and (round(m,3)<=z)==(change<=0))
save('controls',tests)
print('focus',[(r['a'],r['b'],r['tile_projection']) for r in checks[:6]])
