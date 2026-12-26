import numpy as np
from support_v1 import scenarios,clusters,hashes,summaries

def test_scenarios():
    b=np.zeros((16,16),np.uint8)
    z=b.copy()
    native=b.copy()
    d=np.ones(b.shape,bool)
    b[0,:4]=[1,2,4,8]
    z[0,:3]=[1,2,4]
    b[1,1]=3
    native[1,1]=3
    d[8,8]=False
    m=scenarios(b,native,z,d)
    assert len(m)==18 and m['common'].sum()==250 and m['nonnegative'].sum()==253
    assert m['omit_pre_VV'].sum()==251 and not m['nonnegative'][0,3]
    assert m['pre'].sum()==253 and m['post'].sum()==254
    assert clusters(~m['common'])==dict(components=2,largest=5,border5=5,occupied=2,max_cell=5)
    before=hashes('toy',m)
    label=np.full_like(b,255)
    valid=np.ones_like(b)
    assert all(r['n']==0 and r['loss_pct'] is None for r in summaries('toy',m,label,valid))
    label[0]=2
    mask=[r for r in summaries('toy',m,label,valid) if r['group']=='2' and r['scenario']=='common'][0]
    assert mask['lost']==4 and mask['n']==16
    assert before==hashes('toy',scenarios(b,native,z,d))
