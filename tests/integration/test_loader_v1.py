import numpy as np
import torch
from fixtures_v1 import FixtureDataset

def test_loader():
    x=np.broadcast_to(np.arange(6)[:,None,None],(6,256,256)).astype('float32')
    m=np.ones_like(x,bool)
    m[-1,0,0]=False
    y=np.full((256,256),255,np.uint8)
    def reader(k): return x,m,(10,0,20,0,-10,100)
    def target(k): return y,np.ones_like(y)
    for mode,n in zip(('E1','E2','E3','E4'),[2,4,5,6]):
        ds=FixtureDataset(['dry'],mode,reader)
        a=next(iter(torch.utils.data.DataLoader(ds,batch_size=1,num_workers=0)))
        assert 'y' not in a and 'score' not in a and a['x'].shape==(1,n,256,256)
        assert a['x'].dtype==torch.float32 and torch.equal(a['x'][0],ds[0]['x'])
        assert not a['common'][0,0,0] and a['common'].sum()==65535
        b=FixtureDataset(['dry'],mode,reader,target)[0]
        assert b['y'].dtype==torch.long and not b['score'].any() and b['geo']==ds[0]['geo']
        assert torch.equal(b['x'],ds[0]['x'])
    m[:]=False
    assert not ds[0]['common'].any()
    m[:]=True
    x[0,0,0]=np.inf
    try: ds[0]
    except ValueError: pass
    else: raise AssertionError('unsupported validity')
