def controls():
    import numpy as np
    from final02_data_v1 import validate,records,targets,feature
    from affine import Affine
    base=records('EMSR712-3-9',Affine(10,0,100,0,-10,1000))
    tests={}
    for name,changes in [('axes',dict(row=256,col=0)),('bounds',dict(col=1024)),('cross',dict(tile='EMSR712-3-10')),('duplicate',base[0]),('crs',dict(crs='EPSG:4326'))]:
        bad=base.copy()
        bad[1]=dict(bad[1],**changes)
        try:validate(bad,base)
        except ValueError:tests[name]=True
        else:tests[name]=False
    try:validate(base[:-1],base)
    except ValueError:tests['gap']=True
    ones=np.ones((3,3),bool)
    y=np.full(ones.shape,255,np.uint8)
    tests['ignored']=not targets(y,ones,ones)[1].any()
    y[1,1]=2
    tests['one']=int(targets(y,ones,ones)[1].sum())==1
    tests['empty']=not targets(y,ones,~ones)[1].any()
    y[0,0]=3
    try:targets(y,ones,ones)
    except ValueError:tests['code']=True
    raw=np.array([0.,-1.,np.nan,np.inf,10.,100.])
    v,m=feature(raw,np.array([1,1,1,1,0,1],bool))
    tests['nodata']=bool(np.isnan(v[:-1]).all() and v[-1]==20 and m.sum()==1)
    return tests

def test_final02():
    cases=controls()
    assert len(cases)==11 and all(cases.values())
