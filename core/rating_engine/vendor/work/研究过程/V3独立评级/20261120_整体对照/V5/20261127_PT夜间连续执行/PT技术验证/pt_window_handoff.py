"""Optional PT observation adapter for an already selected and passed DL result.

The base PT component reads exactly the DL span. This adapter can separately
expose evidence from a longer market window corroborated by two starts and the
same named price reactions. It never revises the caller's DL grade or span.
"""
import argparse
import json
import sys

from pt_check import Context
from pt_module import measure as measure_in_one_window
from scripts.v3_benchmark.modular_v5.parent_market_pool import ParentMarketPool
from scripts.v3_benchmark.modular_v5.parent_recurrence import propose as price_recurrence


def candidate_windows(context,span):
    left,right=span
    latest={right,min(right,context.at-1)}
    loader=ParentMarketPool()
    observations=loader.produce(context).facts
    raw=observations.get('raw_main')
    candidates=[item['span'] for item in observations.get('candidates',[])]
    if raw:
        candidates.append(raw)
    candidates.extend(item['span'] for item in price_recurrence(
        context.dataset['bars'],context.at,context.side,span) if item['origin']!='base')
    return sorted({(int(a),int(b)) for a,b in candidates if a<left and b in latest and b-a+1>=90})


def same_level_and_reactions(a,b):
    x,y=a['result'],b['result']
    la,ha=x['evidence']['band']
    lb,hb=y['evidence']['band']
    common=a['current_visits']&b['current_visits']
    return len(common)>=3 and la<=y['line_candidate']<=ha and lb<=x['line_candidate']<=hb


def supported_alternatives(context,dl):
    span=dl['span']
    left,right=span
    qualified=[]
    for a,b in candidate_windows(context,span):
        result=measure_in_one_window(dict(market=context.dataset,at=context.at,direction=context.side,
                                          dl=dict(grade=dl['grade'],span=[a,b])))
        if not result.get('gate'):
            continue
        signs=set(result['eligibility_proof']['supported_closed_visits_after_release'])
        if len(signs)>=3 and any(k<left for k in signs) and any(left<=k<=right for k in signs):
            qualified.append(dict(span=[a,b],result=result,current_visits=signs))
    return qualified


def measure(value):
    original=measure_in_one_window(value)
    supplied=value['dl']
    result=dict(entry_sha=original['input_sha'],cutoff=original['cutoff'],direction=value['direction'],
                original_dl=supplied,original_pt=original,pt=original,handoff=None)
    if original.get('gate') or supplied['grade']!='S' or not supplied['span'] or value['at']<100:
        return result
    context=Context.freeze(value['market'],value['at'],value['direction'])
    candidates=supported_alternatives(context,supplied)
    measured=[]
    for c in candidates:
        starts=sorted({r['span'][0] for r in candidates if same_level_and_reactions(c,r)})
        if len(starts)>=2:
            measured.append((c,starts))
    if not measured:
        return result
    c,starts=max(measured,key=lambda q:(len(q[1]),q[1][-1]-q[1][0],-q[0]['span'][0]))
    receipt=c['result']
    sign=1 if context.side=='long' else -1
    outer=max(sign*x for x in receipt['evidence']['band'])
    t=context.dataset['bars'][context.at]
    if sign*t['Open']<=outer<sign*t['Close']:
        assert receipt['input_sha']==original['input_sha']
        result.update(pt=receipt,handoff=dict(kind='same_CLOSED_reactions_across_alternative_windows',
                     original_DL_span=supplied['span'],pt_observation_span=c['span'],
                     shared_window_starts=starts,accepted_market_peak_indices=sorted(c['current_visits'])))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    value=json.load(sys.stdin)
    print(json.dumps(measure(value),ensure_ascii=False,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
