"""Only internally manufactured bytes. Never accepts payload arguments."""
import io
from contextlib import redirect_stdout, redirect_stderr
from b1pilot_v1 import CODES, KEYS, areas, encode, json, project, require, sha


def validate():
    passed = []
    def check(name, ok):
        require(ok and name not in passed)
        passed.append(name)

    marker = 'TOY' + 'PRIVATE'
    rows = [dict(code=c, eventTime='2000-02-29T01:02:03Z',
                 gdacsId=f'FL{i:07d}') for i,c in enumerate(CODES, 1)]
    def packet(items):
        return dict(count=len(items), results=items, next=None, previous=None)
    page = packet(rows)
    raw = encode(page)
    anchor = sha(raw)
    def run(b):
        return project(b,sha(b))
    stream = io.StringIO()
    with redirect_stdout(stream), redirect_stderr(stream):
        safe = project(raw, anchor)
        output = json.loads(safe)
        check('exact_projection', output == dict(authority='SIM',locator='FIX01',
              version='v1',date='2026-12-28',review='pending',
              rows=[dict(r,status='candidate',zone='UTC') for r in rows]))
        for flag in (True,False):
            check('drop_closed_'+str(flag), run(encode(packet(
                [dict(r,closed=flag) for r in rows]))) == safe)
        check('ordering',run(encode(packet(rows[::-1]))) == safe)
        mixed = [dict(rows[0],eventTime=None,gdacsId=None),
                 dict(rows[1],eventTime='2001-01-01T00:00:00',gdacsId=rows[2]['gdacsId'])]
        m = json.loads(run(encode(packet(mixed+rows[2:-1]))))['rows']
        check('missing_record',m[-1]['status']=='absent' and len(m)==6)
        check('null_link_time',m[0]['status']=='null_link' and m[0]['eventTime'] is None)
        check('unknown_zone',m[1]['zone']=='unknown')
        check('same_link_no_merge',m[1]['gdacsId']==m[2]['gdacsId'] and m[1]['code']!=m[2]['code'])
        check('checksum',project(raw+b' ', anchor) is None)
        for key in ('stats','name','centroid','reason','extent','severity','products',
                    'images','labels','performance','role','n_products',marker):
            check('extra_'+str(len(passed)), run(encode(packet(rows[:-1]+[
                dict(rows[-1],**{key:[{'inner':marker}]})]))) is None)
        for i,patch in enumerate([dict(code='SIM007'),dict(code='EMSR000'),
                dict(eventTime='2001-02-29T00:00:00'),dict(eventTime=marker),
                dict(gdacsId=[marker]),dict(gdacsId={'stats':marker}),dict(gdacsId=''),
                dict(gdacsId=True),dict(gdacsId='FL0000001\n'+marker),
                dict(closed=marker),dict(closed=1),dict(code=marker)]):
            check('bad_scalar_'+str(i),run(encode(packet([rows[0]|patch]))) is None)
        for i,b in enumerate([raw.replace(b'"code":',b'"co\\u0064e":null,"code":',1),
                raw.replace(b'"count":6', b'"count":NaN'),raw+b'{}',b'\xff',b'['*1500,
                b' '*8193,b'[]',b'{',encode(packet(rows[:1]*2)),encode(page|{'next':marker}),
                encode(page|{'count':5}),encode(page|{'stats':marker}),
                encode(packet([{'code':CODES[0]}])),encode(packet(rows*2)),
                encode(packet(rows[:1])|{'count':True})]):
            check('bad_frame_'+str(i),run(b) is None)
        keys = [dict(code=c,area=a,incident=None,source='FIX01') for c,a in KEYS]
        check('17_unknown',len(json.loads(areas(keys)))==17)
        multi = keys[1:]+[dict(keys[0],incident='MOCK1'),dict(keys[0],incident='MOCK2',source='FIX02')]
        check('two_attributions_held',len(json.loads(areas(multi)))==18)
        for i,lst in enumerate([keys[:-1],keys+[keys[0]],keys+[multi[-1]],
                keys[1:]+[dict(keys[0],area=True)],keys[1:]+[dict(keys[0],area=99)],
                keys[1:]+[dict(keys[0],impact=marker)]]):
            check('bad_area_'+str(i),areas(lst) is None)
    check('silent',stream.getvalue()=='' and marker.encode() not in safe)
    return safe, dict(checks=passed,total=len(passed),input_sha256=anchor,
                      output_sha256=sha(safe),synthetic_only=True)
