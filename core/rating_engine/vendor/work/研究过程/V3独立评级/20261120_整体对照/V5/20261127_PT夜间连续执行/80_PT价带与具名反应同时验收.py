"""Score selected PT price and named reactions jointly, at protected coordinates."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
def local(name,p):
    s=spec_from_file_location(name,ROOT/p)
    m=module_from_spec(s)
    s.loader.exec_module(m)
    return m

handoff=local('validated_handoff','72_独立窗交接模块验收.py')
prior=local('fixed_price_measure','29_合并证据候选.py')
bench=handoff.bench
OUT=bench.FORENSICS
from pt_witness_receipt import certify
from pt_window_handoff import measure


def compare(result,reference,aligned=True):
    e=result['used_tests'] if aligned else []
    pair, named=bench.statistics([x for x in reference['witness_sets'] if len(x)>=3],reference['pairs'],e)
    price=bool(aligned and result['qualifies'] and bench.inside(result['nomination'],reference))
    same=bool(any(x['all_distinct'] for x in named))
    valid=reference['grade']!='C'
    return dict(n=1,positive=valid,coordinate_matches=aligned,positive_price=valid and price,
         negative_false=not valid and aligned and result['qualifies'],named_cases=valid and bool(named),
         disjoint_named=valid and same,price_and_three_named=valid and price and same,
         declared_pairs=len(pair) if valid else 0,exact_pairs=sum(q['correct'] for q in pair) if valid else 0,
         at_least_one_exact_pair=valid and any(q['correct'] for q in pair),
         eligible_receipt=result['qualifies'],nomination=result['nomination'],
         used_visit_peaks=[q['peak'] for q in e])


def trial(role):
    scope=handoff.trial.windows.trial.guard
    scope.load_split(role)
    cases,_=bench.configure(role)
    archive=handoff.archive/role
    sealed=bench.read(archive/'几何候选封存.json')
    rows=[]
    totals=defaultdict(lambda:defaultdict(Counter))
    chosen=['reference_DL','actual_machine_dl','actual_machine_dl_with_shadow_handoff','given_DL_and_exact_PT']
    for raw,r in cases:
        ds=raw['dataset']
        at,side=r['at'],r['side']
        ctx,_,_=bench.coordinate(raw,r,'reference_DL')
        reference_args=dict(market=ds,at=at,direction=side,dl=dict(grade='S',span=r['parent']))
        original=certify(reference_args)
        direct=compare(original,r)
        row_id=r['id']
        point=archive/(row_id+'.json')
        assert bench.sha(point)==sealed['files'][row_id]
        formal=bench.read(point)
        p=raw['published']
        flag=(p['bar'],p['direction'],p['entry_sha'])==(at,side,r['prefix_sha'])
        one=next((q for q in formal['options'] if 'official' in q['families']),None)
        span=one['window'] if one else None
        market=dict(market=ds,at=p['bar'],direction=p['direction'],dl=dict(grade=p['grades']['dl'],span=span))
        generated=measure(market)
        actual=compare(certify(market,generated['original_pt']),r,flag)
        recovery=compare(certify(market,generated['pt']),r,flag)
        periods=prior.given_line(ctx,r['bands'][0],'actual_arrival')
        exact=dict(used_tests=periods,qualifies=len(periods)>=3,nomination=dict(center=sum(r['bands'][0])/2))
        known=compare(exact,r)
        selected=dict(zip(chosen,(direct,actual,recovery,known),strict=True))
        for group in ('all',side,r['grade'],r['origin']):
            for mode,value in selected.items():
                totals[group][mode].update({k:v for k,v in value.items() if isinstance(v,(int,bool))})
        rows.append(dict(id=row_id,n=r['n'],side=side,grade=r['grade'],outcomes=selected))
    bench.save_once(OUT/(role+'-PT价带与具名反应同时验收.json'),dict(
        mode=role,truth=bench.sha(bench.REFERENCE_SEAL),code=bench.sha(Path(__file__)),
        witness_module=bench.sha(OUT/'pt_witness_receipt.py'),metrics=totals,rows=rows))
    for mode,data in totals['all'].items():
        print(role,mode,dict(data),flush=True)


if __name__=='__main__':
    trial(sys.argv[1])
