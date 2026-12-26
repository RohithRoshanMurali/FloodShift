import numpy as np
from terrain_math_v1 import derivative,steps,relation

def controls():
    tests={}
    y,x=np.indices((24,32))
    for name,dx,dy,a,b in [('flat',10,10,0,0),('east',10,10,1,0),('north',10,10,0,1),('negative',10,10,-.3,-.4),('rectangular',7,13,-.6,.8)]:
        z=a*x*dx-b*y*dy
        e,n,s=derivative(z,dx,dy)
        expected=np.zeros(z.shape,bool);expected[1:-1,1:-1]=True
        tests[name]=bool(np.array_equal(np.isfinite(s),expected) and
            np.max(abs(e[expected]-a))<1e-12 and np.max(abs(n[expected]-b))<1e-12 and
            np.max(abs(s[expected]-np.degrees(np.arctan(np.hypot(a,b)))))<=1e-6)
    z=z.astype(float);z[9,9]=np.nan
    expected[8:11,8:11]=False
    tests['missing']=np.array_equal(np.isfinite(derivative(z,7,13)[2]),expected)
    a=x.astype(float);b=a+32
    tests['smooth']=not steps(a[:,-6:],b[:,:6])['flag']
    tests['jump']=steps(a[:,-6:],b[:,:6]+80)['flag']
    whole=derivative(np.concatenate([a,b],axis=1),10,10)[2]
    tests['synthetic_halo']=bool(all(np.allclose(derivative(t,10,10)[2][1:-1,1:-1],whole[1:-1,i+1:i+31],rtol=0,atol=1e-6) for t,i in [(a,0),(b,32)]))
    for name,box in [('EW',(10,0,20,10)),('NS',(0,-10,10,0)),('corner',(10,10,20,20)),('gap',(11,0,21,10)),('overlap',(9,0,19,10))]:
        tests[name]=relation((0,0,10,10),box)[0]==name
    return tests

def test_terrain_controls():
    assert all(controls().values())
