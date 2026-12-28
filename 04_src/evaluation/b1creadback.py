import csv,collections
def read(i,name):return list(csv.DictReader(open(out.parent/json.loads(lines[i])['run_id']/(name+'.csv'))))
r=read(43,'universe')
u=read(43,'union740')
s=read(43,'spatial193')
assert len(r)==23871 and len(u)==740 and len(s)==193
key=lambda r:(r['a'],r['b'])
assert set(map(key,u))=={key(x) for x in r if x['block'] or x['extended']=='True' or float(x['edge_m'])<=100000}
assert set(map(key,s))=={key(x) for x in u if not x['block'] and x['extended']=='False'}
assert len(read(43,'chronology'))==9 and len(read(43,'exposure'))==219
g=read(44,'tile_check')
assert len(g)==337 and all(x['cutoff_change']=='False' for x in g)
stats=read(45,'simulation')
assert len(stats)==144 and sum(x['pass05']=='True' for x in stats)==31 and sum(x['pass03']=='True' for x in stats)==10
events=json.load(open(out.parent/json.loads(lines[47])['run_id']/'access_log.json'))
assert len(events)==27 and [e['test'] for e in events if e['reads']]==['intact']
assert [e['reason'] for e in events if e['test']=='coherent altered predictions']==['anchored digest']
assert all(x['decision'].startswith('DENY') for x in u)
focus=[]
for x in u:
 gap=float(x['area_min_days'])
 new=(gap<=45 and (float(x['edge_m'])<=1500000 or x['common_country'])) or gap<=14
 if float(x['gap_days'])+.00001<gap:
  focus.append(dict(a=x['a'],b=x['b'],tier=x['tier'],envelope=x['gap_days'],nearest=gap,still_in_time_screen=bool(new),decision='retain original hold'))
with (out/'timing_sensitivity.csv').open('x') as stream:
 w=csv.DictWriter(stream,fieldnames=list(focus[0]));w.writeheader();w.writerows(focus)
print('timing',len(focus),[x for x in focus if not x['still_in_time_screen']])
print('spatial',len({e for x in s for e in key(x)}),sum(bool(x['common_country']) for x in s),sum(x['reference_date_match']=='True' for x in s))
print('priority',len(read(43,'priority')))
for x in read(43,'priority'):print(x['a'],x['b'],x['tier'],x['gap_days'],x['edge_m'])
print('rare',[(k,sum(x['pass05']=='True' for x in stats if x['base_p']==k)) for k in ['0.02','0.1','0.5']])
assert all(len(read(43,k))==n for k,n in [('areas',964),('screens',6)])
(out/'readback.json').write_text(json.dumps(dict(union=len(u),spatial=len(s),scenarios=len(stats),lock_attempts=len(events),reads=1,priority=len(read(43,'priority')),spatial_ids=len({e for x in s for e in key(x)}),common_country=sum(bool(x['common_country']) for x in s),matching_post_reference_date=sum(x['reference_date_match']=='True' for x in s)),indent=2))
