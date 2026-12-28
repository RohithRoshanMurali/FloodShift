"""Single writer and immutable local attempts. No network or Drive durability assumption."""
import io, time, json, os, fcntl, contextlib, platform
from pathlib import Path as P
import numpy as np
from scope_v1 import check,digest,encode,sha,CFG,REV

def runtime():
    info=dict(python=platform.python_version(),numpy=np.__version__,platform=platform.platform(),
              rasterio=None,GDAL=None)
    try:
        import rasterio
        info.update(rasterio=rasterio.__version__,GDAL=rasterio.__gdal_version__)
    except ModuleNotFoundError as exc:
        if exc.name!='rasterio':
            raise
    return info

def code():
    return {str(p):sha(p) for p in sorted(P('04_src/stage03b3').glob('*.py'))+
            [P('04_src/data/final02_data_v1.py'),P('04_src/geospatial/terrain_math_v1.py'),
             P('04_src/geospatial/grid_v2.py'),P('tests/test_stage03b3_v1.py')]}

@contextlib.contextmanager
def writer(root):
    with (root/'writer.lock').open('a+b') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def put(p,b):
    with p.open('xb') as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    check(p.read_bytes()==b,'readback '+p.name)
    return digest(b)

def save_array(path,a):
    buf=io.BytesIO()
    np.save(buf,a,allow_pickle=False)
    h=put(path,buf.getvalue())
    check(np.array_equal(np.load(path,allow_pickle=False),a,equal_nan=True),'npy')
    return h

def binding(key,raw,scope):
    return dict(stage='03B3',revision=REV,key=key,scope=scope,raw=raw,source=code(),
                config=sha(CFG),runtime=runtime(),synthetic=True)

def verify(folder,bind,anchor):
    check(not folder.is_symlink(),'folder')
    p=folder/'complete.json'
    check(not p.is_symlink() and digest(p.read_bytes())==anchor,'receipt digest')
    r=json.loads(p.read_bytes())
    check(r['binding']==bind,'stale')
    expected={x+'.npy' for x in ('x','native','support','common','zero','negative','nonfinite',
              'extreme','label','validity','score','eligible','power','elevation')}
    expected.update(['grid.json','windows.json','qc.json','freeze.json'])
    check(set(r['outputs'])==expected and {x.name for x in folder.iterdir()}==expected|{'complete.json'},'members')
    for name,h in r['outputs'].items():
        p=folder/name
        check(not p.is_symlink() and digest(p.read_bytes())==h,name)
    check(all(r['outputs'][k]==v for k,v in bind['raw'].items()),'raw')
    frozen=json.loads((folder/'freeze.json').read_bytes())
    check(frozen=={k:v for k,v in r['outputs'].items() if k not in
          ('freeze.json','qc.json','label.npy','validity.npy','score.npy','eligible.npy')},'freeze')
    return r

def partial(fetch,member,expected,offset,length,total,etag,published,cap,attempts=3):
    """Validate a range relative to an independently indexed member. Mock transport only."""
    check(member==expected and '..' not in P(member).parts and not P(member).is_absolute()
          and member.endswith('.tif') and offset%512==0 and offset>=512 and
          0<length<=cap and offset+length<=total and etag and not etag.startswith('W/')
          and 1<=attempts<=3,'boundary')
    data=bytearray()
    for i in range(attempts):
        start,end=offset+len(data),offset+length-1
        try:
            with fetch(start,end,etag) as response:
                h=response.headers
                check(response.status==206 and h['Content-Range']==f'bytes {start}-{end}/{total}'
                      and h['ETag']==etag and int(h['Content-Length'])==end-start+1
                      and h.get('Content-Encoding','identity')=='identity','response')
                while len(data)<length:
                    chunk=response.read(min(65536,length-len(data)))
                    if not chunk:
                        break
                    check(len(data)+len(chunk)<=length,'overflow')
                    data.extend(chunk)
        except (TimeoutError,ConnectionError):
            pass
        if len(data)==length:
            check(digest(data)==published,'published digest')
            return bytes(data)
        if i+1<attempts:
            time.sleep(.05*2**i)
    raise IOError('truncated')
