"""Stage 02 continuation A. Metadata only, no acquisition asset requests."""
import ast,csv,datetime as dt,hashlib,json,platform,re,resource,sys,time
from pathlib import Path as P
from collections import Counter
from urllib.request import Request,urlopen,HTTPRedirectHandler,build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError,URLError
sys.path[:0]=['04_src/geospatial','tests/scientific']
import checkpoint_v3 as cp
from checkpoint_v3 import read,require,check,sha,save,reg,rid,out,now
parent='20261224T115200Z_07b6847983'
parent_hash='1371ba836f4a6e6a7b3267d7eefe31a681290dd48c28be91c8e7378c32a45564'
pins=P('05_configs/continuation_pins_v1.json')
protocol=P('05_configs/stage02_continuation_v1.md')
root=out.parent
script='04_src/geospatial/geometry_v1.py'
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args): return None

def guard():
    require(sha(pins)=='553f2309f3e32368fd414ee6a810ca7a043042c71e1b925a7adb423c1bdc666c','pin manifest')
    for p,h in read(pins).items():require(sha(p)==h,'pin '+p)
    source=read(pins)|{str(pins):sha(pins),script:sha(script)}
    p=root/parent/'receipt.json'
    require(sha(p)==parent_hash,'parent receipt')
    receipt=read(p)
    rows=list(map(json.loads,reg.read_text().splitlines()))
    row,=[x for x in rows if x['run_id']==parent]
    require(row['artifacts'][str(p)]==parent_hash and row['source_sha256']==sha('04_src/geospatial/handoff_v1.py') and row['config_sha256']==sha(cp.cfg),'lineage')
    for path,h in (row['artifacts']|receipt['artifacts']).items():require(sha(path)==h,'package '+path)
    evidence=read(p.parent/'evidence.json')
    for f in ('20261224T113910Z_8e5a7a55ec/acquisitions.json','20261224T113301Z_856761113e/inventory.csv'):
        require(sha(root/f)==evidence[str(root/f)],'evidence '+f)
    require(sha('02_data/manifests/verified_'+cp.strict+'.json')=='5a21584d791e75bac6bd350c56df14725fb4519961c0c280b59c839aef4bcf32','manifest')
    cp.preflight()
    return source

def local():
    a=read(root/'20261224T113910Z_8e5a7a55ec/acquisitions.json')
    with (root/'20261224T113301Z_856761113e/inventory.csv').open() as f:
        inv=[x for x in csv.DictReader(f) if x['layer'].startswith('s1grd_')]
    lookup={(x['tile'],x['layer'].split('_')[1]):x for x in inv}
    check('links',[len(a),len(inv),len(lookup)],[47,94,94])
    products={}; tiles=[]
    for tile,t in sorted(a.items()):
        require(re.fullmatch(r'EMSR712-(10|3)-[0-9]+',tile),'area')
        result=dict(tile=tile,mixed_track=True,calendar_days=117)
        starts={}
        for phase in ['pre','post']:
            x=lookup[tile,phase]
            names=sorted(t['s1_'+phase+'_products'])
            tags=json.loads(ast.literal_eval(x['tags'])['SOURCE_PRODUCTS'])
            require(names==sorted(tags) and len(names)==len(set(names))>0,'source identifiers')
            label=dt.datetime.fromisoformat(t['delineation_time_'+phase])
            result[phase+'_delineation']=label.isoformat()
            result[phase+'_date_mismatch']=False
            result[phase+'_ids']=names
            result[phase+'_mosaic_possible']=len(names)>1
            result[phase+'_start_minus_delineation_s']=[]
            starts[phase]=[]
            for name in names:
                require(re.fullmatch(r'S1A_IW_GRDH_1SDV_[0-9]{8}T[0-9]{6}_[0-9]{8}T[0-9]{6}_[0-9]{6}_[A-F0-9]{6}_[A-F0-9]{4}_COG',name),'unexpected product')
                bits=name.split('_')
                start,end=[dt.datetime.strptime(v,'%Y%m%dT%H%M%S') for v in bits[4:6]]
                orbit=int(bits[6]); track=(orbit-73)%175+1
                require(track=={'pre':117,'post':66}[phase] and start<end,'track')
                starts[phase].append(start)
                result[phase+'_start_minus_delineation_s'].append((start-label).total_seconds())
                result[phase+'_date_mismatch'] |= start.date()!=label.date()
                products[name]=dict(phase=phase,platform='S1A',mode='IW',product='GRDH',polarization='VV/VH',start=start.isoformat()+'Z',end=end.isoformat()+'Z',absolute=orbit,relative=track,source='ID decoded and S1A formula',power='publisher linear sigma0',calibration_chain='UNVERIFIED',pixel_incidence='UNVERIFIED')
        require((min(starts['post']).date()-min(starts['pre']).date()).days==117,'calendar')
        result['earliest_start_gap_s']=(min(starts['post'])-min(starts['pre'])).total_seconds()
        tiles.append(result)
    check('products',dict(Counter(v['phase'] for v in products.values())),{'pre':3,'post':2})
    return products,tiles

