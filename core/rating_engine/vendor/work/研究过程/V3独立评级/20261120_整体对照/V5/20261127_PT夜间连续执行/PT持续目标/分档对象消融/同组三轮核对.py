"""Compare supplied-band graders against the original registered reaction sequence."""
from collections import Counter
from math import isfinite
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
guard=runpy.run_path(str(NIGHT/'55_旧库固定分母与DL逐例锁.py'))
scope=guard['scope']
names=runpy.run_path(str(NIGHT/'96_参考窗下三轮与全登记的包络.py'))
from pt_full_body_departure import measure
from scripts.v3_benchmark.modular_v5.pt import normalize


def proof(market,point,band,window,registered):
    at,side=point
    a,z=window
    assert 0<=a<=z<at
    bars=normalize(market['bars'][a:z+1],side)
    unit=median(x['High']-x['Low'] for x in bars[-64:])
    if unit<=0 or not isfinite(unit):
        return None
    sign=1 if side=='long' else -1
    evidence=measure(bars,sorted(sign*x for x in band),unit)
    phases={}
    for case in evidence['standard']:
        e=dict(peak=case['peak']+a,contacts=[i+a for i in case['contacts']],
               away=case['away']+a)
        phases.setdefault(case['era'],[]).append(e)
    now=phases.get(evidence['final_era'],[])
    return dict(same_three_now=names['tests_match'](now,registered),
                same_three_in_one_phase=any(names['tests_match'](p,registered) for p in phases.values()),
                current=now, per_phase=phases, span=window)


def run():
    sources=dict(arms=HERE/'开发计分.json',
        names=NIGHT/'PT技术验证/development-原注具名反应扩围验收.json',
        measure=NIGHT/'PT技术验证/pt_full_body_departure.py',
        code=Path(__file__))
    arm=scope.read(sources['arms'])
    assert arm['stamp']['scope']==scope.sha(scope.ACTIVE)
    cases={r['id']:r for r in scope.load_split('development')}
    reference={r['id']:r for r in scope.read(sources['names'])['rows']}
    output={}
    totals=Counter()
    for ident,result in arm['cases'].items():
        file=scope.read(HERE/'开发回执'/(ident+'.json'))
        assert file['stamp']==arm['stamp'] and file['measure']['reason']=='measured'
        notes=reference.get(ident,{}).get('witness_sets',[])
        witnesses=names['normalized_groups'](notes)
        pt=scope.read(NIGHT/'PT分档230/行情事实/development'/(ident+'.json'))
        data=cases[ident]['dataset']
        old=pt['prediction']
        assert pt['input_sha']==scope.scope.digest(data)
        point=old['bar'],old['direction']
        options={}
        for label,r in result['conditions'].items():
            stage=file['measure']['arms'][label]
            trace=stage['trace']
            score='correct' if r['correct'] else 'wrong'
            if not r['selected_reference'] or not trace or not trace['band']:
                continue
            outcome='matched_price_without_registered_events'
            events=None
            if witnesses:
                a,z=trace['window'] or pt['reading']['prelaunch']
                z=min(z,pt['reading']['launch']-1)
                events=proof(data,point,trace['band'],[a,z],witnesses) if a<z else None
                outcome=('same_current_events' if events and events['same_three_now'] else
                    'same_events_only_in_earlier_phase' if events and events['same_three_in_one_phase'] else
                    'named_events_not_reconstructed')
            totals.update({f'{label}/{score}/{outcome}':1})
            options[label]=dict(correct=r['correct'],verdict=outcome,observed=events,
                                actual_band=trace['band'])
        if options:
            output[ident]=options
    scope.save_once(HERE/'同组三轮计分.json',dict(code={k:scope.sha(v) for k,v in sources.items()},
        scope=scope.sha(scope.ACTIVE),counts=dict(totals),rows=output,
        observations_only=True,registered_case_boundaries_used_for_diagnosis=True))
    for k,v in sorted(totals.items()):
        print(k,v,flush=True)


if __name__=='__main__':
    run()
