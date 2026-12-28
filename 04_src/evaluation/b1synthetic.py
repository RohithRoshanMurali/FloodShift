import csv,itertools,math
import numpy as np,scipy
from scipy.stats import t
from scipy.spatial import cKDTree
record['runtime'].update(numpy=np.__version__,scipy=scipy.__version__)
rng=np.random.default_rng(42)
def save(n,rows):
 with (out/(n+'.csv')).open('x') as stream:
  w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
tests=[]
def check(name,ok):
 assert ok,name
 tests.append(dict(test=name,result='pass'))
def deny(name,fn):
 try:fn()
 except (ValueError,PermissionError,FileNotFoundError):check(name,True);return
 raise AssertionError(name)
def transform(x,m,n):
 v=x[:n].copy();valid=m[:n].copy()&np.isfinite(v)
 valid[:4]&=v[:4]>0
 z=np.zeros_like(v)
 for i in range(n):
  a=v[i][valid[i]]
  z[i][valid[i]]=((10*np.log10(a) if i<4 else a)-1)/2
 return finite(z)
def finite(z):
 if not np.isfinite(z).all():raise ValueError()
 return z
x=rng.uniform(1,4,(6,7,7));m=np.ones_like(x,bool)
m[:,0,0]=False;m[1,3,3]=False;m[4:]=False
x[0,2,:4]=[np.inf,np.nan,0,-1]
z=transform(x,m,4)
check('channel holes and domain',not z[1,3,3] and z[0,3,3]!=0 and not z[0,2,:4].any())
y=x.copy();y[~m]=rng.normal(size=(~m).sum())
check('masked payload and absent terrain',np.array_equal(transform(x,m,6),transform(y,m,6)) and not transform(x,m,6)[4:].any())
m[4:]=True
check('terrain and support independent E2',np.array_equal(z,transform(y,m,4)))
deny('nonfinite output',lambda:finite(np.array([np.inf])))
def batch(ids,score,state):
 if sorted(ids)!=[0,1,2]:raise ValueError()
 windows=[(i,np.pad(transform(x+i,m,4),((0,0),(1,1),(1,1)))) for i in sorted(ids)]
 if score is not None and score.sum():state.append(int(score.sum()))
 return np.stack([a for _,a in windows])
state=[];s=np.zeros((3,7,7),bool)
b=batch([2,1,0],s,state)
check('empty state',not state and not b[:,:,0].any())
s[1,1,1]=True
check('mixed single cell no target selection paired mask invariant',np.array_equal(b,batch([1,0,2],s,state)) and state==[1] and np.array_equal(b,batch([0,1,2],None,state)))
check('short final batch',list(map(len,[b[i:i+2] for i in range(0,3,2)]))==[2,1])
deny('dropped window',lambda:batch([0,1],s,state))
u=z.copy();u[:,0,0]=3
check('local vs global',np.array_equal(u[:,2:5,2:5],z[:,2:5,2:5]) and u.mean()!=z.mean())
u[:,3,3]+=1;check('local perturbation',u[:,2:5,2:5].sum()!=z[:,2:5,2:5].sum())
def cells(a,b):return set(itertools.product(range(a,b),range(3)))
A=cells(0,3);B=cells(2,5)
owners=lambda seq:{p:min(k for k,v in seq if p in v) for p in set.union(*(v for k,v in seq))}
seq=[('a',A),('b',B),('c',A)]
o=owners(seq);missing={('a',(2,1))}
check('duplicate partial contact',len(A&B)==3 and A==seq[2][1] and not A&cells(3,5))
check('ownership no replacement',o==owners(seq[::-1]) and len(o)==15 and (o[2,1],(2,1)) in missing)
check('hole', (1,1) not in owners([('a',A-{(1,1)})]))
geo=job.with_name('b1audit3.py');extra.append(geo)
code=geo.read_text()
exec(code[code.index('def xyz'):code.index('V={}')]+code[code.index('def dot'):code.index('def cross')])
def rect(l):
 return xyz(np.array([(l,0),(l,.01),(l+.01,.01),(l+.01,0)]))[None]
for limit in (50000,100000):
 for offset in (-1,0,1):
  V={'a':rect(5.99),'b':rect(6+np.degrees((limit+offset)/radius))}
  trees={k:cKDTree(v.reshape(-1,3)) for k,v in V.items()}
  d=gap('a','b')
  check('zone31/32 '+str(limit+offset),abs(d-limit-offset)<.01 and (d<=limit)==(offset<=0))
check('antipodal sentinel',np.isinf(vertex_arc(rect(0),rect(170))))
fake=out/'synthetic';fake.mkdir()
files=[fake/n for n in ('manifest','E2','E4')]
truth=fake/'dummy'
truth.write_text('synthetic')
def unlock(lock):
 if lock is None or lock!=[digest(p) for p in files]:raise PermissionError()
 return truth.read_text()
deny('early',lambda:unlock(None))
for p in files:p.write_text(p.name)
lock=[digest(p) for p in files]
check('mock unlock',unlock(lock)=='synthetic')
files[-1].rename(fake/'moved')
deny('missing',lambda:unlock(lock))
files[-1].write_text('altered')
deny('altered',lambda:unlock(lock))
files[-1].write_text('E4');files[0].write_text('drift')
deny('drift',lambda:unlock(lock))
save('checks',tests)
rows=[]
for (dev,val,n),loss,dry,sd,rho in itertools.product([(18,6,6),(36,12,12),(30,10,20),(24,10,26),(24,6,30),(30,10,45),(30,10,60)],[0,.1,.25,.4],[0,.25,.5],[.05,.1,.15],[0,.5,1]):
 kept=math.floor(n*(1-loss));pos=math.floor(kept*(1-dry));sizes=[1]*pos if not rho else [3]*(pos//4)+[1]*(pos//4+pos%4)
 k=len(sizes);neff=pos**2/((1-rho)*pos+rho*sum(x*x for x in sizes)) if pos else 0
 h=t.ppf(.975,k-1)*sd/neff**.5 if k>1 else math.inf
 rows.append(dict(dev=dev,val=val,test=n,loss=loss,dry_fraction=dry,positive=pos,dry=kept-pos,sd=sd,rho=rho,positive_blocks=k,dry_blocks_if_independent=kept-pos,neff=neff,normal=1.96*sd/neff**.5,t95=h,within03=k>=20 and h<=.03,within05=k>=20 and h<=.05,calibration_capacity=val>=10))
save('planning',rows)
rows=[]
for n,skew,cluster in itertools.product([6,12,20,30,46,60],[False,True],[False,True]):
 sizes=[3]*(n//4)+[1]*(n//4+n%4) if cluster else [1]*n
 k=len(sizes);x=(rng.binomial(1,.1,(10000,k))-.1)/3 if skew else rng.normal(0,.1,(10000,k))
 mean=x@sizes/n
 naive=np.repeat(x,sizes,axis=1).std(axis=1,ddof=1)/np.sqrt(n)
 se=np.linalg.norm((x-mean[:,None])*sizes,axis=1)*np.sqrt(k/(k-1))/n
 rows.append(dict(n=n,blocks=k,skew=skew,cluster=cluster,naive_t=np.mean(abs(mean)<=naive*t.ppf(.975,n-1)),block_t=np.mean(abs(mean)<=se*t.ppf(.975,k-1)),zero_se=np.mean(se<1e-12)))
save('coverage',rows)
print(len(tests),[r for r in rows if r['n']==20])
for sd in [.05,.1,.15]:
 print(sd,[next(n for n in range(2,500) if t.ppf(.975,n-1)*sd/math.sqrt(n)<=w) for w in [.03,.05]])
