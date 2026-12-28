import numpy as np,scipy,csv,itertools
from scipy.stats import t,binom
record['runtime'].update(numpy=np.__version__,scipy=scipy.__version__)
def save(n,rows):
 with (out/(n+'.csv')).open('x') as stream:
  w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
exact=[]
for triple,single,want in [(0,20,87.60),(5,5,65.02),(15,15,82.81)]:
 B=triple+single;n=3*triple+single;cover=0
 for i,j in itertools.product(range(triple+1),range(single+1)):
  avg=(3*i+j)/n
  ss=(9*i+j)*(1-avg)**2+(9*(triple-i)+single-j)*avg**2
  half=t.ppf(.975,B-1)*np.sqrt(ss*B/(B-1))/n
  if abs(avg-.1)<=half:cover+=binom.pmf(i,triple,.1)*binom.pmf(j,single,.1)
 exact.append(dict(n=n,blocks=B,coverage=cover,zero=.9**B+.1**B))
 assert round(cover*100,2)==want
print(exact);save('exact',exact)
rng=np.random.default_rng(42)
N=20000;rows=[]
for B,kind,p,rho in itertools.product([10,20,30,60],['uniform','unequal','informative','dominant'],[.1,.02,.5],[0,.5,1]):
 sizes=np.ones(B,dtype=int)
 if kind in ['unequal','informative']:sizes[:B//2]=3
 if kind=='dominant':sizes[0]=B-1
 probs=np.full(B,p)
 if kind=='informative':probs=np.where(sizes>1,p*4/3,p*2/3)
 n=sizes.sum();truth=sizes@probs/n;scale=.10/np.sqrt(truth*(1-truth))
 v=np.where(rng.random((N,B))<rho,sizes*rng.binomial(1,probs,size=(N,B)),rng.binomial(sizes,probs,size=(N,B)))
 avg=v.sum(1)/n
 se=np.linalg.norm(v-avg[:,None]*sizes,axis=1)*np.sqrt(B/(B-1))/n*scale
 h=se*t.ppf(.975,B-1)
 c=np.mean(abs(avg-truth)*scale<=h)
 z=1.96;center=(c+z*z/(2*N))/(1+z*z/N);m=z*np.sqrt(c*(1-c)/N+z*z/(4*N*N))/(1+z*z/N)
 q=np.quantile(h,.9);deg=np.mean(se<1e-12)
 ok=B>=20 and sizes.max()/n<=.10 and center-m>=.93 and center+m<=.97 and deg<=.01
 rows.append(dict(blocks=B,design=kind,base_p=p,rho=rho,n=n,largest=sizes.max()/n,truth=truth,coverage=c,lo=center-m,hi=center+m,mean_width=2*h.mean(),p90_half=q,degenerate=deg,pass05=ok and q<=.05,pass03=ok and q<=.03))
save('simulation',rows)
print(len(rows),sum(r['pass05'] for r in rows),sum(r['pass03'] for r in rows))
for r in rows:
 if r['blocks']==60 and r['rho']==1 and (r['base_p']==.02 or r['design']=='uniform'):print(r)
