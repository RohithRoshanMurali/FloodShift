import json,sys,contextlib,io
from unittest.mock import patch
from types import SimpleNamespace as Obj
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'04_src/stage03b3'))
import test_stage03b3_v3 as v3
import live_v4 as run
import drive_v4 as drive

def controls():
    proof=v3.controls()
    folder=run.BASE/'FS-03B3-DEV-001'
    events=[json.loads((folder/f'ledger-{i:07}.json').read_bytes()) for i in range(30)]
    first=json.loads((folder/'genesis.json').read_bytes())['first']
    items=list(zip([first]+[e['next'] for e in events],events))
    hold=events[-1]
    head,nxt=drive.check_chain(items,first,'new',hold)
    assert head==drive.CAPACITY_HOLD
    tiles,_,rows=run.baseline()
    done,_,pending,ready,interrupted=run.ledger_progress(events,tiles)
    assert not run.reconcile(rows[:57],events)
    assert len(done)==1 and not pending and not ready and not interrupted
    assert done[0]['attempt']==drive.FIRST_DONE
    used=sum(e['info']['bytes'] for e in events if e['kind'] in run.TERMINAL)
    assert used==328749481
    denied=[]
    def deny(name,fn):
        try:
            fn()
        except ValueError:
            denied.append(name)
        else:
            raise AssertionError(name)
    deny('obsolete receipt',lambda:drive.check_chain(items,first,'new',events[14]))
    deny('rollback',lambda:drive.check_chain(items[:-1],first,'new',hold))
    deny('changed stop',lambda:drive.check_chain(items[:-1]+[(items[-1][0],hold|{'info':{}})],first,'new',hold))
    row=dict(seq=30,prev=head,release='new',kind='open',phase='resume',next='31',session='fresh')
    extension=items+[(nxt,row)]
    drive.check_chain(extension,first,'new',row)
    deny('replayed hold',lambda:drive.check_chain(extension,first,'new',hold))
    later=dict(seq=31,prev=drive.digest(drive.encode(row)),release='new',kind='hold',
               next='32',session='fresh',info=hold['info'])
    deny('new hold',lambda:drive.check_chain(extension+[('31',later)],first,'new',later))
    quota=Obj(quota=lambda:5478500456272)
    with patch.object(run.shutil,'disk_usage',return_value=Obj(free=115508174848)):
        corrected=run.capacity(quota,done,used)
        assert corrected['one_time_bytes']==260000000
        assert corrected['projected']==46425211398
        after=run.capacity(quota,done,used+67000000)
        assert after['forecast']==corrected['forecast'] and after['projected']==corrected['projected']+67000000
        two=run.capacity(quota,done+done,used+67000000+68749481)
        assert two['one_time_bytes']==327000000 and two['projected']<two['cap']
        deny('working cap',lambda:run.capacity(quota,done,93000000000))
        deny('quota',lambda:run.capacity(Obj(quota=lambda:5000),done,used))
    with patch.object(run.shutil,'disk_usage',return_value=Obj(free=11999999999)):
        deny('scratch',lambda:run.capacity(quota,done,used))
    proof.update(recovery_rejections=denied,capacity_fixture=corrected['projected'],hold=head)
    return proof

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('no optimization')
    print(json.dumps(controls()))
