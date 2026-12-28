"""Plan from independently authenticated official index metadata only. No shard access."""
import re
from datetime import datetime
from scope_v1 import check,REV,LAYERS,SEALED

def select(index,revision,tiles):
    check(revision==REV,'revision')
    selected={}
    for t in tiles:
        e=t['event_id']
        check(e not in SEALED|{'EMSR712'} and t['role'] in ('train','validation'),'scope')
        key=f"{e}-{t['tile_id']}-{t['bbox_id']}"
        check(key not in selected,'duplicate')
        selected[key]=t
    plan={}
    for s in index['shards']:
        m=re.fullmatch(r'geoid-flood/shards/(train|val|test)/(s1grd|dem|label|validity)/\1-\2-\d+-of-\d+\.tar',s['path'])
        if not m or m[1] not in {t['vendor_split'] for t in tiles}:
            continue
        check('member_index' in s and len(s['members'])==len(s['member_index']),'index')
        prev=0
        for name,(off,size,h) in zip(s['members'],s['member_index']):
            check(type(off)==type(size)==int and off%512==0 and off>=prev+512
                  and size>0 and off+size<=s['size'],'overlap or boundary')
            prev=off+size
            k=name.split('/')[-1].split('_')[0]
            if k not in selected:
                continue
            t=selected[k]
            area=k.rsplit('-',1)[0]
            layer=m[2]
            prefix=f'{area}/{layer}/{k}_{layer}'
            check(name.startswith(prefix) and m[1]==t['vendor_split'],'path')
            suffix=name[len(prefix):]
            if layer=='s1grd':
                stamp=re.fullmatch(r'_(pre|post)_(\d{8}T\d{6})\.tif',suffix)
                check(stamp,'timestamp')
                datetime.strptime(stamp[2],'%Y%m%dT%H%M%S')
                layer+='_'+stamp[1]
            else:
                check(suffix=='.tif','unexpected')
            check((k,layer) not in plan and size<=32000000 and re.fullmatch('[a-f0-9]{64}',h),'member')
            plan[k,layer]=dict(shard=s['path'],member=name,offset=off,size=size,total=s['size'],
                               published=h,operation=LAYERS[layer],role=t['role'],revision=REV)
    check(set(plan)=={(k,l) for k in selected for l in LAYERS},'missing members')
    for k in selected:
        check(plan[k,'s1grd_pre']['member'][-19:]<plan[k,'s1grd_post']['member'][-19:],'order')
    return list(plan.values())
