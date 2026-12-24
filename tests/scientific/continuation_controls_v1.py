"""Subpixel sign convention controls, not a real SAR landmark extractor."""
import numpy as np

def locate(a):
    if not np.isfinite(a).all() or a.max()<=0: return None
    y,x=np.where(a>=a.max()*.8)
    if np.ptp(y)>5 or np.ptp(x)>5: return None
    i,j=np.unravel_index(a.argmax(),a.shape)
    if min(i,j,a.shape[0]-1-i,a.shape[1]-1-j)<1: return None
    def vertex(v):
        l,m,r=np.log(v)
        return .5*(l-r)/(l-2*m+r)
    cy,cx=np.indices(a.shape)
    return np.array([[(cx*a).sum()/a.sum()-32,32-(cy*a).sum()/a.sum()],
                     [j+vertex(a[i,j-1:j+2])-32,32-i-vertex(a[i-1:i+2,j])]])

def controls():
    y,x=np.indices((65,65))
    def target(e,n): return np.exp(-((x-32-e)**2+(y-32+n)**2)/8)
    values=[0,-.5,.5,-1,1,-2,2]
    rows=[]
    for e in values:
        for n in values:
            got=locate(target(e,n))
            want=np.array([e,n])
            ok=got is not None and np.all(abs(got-want)<=.25) and np.all((want==0)|(got*want>0))
            rows.append(dict(expected=[e,n],observed=None if got is None else got.tolist(),passed=bool(ok)))
    for key,z in [('ambiguous',target(-10,0)+target(10,0)),('absent',np.zeros_like(x))]:
        got=locate(z)
        rows.append(dict(expected=key+' abstain',observed=None if got is None else got.tolist(),passed=got is None))
    return rows
