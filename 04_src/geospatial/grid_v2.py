"""D10 limited to the EMSR712 10 m UTM sample. No reprojection."""
from math import hypot, isfinite

def xy(g,x,y):
    a,b,c,d,e,f=g['transform'][:6]
    return a*x+b*y+c,d*x+e*y+f

def valid(g):
    a,b,c,d,e,f=g['transform'][:6]
    return (g['crs']=='EPSG:32632' and list(g['shape'])==[1024,1024]
            and g['tags'].get('AREA_OR_POINT')=='Area'
            and all(map(isfinite,g['transform'])) and b==d==0 and a*e<0
            and abs(a-10)<=1e-9 and abs(e+10)<=1e-9
            and len(g['bounds'])==4 and all(abs(x-y)<=1e-6 for x,y in
                zip(g['bounds'],xy(g,0,1024)+xy(g,1024,0))))

def compare(ref,g):
    delta=dict(transform=[b-a for a,b in zip(ref["transform"],g["transform"])])
    def distance(i,j):
        return hypot(*xy(delta,i,j))
    outer=max(distance(i,j) for i in (0,1024) for j in (0,1024))
    centers=max(distance(i,j) for i in (.5,1023.5) for j in (.5,1023.5))
    return dict(exact=tuple(ref['transform'][:6])==tuple(g['transform'][:6]),
                d10=valid(ref) and valid(g) and max(outer,centers)<=1e-6,
                corner_m=outer,pixels=outer/10,center_m=centers)
