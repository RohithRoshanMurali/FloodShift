"""C. Input-only support scenarios. Never serialize masks or modify source power."""
import hashlib
import numpy as np
from scipy import ndimage
BANDS=('pre_VV','pre_VH','post_VV','post_VH')

def scenarios(bits,native,zero,dem):
    result={}
    for i,k in enumerate(BANDS):
        result['native_'+k]=(native&(1<<i))==0
        result['positive_'+k]=(bits&(1<<i))==0
    result.update(pre=(bits&3)==0,post=(bits&12)==0,four=bits==0,DSM=dem,
                  common=(bits==0)&dem,nonnegative=((bits&~zero)==0)&dem)
    for i,k in enumerate(BANDS):
        result['omit_'+k]=((bits&(15^(1<<i)))==0)&dem
    return result

def hashes(tile,masks):
    return {key:hashlib.sha256(f'{tile}|{key}|{a.shape}|'.encode()+np.packbits(a,axis=None).tobytes()).hexdigest() for key,a in masks.items()}

def clusters(mask):
    n=int(mask.sum())
    if not n:return dict(components=0,largest=0,border5=0,occupied=0,max_cell=0)
    labs,num=ndimage.label(mask,structure=np.ones((3,3),bool))
    counts=mask.reshape(4,mask.shape[0]//4,4,mask.shape[1]//4).sum((1,3))
    return dict(components=int(num),largest=int(np.bincount(labs.ravel())[1:].max()),border5=n-int(mask[5:-5,5:-5].sum()),
                occupied=int((counts>0).sum()),max_cell=int(counts.max()))

def summaries(tile,masks,label=None,valid=None):
    area=tile.rsplit('-',1)[0]
    strata={'input':np.ones_like(masks['common'])}
    if label is not None:
        if not np.isin(label,[0,1,2,255]).all() or not np.isin(valid,[0,1]).all(): raise ValueError('codes')
        eligible=(label!=255)&(valid==1)
        strata={'eligible':eligible,**{str(k):eligible&(label==k) for k in (0,1,2)}}
    for name,domain in strata.items():
        total=int(domain.sum())
        base=domain&masks['common']
        for scenario,m in masks.items():
            loss=domain&~m
            lost=int(loss.sum())
            gain=int((domain&m&~base).sum())
            extra=int((base&~m).sum())
            yield dict(area=area,tile=tile,group=name,scenario=scenario,n=total,retained=total-lost,lost=lost,
                       recovered=gain,additional_loss=extra,delta_retained_pp=100*(gain-extra)/total if total else None,
                       loss_pct=100*lost/total if total else None,**clusters(loss))
