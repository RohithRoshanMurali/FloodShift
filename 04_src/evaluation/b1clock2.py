import copy,itertools,random,math
from statistics import mean
def encode(o):return json.dumps(o,sort_keys=True,separators=(',',':')).encode()
dummy=out/'synthetic';dummy.mkdir()
request=dummy/'request.json'
events=[];checks=[]
def check(key,v):
 assert v,key
 checks.append(key)
def custodian():
 # Only the closure holds the accepted versions. Request side gets a copy.
 keys=list(itertools.product(['E2','E4'],[42,43,44],['w0','w1','tile']))
 rows=[dict(arm=a,seed=s,key=k,p=[.25+i/128,.25,.50-i/128]) for i,(a,s,k) in enumerate(keys)]
 for i in range(0,len(rows),3):rows[i+2]["p"]=[(x+y)/2 for x,y in zip(rows[i]["p"],rows[i+1]["p"])]
 gold=dict(version=3,code='fixture-v1',config='cfg-4',manifest=['w0','w1'],rows=rows)
 anchor=sha(encode(gold))
 (dummy/'anchor.txt').write_text(anchor)
 truth=dummy/'truth.fake';truth.write_text('dummy only')
 used=False
 def gate(name,authorized=True,ready=True):
  nonlocal used
  log=dict(test=name,utc=now().isoformat(),reads=0)
  events.append(log)
  def require(ok,reason):
   if not ok:raise ValueError(reason)
  try:
   require(authorized,'unauthorized');require(ready,'early');require(not used,'replay')
   raw=request.read_bytes();obj=json.loads(raw)
   require(set(obj)==set(gold),'schema or replacement lock')
   for k in ['version','code','config','manifest']:require(obj[k]==gold[k],k)
   seen=[]
   for row in obj['rows']:
    require(set(row)=={'arm','seed','key','p'},'row fields')
    seen.append((row['arm'],row['seed'],row['key']))
    p=row['p']
    require(len(p)==3 and all(math.isfinite(x) and 0<=x<=1 for x in p) and abs(sum(p)-1)<1e-10,'probability')
   require(len(set(seen))==len(seen),'duplicate')
   require(seen==keys,'incomplete or wrong order')
   for i in range(0,len(rows),3):
    require(all(abs((x+y)/2-z)<1e-12 for x,y,z in zip(obj['rows'][i]['p'],obj['rows'][i+1]['p'],obj['rows'][i+2]['p'])),'reconstruction')
   require(sha(raw)==anchor,'anchored digest')
   used=True;log.update(reads=1,result='authorized')
   return truth.read_text()
  except (ValueError,KeyError,TypeError,OSError) as error:
   log.update(result='deny',reason=str(error));return None
 return gate,copy.deepcopy(gold)
gate,ref=custodian()
def attempt(name,edit=lambda d:None,**kwargs):
 d=copy.deepcopy(ref);edit(d);request.write_bytes(encode(d))
 check(name,gate(name,**kwargs) is None and events[-1]['reads']==0)
attempt('early',ready=False);attempt('unauthorized',authorized=False)
request.rename(dummy/'original.json')
check('absent file',gate('absent file') is None)
for k in ['code','config','version','manifest']:
 attempt('missing '+k,lambda d:d.pop(k))
 attempt('stale '+k,lambda d:d.update({k:2}))
attempt('missing arm',lambda d:d.update(rows=d['rows'][9:]))
attempt('missing seed',lambda d:d.update(rows=d['rows'][3:]))
attempt('missing window',lambda d:d['rows'].pop(0))
attempt('missing reconstructed output',lambda d:d['rows'].pop(2))
attempt('duplicate',lambda d:d['rows'].append(d['rows'][0]))
attempt('wrong order',lambda d:d['rows'].reverse())
attempt('key payload swap',lambda d:d['rows'][0].update(p=d['rows'][1]['p']))
for v in [float('nan'),float('inf'),-1,.75]:
 attempt('invalid '+str(v),lambda d:d['rows'][0]['p'].__setitem__(0,v))
def drift(d):
 for r in d['rows'][:3]:r.update(p=[.2,.3,.5])
attempt('coherent altered predictions',drift)
def replace(d):
 drift(d);d.update(lock=sha(encode(d)))
attempt('caller replacement lock',replace)
attempt('replacement manifest',lambda d:d.update(manifest=['x','y']))
request.write_bytes(encode(ref));check('intact',gate('intact')=='dummy only')
attempt('replay')
check('one read',sum(r['reads'] for r in events)==1)
(out/'access_log.json').write_text(json.dumps(events,indent=2))
# Synthetic counters only, no model.
def step(state,rng,batch):
 ids=[i for i,x,s in batch];values=[x for i,x,s in batch if s]
 if not values:return ids
 state['sum']+=sum(values)/len(values)
 for k in ['optimizer','scheduler','running','step']:state[k]+=1
 state['draw']=rng.random()
 return ids
state=dict.fromkeys(['optimizer','scheduler','running','step','sum'],0)
init=state.copy();rng=random.Random(42);before=rng.getstate()
empty=[('a',100,False),('b',-200,False)]
check('all empty',step(state,rng,empty)==['a','b'] and state==init and rng.getstate()==before)
other=init.copy();other_rng=random.Random(42);live=[('c',3,True)]
check('mixed',step(state,rng,empty+live)==['a','b','c'] and step(other,other_rng,live)==['c'] and state==other and rng.getstate()==other_rng.getstate())
def close(a,b):return abs(a-b)<1e-10
def score(tp,fp,fn):return tp/(tp+fp+fn) if tp+fn else None
check('dry and miss',score(0,1,0)==None and score(0,0,2)==0)
check('dry tile pooled',score(2,1,1)==.5)
def macro(v):return mean(map(mean,v))
check('paired seeds',close(macro([[.1,.2,.3],[-.1,0,.1]]),.1))
epochs=[[[.4,.5,.6],[.6,.7,.8]],[[.6]*3,[.6]*3]]
check('tuning tie',max(range(2),key=lambda i:(round(macro(epochs[i]),12),-i))==0)
def ratio(blocks):
 obs=[x for b in blocks for x in b];return mean(obs) if obs else None
check('multiplicity',close(ratio([[.3,.3,.3],[0],[0]]),.18) and ratio([[],[]]) is None)
ds=[[(.2,0),(.8,1)],[(.8,0)]]
bins=[[] for _ in range(10)]
for d in ds:
 for p,y in d:bins[min(9,int(p*10))].append((p,y,1/len(ds)/len(d)))
mass=[sum(w for p,y,w in b) for b in bins]
freq=[sum(y*w for p,y,w in b)/m if m else None for m,b in zip(mass,bins)]
check('reliability',sum(mass)==1 and mass[8]==.75 and close(freq[8],1/3) and freq[0]==None)
check('Brier',close(mean(mean((p-y)**2 for p,y in d) for d in ds),.34))
v=[('b',[.1,.1,.8],2),('a',[.8,.1,.1],1),('c',[.2,.5,.3],1)]
v.sort(key=lambda r:(-max(r[1]),r[0]))
risk=lambda n:mean(p.index(max(p))!=y for k,p,y in v[:n])
check('risk confidence ties',risk(1)==1 and risk(2)==.5 and close(risk(3),1/3))
check('membership',set([1,2])&set([2,3])=={2})
(out/'checks.json').write_text(json.dumps(checks,indent=2))
print(len(checks),len(events),sum(r['reads'] for r in events))
