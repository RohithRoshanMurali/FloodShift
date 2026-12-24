import numpy as np
from alignment_v1 import scan, edges

def controls():
    rng=np.random.default_rng(42)
    a=rng.normal(size=(128,128))
    results={}
    for dy,dx in [(0,0),(-3,2),(2,-4),(4,4)]:
        b=np.roll(a,(dy,dx),axis=(0,1))
        b[30:40,40:47]=np.nan
        result=scan(edges(a),edges(b))
        results[str((dy,dx))]=dict(expected=[dy,dx],observed=[result['dy'],result['dx']])
    for name,blank in [('flat',np.ones_like(a)),('empty',np.full_like(a,np.nan))]:
        results[name]=dict(expected='unresolved',observed=scan(edges(blank),edges(a))['status'])
    return results

def test_alignment():
    assert all(x['expected']==x['observed'] for x in controls().values())
