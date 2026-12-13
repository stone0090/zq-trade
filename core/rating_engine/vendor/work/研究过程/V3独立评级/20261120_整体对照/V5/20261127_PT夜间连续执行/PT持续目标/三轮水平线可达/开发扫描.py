"""Enumerate single-quote retest evidence inside the unchanged PT band."""
from collections import Counter
from itertools import pairwise
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
SOURCE=TARGET/'实体穿回再验/行情核验.py'
prior=runpy.run_path(str(SOURCE))
scope,guard=prior['scope'],prior['guard']
normalize,measure,current=(prior[k] for k in ('normalize','measure','current'))
BASE=TARGET/'研究库完整增量-body-return.json'


def point_cells(candles,lo,hi,unit):
    eps=max(unit*1e-8,1e-12)
    knots={lo,hi}
    for b in candles:
        h,l,o,c=(b[q] for q in ('High','Low','Open','Close'))
        # Every quote-dependent branch in pt_full_body_departure for a
        # zero-width quote can change only at one of these boundaries.
        for value in (h+eps,l-eps,c-eps,o-eps,o+eps,h+.5*unit-eps,c+2*unit-eps):
            if lo<value<hi:
                knots.add(value)
    endpoints=sorted(knots)
    return endpoints,[(a,b,a+(b-a)/2) for a,b in pairwise(endpoints)]


def common_count(at_quote, contacts):
    last=-1
    count=0
    for event in at_quote:
        groups={contacts[k] for k in event['contacts'] if k in contacts}
        # Independent matches must be in chronological order and distinct.
        option=min((v for v in groups if v>last),default=None)
        if option is not None:
            last=option
            count+=1
    return count


def examine(raw, direction, edges):
    rows=normalize(raw,direction)
    unit=median(q['High']-q['Low'] for q in rows[-64:])
    if unit<=0:
        return None
    sign=1 if direction=='long' else -1
    lo,hi=sorted(sign*q for q in edges)
    original=current(measure(rows,(lo,hi),unit))
    if len(original)<3:
        return None
    members={k:i for i,event in enumerate(original) for k in event['contacts']}
    assert len(members)==sum(len(e['contacts']) for e in original)
    borders,cells=point_cells(rows,lo,hi,unit)
    def count(q):
        independent=current(measure(rows,(q,q),unit))
        return len(independent),common_count(independent,members)
    open_count=[(*count(q),q,b-a) for a,b,q in cells]
    points=[(*count(q),q,0.) for q in borders]
    all_quotes=open_count+points
    ref=max(all_quotes,key=lambda x:(x[1],x[0],x[3],-abs(x[2]-(lo+hi)/2)))
    total=sum(width for _,matched,_,width in open_count if matched>=3)
    result=dict(initial=len(original),best_all_same=max(v[0] for v in all_quotes),
        best_from_same_rounds=ref[1],best_quote=ref[2]*sign,
        feasible_share=total/(hi-lo) if hi>lo else float(ref[1]>=3),
        evaluated=len(all_quotes),peak_indices=[x['peak'] for x in original])
    return result


def rows(role):
    doc=scope.read(BASE)
    actual=TARGET/'实体穿回再验'/(role+'穿回整链.json')
    assert scope.sha(actual)==doc['proof_files'][role]
    absorbed=scope.read(actual)['changed']
    for row,p,reading in prior['rows'](role):
        ident=row['id']
        yield row,absorbed.get(ident,p),None if ident in absorbed else reading


def run():
    tally=Counter()
    results={}
    for row,p,reading in rows('development'):
        if not reading or p['grades']['pt']!='A':
            continue
        market=row['dataset']
        a,z=reading['prelaunch']
        assert z<reading['launch']<=p['bar']
        q=examine(market['bars'][a:z+1],p['direction'],reading['band'])
        if q is None:
            continue
        ref=next((x for x in row['reference']['cells'] if x['dim']=='pt' and guard['point'](p)==(
                     x['at'],x['side'],x['input_sha'])),None)
        grade=ref['reference'] if ref else None
        tally['eligible/'+str(grade)]+=1
        tally[f'best_same_rounds/{grade}/{min(q["best_from_same_rounds"],3)}']+=1
        flag=q['best_from_same_rounds']<3
        if flag:
            tally[f'no_single_quote/{grade}']+=1
        results[row['id']]=dict(symbol=market['symbol'],target=grade,evidence=q)
        if flag or grade=='B':
            print(market['symbol'],grade,q,flush=True)
    scope.save_once(HERE/'开发共线可达性.json',dict(scope=scope.sha(scope.ACTIVE),role='development',
        code=scope.sha(Path(__file__)),checkpoint=scope.sha(BASE),counts=dict(tally),cases=results))
    print(dict(sorted(tally.items())),flush=True)


if __name__=='__main__':
    run()
