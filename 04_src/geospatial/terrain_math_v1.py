"""D18. Float64 derivatives on DSM only. Never pad a real tile."""
import numpy as np

def derivative(z,dx,dy):
    if not (dx>0 and dy>0):raise ValueError('spacing')
    z=np.asarray(z,dtype=np.float64)
    valid=np.isfinite(z)
    ok=np.ones((z.shape[0]-2,z.shape[1]-2),bool)
    for i in range(3):
        for j in range(3):ok &= valid[i:i+ok.shape[0],j:j+ok.shape[1]]
    e=np.full_like(z,np.nan);n=e.copy()
    e[1:-1,1:-1]=np.where(ok,(z[1:-1,2:]-z[1:-1,:-2])/(2*dx),np.nan)
    n[1:-1,1:-1]=np.where(ok,(z[:-2,1:-1]-z[2:,1:-1])/(2*dy),np.nan)
    s=np.degrees(np.arctan(np.hypot(e,n)))
    return e,n,s

def relation(a,b):
    x=min(a[2],b[2])-max(a[0],b[0])
    y=min(a[3],b[3])-max(a[1],b[1])
    tol=1e-6
    if min(x,y)<-tol:kind='gap'
    elif max(x,y)<=tol:kind='corner'
    elif x<=tol:kind='EW'
    elif y<=tol:kind='NS'
    else:kind='overlap'
    return kind,x,y

def quant(a):
    v=a[np.isfinite(a)]
    return [float(x) for x in np.quantile(v,[.5,.9,.99,1])] if v.size else [None]*4

def steps(a,b):
    # Each row runs west to east or north to south across a boundary.
    seam=b[:,0]-a[:,-1]
    inner=np.concatenate([np.diff(a,axis=1),np.diff(b,axis=1)],axis=1)
    q=quant(abs(seam));ref=quant(abs(inner))
    known=q[1] is not None and ref[2] is not None
    hits=abs(seam)>ref[2] if known else np.zeros(len(seam),bool)
    edges=np.diff(np.r_[0,hits.astype(int),0])
    runs=(np.flatnonzero(edges==-1)-np.flatnonzero(edges==1)).tolist()
    return dict(n=len(seam),valid=int(np.isfinite(seam).sum()),interior_valid=int(np.isfinite(inner).sum()),
                signed=quant(seam),absolute=q,inner_signed=quant(inner),inner_absolute=ref,
                runs=runs,flag=q[1]>ref[2] if known else None)
