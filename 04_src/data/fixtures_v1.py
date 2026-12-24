"""Private CPU fixtures. Caller supplies confirmed linear sigma0 and support."""
import numpy as np

def eligibility(y,v):
    if y.shape!=v.shape or not np.isin(y,[0,1,2,255]).all() or not np.isin(v,[0,1]).all():
        raise ValueError('codes or shape')
    return (y!=255)&(v==1)

def power(raw,support):
    ok=np.isfinite(raw)&(raw>0)&support
    db=np.full(raw.shape,np.nan,dtype=np.float64)
    db[ok]=10*np.log10(raw[ok].astype(np.float64))
    return db,ok

def slope(z,valid):
    z=z.astype(np.float64)
    ok=np.lib.stride_tricks.sliding_window_view(np.isfinite(z)&valid,(3,3)).all((-1,-2))
    east,north=np.full((2,*z.shape),np.nan)
    east[1:-1,1:-1]=np.where(ok,(z[1:-1,2:]-z[1:-1,:-2])/20,np.nan)
    north[1:-1,1:-1]=np.where(ok,(z[:-2,1:-1]-z[2:,1:-1])/20,np.nan)
    return east,north,np.degrees(np.arctan(np.hypot(east,north)))

def windows(stride=256):
    if stride not in (128,256): raise ValueError('stride')
    for i in range(0,769,stride):
        for j in range(0,769,stride): yield i,j

def rebuild(parts,stride=256):
    expected=set(windows(stride))
    result=None
    count=np.zeros((1024,1024),np.uint8)
    for i,j,p in parts:
        if (i,j) not in expected or p.shape[-2:]!=(256,256): raise ValueError('window')
        expected.remove((i,j))
        if result is None: result=np.zeros((*p.shape[:-2],1024,1024),p.dtype if stride==256 else np.float64)
        if p.shape[:-2]!=result.shape[:-2]: raise ValueError('channels')
        result[...,i:i+256,j:j+256]+=p
        count[i:i+256,j:j+256]+=1
    if expected or not count.all(): raise ValueError('gap')
    return result if stride==256 else result/count

def channels(x,variant):
    # pre VV,VH then event VV,VH then DSM then slope
    return x[{'E1':[2,3],'E2':[0,1,2,3],'E3':[0,1,2,3,4],'E4':list(range(6))}[variant]]

class FixtureDataset:
    """Map-style CPU dataset. Input reader returns cube, per-channel masks and location."""
    def __init__(self,keys,variant,reader,target_reader=None):
        self.keys=tuple(keys)
        self.variant=variant
        self.reader=reader
        self.target_reader=target_reader

    def __len__(self): return len(self.keys)

    def __getitem__(self,i):
        import torch
        key=self.keys[i]
        x,m,geo=self.reader(key)
        if x.shape!=(6,256,256) or m.shape!=x.shape or m.dtype!=bool or not np.isfinite(x[m]).all():
            raise ValueError('invalid inputs')
        common=m.all(axis=0)
        item=dict(id=key,geo=geo,x=torch.tensor(channels(x,self.variant),dtype=torch.float32),
                  support=torch.tensor(channels(m,self.variant)),common=torch.tensor(common))
        if self.target_reader is not None:
            y,v=self.target_reader(key)
            if y.shape!=common.shape: raise ValueError('target dimensions')
            item.update(y=torch.tensor(y,dtype=torch.long),score=torch.tensor(common&eligibility(y,v)))
        return item
