"""Measure independent touch and crossing edges within an existing PT quote."""
from collections import Counter
from itertools import pairwise, product
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
readout=runpy.run_path(str(HERE.parent/'分档对象消融/同组三轮核对.py'))
scope=readout['scope']
measure=readout['measure']
normalize=readout['normalize']


def open_cells(points,a,z):
    edges=sorted({a,z}|{x for x in points if a<x<z})
    return sorted({*edges,*(x+(y-x)/2 for x,y in pairwise(edges))})


def current(result):
    return [j for j in result['standard'] if j['era']==result['final_era']]


def independent_edges(prices, sign, initial):
    """Keep well-supported bands. On weak bands test separately printed edges."""
    rows=normalize(prices,'long' if sign==1 else 'short')
    unit=median(b['High']-b['Low'] for b in rows[-64:])
    if unit<=0:
        return None,'invalid_price_scale',0
    lo,hi=sorted(sign*x for x in initial)
    if hi<=lo:
        return None,'invalid_quote',0
    state=current(measure(rows,(lo,hi),unit))
    if len(state)>=3:
        return None,'existing_three_reactions',len(state)
    center=(lo+hi)/2
    lows=open_cells((b['High'] for b in rows),lo,center)
    highs=open_cells((b[k] for b in rows for k in ('Open','Close','Low')),center,hi)
    candidates=[]
    for a,z in product(lows,highs):
        if a>=z:
            continue
        events=current(measure(rows,(a,z),unit))
        if len(events)<3:
            continue
        # A retreated event can corroborate a quote. Favor all three having
        # physically reached the touch edge without excessive penetration,
        # then minimize how far endpoints move away from the automatic object.
        triad=events[-3:]
        anchor=min(rows[e['peak']]['High'] for e in triad)
        outside=max(max(rows[j]['Open'],rows[j]['Close']) for e in triad for j in e['contacts'])
        motion=(a-lo)+(hi-z)
        if not a<=anchor or outside>z:
            continue
        rating=(triad[-1]['away'], -motion, triad[-1]['peak']-triad[0]['peak'])
        candidates.append((rating,(a,z),triad))
    if not candidates:
        return None,'no_three_reactions_at_local_edges',len(state)
    _,band,witness=max(candidates,key=lambda q:q[0])
    return dict(band=sorted(sign*x for x in band),three=witness), 'measured',len(state)


def run():
    roles=scope.load_split('development')
    names=NIGHT/'PT技术验证/development-原注具名反应扩围验收.json'
    source=runpy.run_path(str(NIGHT/'100_浅退回作为逐根事实验收.py'))['b']
    notes={r['id']:readout['names']['normalized_groups'](r['witness_sets'])
           for r in scope.read(names)['rows']}
    refs={r['id']:r for _,r in source.configure('development')[0]}
    input_=NIGHT/'PT分档230/行情事实/development'
    counts=Counter()
    choices={}
    for row in roles:
        i=row['id']
        frozen=scope.read(input_/(i+'.json'))
        old=frozen['prediction']
        assert frozen['input_sha']==scope.scope.digest(row['dataset'])
        reading=frozen['reading']
        if old['grades']['pt'] not in ('A','B') or not reading:
            counts['no_existing_band']+=1
            continue
        a,z=reading['prelaunch']
        market=row['dataset']
        sign=1 if old['direction']=='long' else -1
        proposal,reason,base=independent_edges(market['bars'][a:z+1],sign,reading['band'])
        counts[reason]+=1
        reference=refs.get(i)
        pt_point=(old['bar'],old['direction'],old['entry_sha'])
        if (not reference or not notes.get(i) or reference['grade']=='C' or
             pt_point!=(reference['at'],reference['side'],reference['prefix_sha'])):
            continue
        before=readout['proof'](market,pt_point[:2],reading['band'],[a,z],notes[i])
        updated=proposal['band'] if proposal else reading['band']
        after=readout['proof'](market,pt_point[:2],updated,[a,z],notes[i])
        if not before or not after:
            continue
        p,q=before['same_three_now'],after['same_three_now']
        counts.update(known_events=1,baseline_named=p,new_named=q,gain=q and not p,loss=p and not q)
        if proposal:
            choices[i]=dict(earlier=reading['band'],proposal=proposal['band'],
                            observed_before=base,reference_named_old=p,reference_named_new=q,span=[a,z])
    report=dict(code=scope.sha(Path(__file__)),scope=scope.sha(scope.ACTIVE),reference=scope.sha(names),
                role='development',automatic_boundary_choice=True,counts=dict(counts),comparable_changes=choices)
    scope.save_once(HERE/'开发双边界计分.json',report)
    print(dict(counts),flush=True)


if __name__=='__main__':
    run()
