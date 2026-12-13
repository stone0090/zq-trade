"""Use one approved earlier window only for PT evidence at the same closed market entry."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy
import sys

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
sys.path[:0]=[str(HERE.parent/'同段归属'),str(NIGHT/'PT技术验证')]
from 往返事实 import facts
from 左段已闭合 import closed_before_boundary
from 配对验收 import compare, scope
from pt_window_handoff import candidate_windows
from pt_check import Context, digest

edges=runpy.run_path(str(HERE.parent/'价带双边界/摆动独立提名.py'))
compat=runpy.run_path(str(HERE.parent/'价带双边界/同对象补轮.py'))['compatible']
NOW=edges['current']
PROBE=edges['readout']['proof']
measure=edges['measure']
normalize=edges['normalize']
PAIR_LOCK=HERE.parent/'同段归属/补证规则封存.json'


def precise_events(bars,direction,quote):
    if not bars:
        return []
    folded=normalize(bars,direction)
    unit=median(b['High']-b['Low'] for b in folded[-64:])
    if unit<=0:
        return []
    sign=1 if direction=='long' else -1
    return NOW(measure(folded,sorted(sign*x for x in quote),unit))


def choose(market, prediction, reading, policy):
    point=prediction['bar'],prediction['direction']
    context=Context.freeze(market,*point)
    assert digest(context.dataset)==prediction['entry_sha']
    price=reading['band']
    left,end=reading['prelaunch']
    direction=point[1]
    candles=context.dataset['bars']
    if len(precise_events(candles[left:end+1],direction,price))>=3:
        return None,'original_evidence_complete'
    starts=sorted({a for a,b in candidate_windows(context,[left,end]) if b==end},reverse=True)
    same_seen=0
    for start in starts:
        sequence=facts(candles,start,left,end)
        if not closed_before_boundary(sequence) or compare(policy,{'evidence':sequence}) is not True:
            continue
        same_seen+=1
        extent=candles[start:end+1]
        exact=precise_events(extent,direction,price)
        if len(exact)>=3 and any(e['peak']+start<left for e in exact) and any(e['peak']+start>=left for e in exact):
            return dict(span=[start,end],band=price,events=exact,quote_origin='same_quote'), 'measured'
        _,_,alternatives=edges['market_pool'](extent,direction)
        witnessed=[]
        for option in alternatives:
            events=option['events']
            if not any(e['peak']+start<left for e in events) or not any(e['peak']+start>=left for e in events):
                continue
            if compat(extent,direction,price,option)!='same_object':
                continue
            witnessed.append(option)
        if witnessed:
            picked=max(witnessed,key=lambda x:(-x['last_gap'],x['settled'],x['weakest_retreat']))
            return dict(span=[start,end],band=picked['band'],events=picked['events'],
                        quote_origin='inside_edge_repair'), 'measured'
    return None,'left_part_unproven' if not same_seen else 'no_price_object_in_both_parts'


def study():
    seal=scope.read(PAIR_LOCK)
    assert seal['scope']==scope.sha(scope.ACTIVE)
    source=runpy.run_path(str(NIGHT/'100_浅退回作为逐根事实验收.py'))['b']
    named_source=NIGHT/'PT技术验证/development-原注具名反应扩围验收.json'
    refs={r['id']:r for _,r in source.configure('development')[0]}
    labels={r['id']:edges['readout']['names']['normalized_groups'](r['witness_sets'])
            for r in scope.read(named_source)['rows']}
    counts=Counter()
    results={}
    for row in scope.load_split('development'):
        i=row['id']
        cached=scope.read(NIGHT/'PT分档230/行情事实/development'/(i+'.json'))
        assert cached['input_sha']==scope.scope.digest(row['dataset'])
        p=cached['prediction']
        read=cached['reading']
        if not read or p['grades']['dl']!='S' or p['grades']['pt'] not in ('A','B'):
            continue
        market=row['dataset']
        key='|'.join((market['market'],market['symbol'].upper(),row['cluster']))
        proposal,reason=choose(market,p,read,seal['groups'][key])
        counts[reason]+=1
        if proposal:
            counts[proposal['quote_origin']]+=1
            results[i]=proposal
        r=refs.get(i)
        ref_coord=(r['at'],r['side'],r['prefix_sha']) if r else None
        if ref_coord!=(p['bar'],p['direction'],p['entry_sha']):
            continue
        if r['grade']=='C':
            counts.update(reference_C=1,changed_C=bool(proposal))
            continue
        notes=labels.get(i)
        if not notes:
            continue
        at,side=p['bar'],p['direction']
        orig=PROBE(market,(at,side),read['band'],read['prelaunch'],notes)['same_three_now']
        current=PROBE(market,(at,side),proposal['band'],proposal['span'],notes)['same_three_now'] if proposal else orig
        counts.update(known=1,baseline=orig,after=current,gain=current and not orig,loss=orig and not current)
    scope.save_once(HERE/'开发早窗取证.json',dict(scope=scope.sha(scope.ACTIVE),role='development',
        code=scope.sha(Path(__file__)),frozen_phase_classifier=scope.sha(PAIR_LOCK),
        counts=dict(counts),proposals=results))
    print(dict(counts),flush=True)


if __name__=='__main__':
    study()
