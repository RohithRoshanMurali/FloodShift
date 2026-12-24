"""Diagnostic offsets only. Positive dy/dx means features farther down/right in B."""
import numpy as np

def edges(a):
    # Smooth only complete 5x5 neighborhoods, then central differences.
    z=a.astype(np.float64)
    for axis in [0,1]:
        z=np.lib.stride_tricks.sliding_window_view(z,5,axis=axis).mean(axis=-1)
    return np.hypot(z[2:,1:-1]-z[:-2,1:-1],z[1:-1,2:]-z[1:-1,:-2])

def scan(a,b):
    # Fixed interior and fixed support over the entire -4..4 search.
    aa=a[4:-4,4:-4]
    valid=np.isfinite(aa)
    for i in range(9):
        for j in range(9):
            valid &= np.isfinite(b[i:i+aa.shape[0],j:j+aa.shape[1]])
    y,x=np.nonzero(valid)
    result=dict(n=int(y.size),status='unresolved',dy=None,dx=None,zero=None,peak=None,margin=None)
    if y.size<1024: return result
    u=aa[y,x]
    u=u-u.mean()
    den=np.sqrt(np.sum(u*u))
    if den==0: return result
    scores=[]
    for i in range(9):
        for j in range(9):
            v=b[y+i,x+j]
            v=v-v.mean()
            scale=den*np.sqrt(np.sum(v*v))
            if scale==0: return result
            scores.append((float(np.sum(u*v)/scale),i-4,j-4))
    result['zero']=scores[40][0]
    scores.sort(reverse=True)
    best,dy,dx=scores[0]
    margin=best-scores[1][0]
    if margin>0:
        result.update(status='boundary' if max(abs(dy),abs(dx))==4 else 'candidate',
                      dy=dy,dx=dx,peak=best,margin=margin)
    return result
