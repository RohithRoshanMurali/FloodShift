"""Only predictor arrays and their masks are accessible through InputWindows."""
import numpy as np

def feature(power,native):
    ok=native&np.isfinite(power)&(power>0)
    db=np.full(power.shape,np.nan,np.float64)
    db[ok]=10*np.log10(power[ok].astype(np.float64))
    return db.astype('float32'),ok

def targets(y,v,common):
    if y.shape!=v.shape or v.shape!=common.shape or not np.isin(y,[0,1,2,255]).all() or not np.isin(v,[0,1]).all():
        raise ValueError('invalid target')
    ok=(y!=255)&(v==1)
    return ok,ok&common

def records(tile,tr):
    from affine import Affine
    event,area,bbox=tile.split('-')
    return [dict(id=f'{tile}_r{i:04}_c{j:04}',tile=tile,event_id=event,tile_id=area,bbox_id=bbox,
            row=i,col=j,width=256,height=256,crs='EPSG:32632',affine=list(tr*Affine.translation(j,i))[:6])
            for i in range(0,1024,256) for j in range(0,1024,256)]

def validate(rows,expected):
    if len(rows)!=len(expected) or len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate or gap')
    for r,e in zip(rows,expected):
        if any(r.get(k)!=v for k,v in e.items()):raise ValueError('invalid window')

def cut(a,r):
    i,j=r['row'],r['col']
    return a[...,i:i+256,j:j+256]

class InputWindows:
    def __init__(self,rows,grids,reader,channels):
        validate(rows,[r for t,tr in grids.items() for r in records(t,tr)])
        self.rows=rows
        self.reader=reader
        self.channels=channels
    def __len__(self):return len(self.rows)
    def __getitem__(self,k):
        import torch
        r=self.rows[k]
        x,m=self.reader(r['tile'])
        ids=self.channels
        v=cut(x,r)[ids]
        ok=cut(m,r)[ids]
        paired=cut(m[6],r)
        if not np.array_equal(np.isfinite(v),ok) or not np.isnan(v[~ok]).all():raise ValueError('support')
        return dict(id=r['id'],x=torch.tensor(v),support=torch.tensor(ok),paired=torch.tensor(paired),
                    affine=torch.tensor(r['affine'],dtype=torch.float64),crs=r['crs'])

class ScoredWindows:
    def __init__(self,inputs,reader):
        self.inputs=inputs
        self.reader=reader
    def __len__(self):return len(self.inputs)
    def __getitem__(self,k):
        import torch
        obj=self.inputs[k]
        r=self.inputs.rows[k]
        y,v=cut(self.reader(r['tile']),r)
        ok,score=targets(y,v,obj['paired'].numpy())
        return dict(obj,y=torch.tensor(y,dtype=torch.long),validity=torch.tensor(v,dtype=torch.bool),
                    eligible=torch.tensor(ok),score=torch.tensor(score))
