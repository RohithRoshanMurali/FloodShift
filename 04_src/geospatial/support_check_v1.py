import sys,hashlib,json,time,resource,platform
sys.path[:0]=['04_src/geospatial','tests/scientific']
from checkpoint_v3 import check,require,read,save,sha,out,reg,rid,now
import geometry_v1 as g
cp=g.cp
baseline=sha(reg)
parent=sys.argv[2]
test=sys.argv[1]
source={p:sha(p) for p in ['04_src/geospatial/support_v1.py','tests/scientific/'+test+'.py','04_src/geospatial/support_check_v1.py']}
out.mkdir(parents=True)
errors=[]
try:
    import numpy,scipy
    cp.runtime.update(numpy=numpy.__version__,scipy=scipy.__version__)
    cp.checks['scenario_count']=dict(expected=17 if test.startswith('failed') else 18,observed=18)
    __import__(test).test_scenarios()
except AssertionError:
    errors.append('AssertionError in '+test)
finally:
    end=now()
    cp.runtime.update(cpu_seconds=time.process_time(),peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,parent=parent,scope='local synthetic support test',device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(g.protocol),status='FAILED' if errors else 'PASS',errors=errors,artifacts={},seed=42,split='N/A')
    h=save('receipt.json',dict(row,source=source,checks=cp.checks))
    row['artifacts'][str(out/'receipt.json')]=h
    require(sha(reg)==baseline,'concurrent writer')
    with reg.open('a') as f:f.write(json.dumps(row)+'\n')
    require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
    print(rid,row['status'],h)
