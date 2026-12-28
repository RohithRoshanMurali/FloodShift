import contextlib, io, json, sys
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'04_src/stage03b3'))
import drive_v3 as drive
import live_v3 as run
import test_stage03b3_v2 as v2

class Limit(Exception):
    def __init__(self,code,reason):
        self.resp=type('R',(dict,),dict(status=code))()
        self.content=json.dumps({'error':{'errors':[{'reason':reason}]}})

class Mock:
    def __init__(self,failures):
        self.failures=failures
        self.calls=0
    def execute(self,num_retries):
        self.calls+=1
        if self.failures:
            raise self.failures.pop(0)
        return 'ok'

def controls():
    proof=v2.controls()
    with contextlib.redirect_stdout(io.StringIO()),patch.object(drive.time,'sleep') as sleep:
        p=drive.Paced()
        req=Mock([Limit(403,'rateLimitExceeded'),Limit(429,'throttle')])
        assert p.run(req)=='ok' and req.calls==3 and p.retries==2
        assert [c.args[0] for c in sleep.call_args_list if c.args[0]>=15]==[15,30]
        for code,reason,n in [(403,'insufficientPermissions',1),(409,'conflict',1),(403,'rateLimitExceeded',6)]:
            req=Mock([Limit(code,reason)]*7)
            try:
                p.run(req)
                raise AssertionError('retry')
            except Limit:
                assert req.calls==n
    folder=run.BASE/'FS-03B3-DEV-001'
    events=[json.loads((folder/f'ledger-{i:07}.json').read_bytes()) for i in range(14)]
    ids=[json.loads((folder/'genesis.json').read_bytes())['first']]+[e['next'] for e in events]
    items=list(zip(ids,events))
    head,nxt=drive.check_chain(items,ids[0],'new',events[0])
    assert head==drive.HEAD
    tiles,_,_=run.baseline()
    done,last,pending,ready,interrupted=run.ledger_progress(events,tiles)
    assert not done and not ready and not interrupted and pending['attempt']==drive.ATTEMPT
    for bad in (items[:-1],items[:-1]+[(ids[-2],events[-1]|{'info':{}})]):
        try:
            drive.check_chain(bad,ids[0],'new',events[0])
            raise AssertionError('ledger drift')
        except ValueError:
            pass
    row=dict(seq=14,kind='open',phase='resume',release='new',prev=head,next='id15',session='fresh')
    drive.check_chain(items+[(nxt,row)],ids[0],'new',row)
    try:
        drive.check_chain(items+[(nxt,row)],ids[0],'new',events[0])
        raise AssertionError('stale')
    except ValueError:
        pass
    proof.update(drive_retry='bounded',ledger_prefix=head,verified_bytes=sum(
        e['info']['actual'] for e in events if e['kind']=='result'))
    return proof

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('no optimization')
    print(json.dumps(controls()))
