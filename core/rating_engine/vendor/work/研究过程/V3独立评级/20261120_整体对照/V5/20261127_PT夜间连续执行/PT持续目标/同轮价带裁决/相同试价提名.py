"""Generate two observable edges for exactly the same three PT visits."""
from collections import Counter
from pathlib import Path
import runpy
import sys
HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
GEO=HERE.parent/'价带双边界/摆动独立提名.py'
m=runpy.run_path(str(GEO))
scope=m['scope']
role_data=runpy.run_path(str(HERE.parent/'早段端点归属/实际门禁.py'))
guard=role_data['judge']


def alternatives(candle,direction,band):
    bars,unit,new=m['market_pool'](candle,direction)
    if unit<=0 or not new:
        return []
    sign=1 if direction=='long' else -1
    base=m['current'](m['measure'](bars,tuple(sorted(sign*x for x in band)),unit))[-3:]
    if len(base)!=3:
        return []
    old=(band[0]+band[1])/2
    options={}
    for p in new:
        center=sum(p['band'])/2
        if not band[0]<=center<=band[1] or center==old:
            continue
        if p['band']==band:
            continue
        same=all(set(a['contacts'])&set(b['contacts'])
                 for a,b in zip(base,p['events'],strict=True))
        if not same:
            continue
        if center not in options or abs(p['band'][1]-p['band'][0])<abs(options[center]['band'][1]-options[center]['band'][0]):
            options[center]=p
    if len(options)<2:
        return []
    return [options[min(options)], options[max(options)]]


def scan(role):
    locked=role_data['incumbent_overrides'](role)
    for row in scope.load_split(role):
        i=row['id']
        f=scope.read(NIGHT/'PT分档230/行情事实'/role/(i+'.json'))
        p=f['prediction']
        assert f['input_sha']==scope.scope.digest(row['dataset'])
        actual=locked.get(i,p)
        band=f.get('reading')
        changes=[]
        if p==actual and p['grades']['dl']=='S' and p['grades']['pt'] in ('A','B') and band:
            a,b=band['prelaunch']
            changes=alternatives(row['dataset']['bars'][a:b+1],p['direction'],band['band'])
        yield row,actual,band,changes


def run():
    counts=Counter()
    offers={}
    for row,old,_,changes in scan('development'):
        if not changes:
            continue
        i=row['id']
        pt=next((c for c in row['reference']['cells'] if c['dim']=='pt'),None)
        available=pt and guard['point'](old)==(pt['at'],pt['side'],pt['input_sha']) and             guard['record'](row['reference'],old)['prefix']['dl']
        target=pt['reference'] if available else None
        counts[old['grades']['pt']+'→'+str(target)]+=1
        offers[i]=changes
    scope.save_once(HERE/'开发相同试价提名.json',dict(scope=scope.sha(scope.ACTIVE),sources={
        str(Path(__file__)):scope.sha(Path(__file__)),str(GEO):scope.sha(GEO)},
        role='development',counts=dict(counts),offers=offers))
    print(len(offers),dict(counts),flush=True)


if __name__=='__main__':
    run()
