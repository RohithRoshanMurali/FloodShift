import numpy as np
from fixtures_v1 import slope, eligibility, power, windows, rebuild, channels

def test_support():
    y=np.array([[0,1],[2,255]],dtype='uint8')
    assert eligibility(y,np.ones_like(y)).sum()==3
    assert not eligibility(y,np.zeros_like(y)).any()
    try: eligibility(y+4,np.ones_like(y))
    except ValueError: pass
    else: raise AssertionError('codes')
    raw=np.array([np.nan,np.inf,0,-1,1,10,100,15928.])
    db,ok=power(raw,np.array([1]*6+[0,1],bool))
    assert ok.tolist()==[False]*4+[True,True,False,True]
    assert np.isnan(db[~ok]).all() and db[4]==0 and db[5]==10 and db[7]>40
    assert raw[-1]==15928

def test_terrain():
    y,x=np.indices((9,9))
    for a,b in [(0,0),(1,0),(0,-2),(.3,.4)]:
        z=10*(x*a-y*b)
        east,north,angle=slope(z,np.ones_like(z,bool))
        for arr,want in [(east,a),(north,b),(angle,np.degrees(np.arctan(np.hypot(a,b))))]:
            assert np.allclose(arr[1:-1,1:-1],want,rtol=0,atol=1e-10)
            assert np.isnan(arr[[0,-1]]).all() and np.isnan(arr[:,[0,-1]]).all()
    z[4,4]=np.nan
    assert np.isnan(slope(z,np.ones_like(z,bool))[2]).sum()==41
    for tile in (x[:,:4],x[:,4:]):
        assert np.isnan(slope(tile,np.ones_like(tile,bool))[2][:,[0,-1]]).all()

def test_windows():
    arr=np.arange(1024**2).reshape(1024,1024)
    for stride,n in [(256,16),(128,49)]:
        ws=list(windows(stride))
        assert len(ws)==n
        parts=[(i,j,arr[i:i+256,j:j+256]) for i,j in ws]
        assert np.array_equal(rebuild(parts,stride),arr)
        for bad in [parts[:-1],parts+[parts[0]]]:
            try: rebuild(bad,stride)
            except ValueError: pass
            else: raise AssertionError('incomplete')
    cube=np.broadcast_to(np.arange(6)[:,None,None],(6,4,4))
    for mode,ids in zip(('E1','E2','E3','E4'),([2,3],range(4),range(5),range(6))):
        assert list(channels(cube,mode)[:,0,0])==list(ids)
