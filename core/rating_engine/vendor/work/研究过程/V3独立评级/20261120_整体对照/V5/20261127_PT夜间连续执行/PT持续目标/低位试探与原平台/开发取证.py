"""Check whether near-lower tests retired the earlier PT barrier or remained inside it."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
NIGHT=TARGET.parent
PREV=TARGET/'较早已确认的实际穿价/开发取证.py'
stable=runpy.run_path(str(PREV))
scope,guard=(stable[k] for k in ('scope','guard'))
normalize,measure=(stable[k] for k in ('normalize','measure'))
BASE=TARGET/'研究库完整增量-earlier-claimed.json'
READY=runpy.run_path(str(NIGHT.parent/'模块化研究/PT与LK_正式基线单因素/正式入口无改动核验.py'))
membership=READY['membership']


def rows(role):
    delta=PREV.parent/(role+'较早穿价整链.json')
    assert scope.sha(delta)==scope.read(BASE)['proof_files'][role]
    changes=scope.read(delta)['changed']
    for row,p,r in stable['rows'](role):
        i=row['id']
        yield row,changes.get(i,p),None if i in changes else r


def offer(data,p,r):
    a,z=r['prelaunch']
    at=p['bar']
    assert z<r['launch']<=at
    if p['direction']!='long':
        return None
    candles=data['bars'][:at+1]
    lo,hi=r['band']
    unit=median(b['High']-b['Low'] for b in candles[max(a,z-63):z+1])
    early=membership.measure(candles,a,z,(lo,hi),unit)
    if not early or not early['flag'] or len(early['lower_probes'])!=2:
        return None
    old=measure(candles[a:z+1],(lo,hi),unit)
    confirmed=[x for x in old['standard'] if x['era']==old['final_era']]
    if len(confirmed)<3 or old['releases']:
        return None
    last_leave=early['left']
    assert last_leave is not None
    a0=a+confirmed[0]['away']
    old_floor=min(q['Low'] for q in candles[a0:last_leave])
    new_floor=min(q['Low'] for q in candles[last_leave:z+1])
    if new_floor<old_floor:
        return None
    inner=lo-2*unit
    bars_checked=[k for k in range(r['launch'],at+1)
                 if candles[k]['Open']<=inner and candles[k]['Close']>hi]
    if not bars_checked or candles[at]['Close']<=hi:
        return None
    return dict(unchanged_prior=early,chart=[a,z],band=r['band'],
        old_reactions=[a+x['peak'] for x in confirmed],older_floor=old_floor,later_floor=new_floor,
        crossed_body=bars_checked,lower_touch_edge=inner)


def run():
    tally=Counter()
    found={}
    for row,p,r in rows('development'):
        if not r or p['grades']['pt']!='B':
            continue
        facts=offer(row['dataset'],p,r)
        key=next((c['reference'] for c in row['reference']['cells'] if c['dim']=='pt' and
                 (c['at'],c['side'],c['input_sha'])==guard['point'](p)),None)
        tally['readings/'+str(key)]+=1
        if not facts:
            continue
        tally['nomination/'+str(key)]+=1
        found[row['id']]=dict(symbol=row['dataset']['symbol'],target=key,proof=facts)
        print(row['dataset']['symbol'],key,facts,flush=True)
    scope.save_once(HERE/'开发原平台仍有效.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        base=scope.sha(BASE), source=scope.sha(Path(__file__)),membership=scope.sha(Path(membership.__file__)),
        counts=dict(tally),findings=found))
    print(dict(tally),flush=True)


if __name__=='__main__':
    run()