def catalogue(name,info):
    endpoint='https://catalogue.dataspace.copernicus.eu/odata/v1/Products'
    exact=name+'.SAFE'
    url=endpoint+'?'+urlencode({'$filter':"Name eq '"+exact+"'","$expand":"Attributes","$top":2})
    log=dict(url=url,retrieved_utc=now().isoformat(),status='UNVERIFIED',direction=None,footprint=None,incidence={},revision=None)
    try:
        with build_opener(NoRedirect).open(Request(url,headers={'Accept':'application/json'}),timeout=18) as f:
            raw=f.read(1000001)
            log['http']=f.status
        if len(raw)>1000000: return dict(log,reason='size limit')
        log['response_sha256']=hashlib.sha256(raw).hexdigest()
        matches=json.loads(raw)['value']
        if len(matches)!=1 or matches[0]['Name']!=exact:return dict(log,reason='no unique exact match')
        m=matches[0]
        attrs={v['Name']:v.get('Value') for v in m.get('Attributes',[])}
        lower={k.lower():v for k,v in attrs.items()}
        log.update(id=m.get('Id'),revision=m.get('ModificationDate'),footprint=m.get('GeoFootprint') or m.get('Footprint'),direction=lower.get('orbitdirection'),incidence={k:v for k,v in attrs.items() if 'incidence' in k.lower()},attributes=attrs,content_date=m.get('ContentDate'),status='MATCH')
        conflicts=[]
        for key,field in [('orbitnumber','absolute'),('relativeorbitnumber','relative')]:
            if lower.get(key)!=None and int(lower[key])!=info[field]: conflicts.append(key)
        if conflicts:log.update(status='CONFLICT',conflicts=conflicts)
    except HTTPError as exc: log['http']=exc.code
    except (ValueError,KeyError,TypeError,OSError,URLError,TimeoutError) as exc:log['reason']=type(exc).__name__
    return log

def table(file,rows):
    def enc(x):return x if isinstance(x,str) else json.dumps(x,sort_keys=True)
    records=[{k:enc(v) for k,v in row.items()} for row in rows]
    p=out/file
    with p.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]))
        w.writeheader();w.writerows(records)
    with p.open() as f:require(list(csv.DictReader(f))==records,'CSV verification')

def audit():
    from continuation_controls_v1 import controls
    save('protocol.json',dict(sha256=sha(protocol),text=protocol.read_text(),utc=now().isoformat()))
    cases=controls()
    save('synthetic.json',cases)
    check('synthetic',sum(v['passed'] for v in cases),51)
    products,tiles=local()
    table('tile_links.csv',tiles)
    print('Synthetic 51/51. Linked 47 tiles. Tracks 117 and 66. Possible mosaics by date:',[sum(t[p+'_mosaic_possible'] for t in tiles) for p in ('pre','post')],flush=True)
    rows=[]
    for name,v in sorted(products.items()):
        result=catalogue(name,v)
        save(name+'.json',result)
        print(name[-8:],result['status'],result.get('http'),result['direction'] or 'pass unknown','footprint',bool(result['footprint']),'incidence',bool(result['incidence']),flush=True)
        rows.append(dict(product_id=name,**v,catalogue=result['status'],direction=result['direction'],footprint=result['footprint'],incidence_scene=result['incidence'],url=result['url'],retrieved_utc=result['retrieved_utc'],revision=result['revision'],response_sha256=result.get('response_sha256')))
    table('products.csv',rows)
    check('conflicts',sum(x['catalogue']=='CONFLICT' for x in rows),0)
    cp.checks['public_matches']=dict(expected=5,observed=sum(x['catalogue']=='MATCH' for x in rows),status='PASS' if all(x['catalogue']=='MATCH' for x in rows) else 'UNVERIFIED')

if __name__=='__main__':
    require(cp.live,'Colab CPU only')
    baseline=sha(reg)
    source=guard()
    print('Read-only preflight PASS, mounted CPU, parent and pins verified',flush=True)
    if '--read-only' in sys.argv:sys.exit(0)
    out.mkdir(parents=True)
    errors=[]
    try:audit()
    except Exception as exc:
        errors.append(type(exc).__name__)
        raise
    finally:
        files={str(p):sha(p) for p in out.iterdir() if p.is_file()}
        end=now()
        cp.runtime.update(cpu_seconds=time.process_time(),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,output_bytes=sum(P(k).stat().st_size for k in files))
        row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,parent=parent,scope='continuation A geometry and B synthetic only',device='cpu',platform=platform.system(),runtime=cp.runtime,start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),config_sha256=sha(protocol),status='FAILED' if errors else 'PARTIAL',errors=errors,artifacts=files,seed=42,split='N/A')
        h=save('receipt.json',dict(row,source=source,checks=cp.checks,parent_sha256=parent_hash))
        files[str(out/'receipt.json')]=h
        require(sha(reg)==baseline,'concurrent writer')
        with reg.open('a') as f:f.write(json.dumps(row)+'\n')
        require(json.loads(reg.read_text().splitlines()[-1])==row,'registry readback')
        print(rid,row['status'],h)
