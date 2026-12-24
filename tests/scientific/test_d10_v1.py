from grid_v1 import compare

def controls():
    base = dict(shape=[1024,1024],crs='EPSG:32632',tags={'AREA_OR_POINT':'Area'},
                transform=[10,0,0,0,-10,0],bounds=[0,-10240,10240,0])
    cases = {}
    for name,idx,delta,ok in [
        ('exact',2,0,True),('roundoff',0,1e-13,True),('below',2,9e-7,True),
        ('boundary',5,1e-6,True),('above',2,1.01e-6,False),('half',2,5,False),
        ('whole',5,10,False),('scale',0,.001,False),('shear',1,1e-12,False),
        ('rotation',3,.01,False),('flip',4,20,False),('singular',0,-10,False),
        ('nan',2,float('nan'),False)]:
        t=base['transform'].copy()
        t[idx]+=delta
        if name=='rotation':
            t[1]=.01
        a,b,c,d,e,f=t
        cases[name]=(dict(base,transform=t,bounds=[c,f+1024*e,c+1024*a,f]),ok)
    for name,change in [('crs',dict(crs='EPSG:4326')),('dimensions',dict(shape=[1023,1024])),
                        ('point',dict(tags={'AREA_OR_POINT':'Point'})),('unknown',dict(tags={})),
                        ('bounds',dict(bounds=[0,-10240,10241,0]))]:
        cases[name]=(dict(base,**change),False)
    return {k:dict(expected=ok,observed=compare(base,x)['d10'],exact=compare(base,x)['exact'])
            for k,(x,ok) in cases.items()}

def test_grid():
    out=controls()
    assert all(v['expected']==v['observed'] for v in out.values())
    assert out['exact']['exact'] and not out['roundoff']['exact']
