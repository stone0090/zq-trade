"""Recover a missing PT visit by changing only the inner touch edge."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREV=TARGET/'S档强反应/退回整理核心/开发核验.py'
previous=runpy.run_path(str(PREV))
scope,guard=(previous[k] for k in ('scope','guard'))
normalize,measure=(previous[k] for k in ('normalize','measure'))
BASE=TARGET/'研究库完整增量-s-core.json'


def rows(role):
    manifest=PREV.parent/(role+'核心整链.json')
    assert scope.sha(manifest)==scope.read(BASE)['proof_files'][role]
    changes=scope.read(manifest)['changed']
    for row,p,r in previous['rows'](role):
        i=row['id']
        yield row,changes.get(i,p),None if i in changes else r


def retained(ep):
    return [v for v in ep['standard'] if v['era']==ep['final_era']]


def find(market,p,reading):
    a,z=reading['prelaunch']
    assert z<reading['launch']<=p['bar']
    sign=1 if p['direction']=='long' else -1
    lo,hi=sorted(sign*x for x in reading['band'])
    bars=normalize(market['bars'][a:z+1],p['direction'])
    unit=median(b['High']-b['Low'] for b in bars[-64:])
    if unit<=0:
        return None
    before=retained(measure(bars,(lo,hi),unit))
    if len(before)!=2:
        return None
    floor=median(b['Close'] for b in bars)
    old_sets=[set(t['contacts']) for t in before]
    steps=sorted({b['High'] for b in bars if floor<b['High']<lo},reverse=True)
    for edge in steps:
        new=retained(measure(bars,(edge,hi),unit))
        if len(new)<3:
            continue
        assigned=[[j for j,e in enumerate(new) if old_set.intersection(e['contacts'])] for old_set in old_sets]
        if any(len(indices)!=1 for indices in assigned):
            continue
        unchanged={j for m in assigned for j in m}
        if len(unchanged)!=2:
            continue
        fresh=[(j,t) for j,t in enumerate(new) if j not in unchanged and all(bars[i]['High']<lo for i in t['contacts'])]
        if len(fresh)!=1:
            continue
        added,new_event=fresh[0]
        if len(new)!=3:
            continue
        weakest=min((bars[t['peak']]['High']-bars[t['away']]['Close'])/unit for t in new)
        if weakest<=0:
            continue
        return dict(band=sorted((sign*edge,sign*hi)),events=new,weakest_retreat=weakest,
                  previous=reading['band'],preserved=[a+new[k]['peak'] for k in sorted(unchanged)],
                  used_added_trial=a+new_event['peak'],which=added,window=[a,z])
    return None


def run():
    tally=Counter()
    items={}
    for row,p,reading in rows('development'):
        if not reading or p['grades']['pt']!='B':
            continue
        f=find(row['dataset'],p,reading)
        label=next((c['reference'] for c in row['reference']['cells'] if c['dim']=='pt'
                and (c['at'],c['side'],c['input_sha'])==guard['point'](p)),None)
        tally['eligible/'+str(label)]+=1
        if f:
            tally['found/'+str(label)]+=1
            items[row['id']]=dict(target=label,symbol=row['dataset']['symbol'],proof=f)
        if f or label=='A':
            print(row['dataset']['symbol'],label,f,flush=True)
    scope.save_once(HERE/'开发触价内沿.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        base=scope.sha(BASE),code=scope.sha(Path(__file__)),counts=tally,cases=items))
    print(dict(tally),flush=True)


if __name__=='__main__':
    run()
