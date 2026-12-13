"""Decompose PT misses while keeping the input DL row and selector immutable."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('extended_named_benchmark',ROOT/'87_扩围验收独立试价.py')
extended=module_from_spec(spec)
spec.loader.exec_module(extended)
bench=extended.bench
from pt_module import measure as nominate,count_with_confirmed_arrivals
from pt_window_handoff import measure as handoff
from pt_witness_receipt import certify


def evaluate(raw,ref,coordinates,sets,review):
    p=raw['published']
    if (p['bar'],p['direction'],p['entry_sha'])!=(ref['at'],ref['side'],ref['prefix_sha']):
        return dict(stop='time_or_side')
    if p['grades']['dl']!='S':
        return dict(stop='DL_veto')
    if coordinates is None:
        return dict(stop='DL_span_missing')
    a,b=coordinates
    chart=raw['dataset']
    args=dict(market=chart,at=p['bar'],direction=p['direction'],dl=dict(grade='S',span=coordinates))
    groups_inside=[option for option in sets if min(option)>=a and max(option)<=b]
    if not groups_inside:
        return dict(stop='witness_outside_window',span=coordinates)
    frozen=bench.Context.freeze(chart,p['bar'],p['direction'],coordinates)
    fixed_line=extended.old.prior.given_line(frozen,ref['bands'][0],'actual_arrival')
    _,matches=bench.statistics(sets,[],fixed_line)
    known_joint=any(x['all_distinct'] for x in matches)
    if b-a+1<90:
        return dict(stop='window_under_90',span=coordinates,known_price_matches=known_joint)
    result=nominate(args,include_candidates=True)
    options=result.get('candidate_pool',[])
    if not options:
        return dict(stop='pool_unavailable',span=coordinates,known_price_matches=known_joint)
    inside=[c for c in options if bench.inside(c,ref)]
    qualified=[]
    proven=[]
    for c in inside:
        gated,proof=count_with_confirmed_arrivals(chart['bars'],a,b,p['bar'],p['direction'],c,c['eligible'])
        if not gated:
            continue
        receipt=certify(args,{**result,'line_candidate':c['center'],'gate':gated,'evidence':c,
                              'eligibility_proof':proof})
        qualified.append(c)
        _,w=bench.statistics(sets,[],receipt['used_tests'])
        if any(x['all_distinct'] for x in w):
            proven.append(c)
    selected=review['reason']=='joint_hit'
    if selected:
        stop='joint_hit'
    elif proven:
        stop='correct_line_and_reactions_eligible_but_not_chosen'
    elif qualified:
        stop='price_eligible_only_wrong_reactions'
    elif inside:
        stop='price_nominated_no_eligible_reactions'
    else:
        stop='price_not_nominated'
    if selected and not proven:
        stop='joint_hit_not_in_candidate_pool'
    return dict(stop=stop,span=coordinates,known_price_matches=known_joint,candidates=len(options),
                inside=len(inside),eligible=len(qualified),joint=len(proven),
                first=review['nomination']['center'] if review['nomination'] else None,
                named_choices=[q['center'] for q in proven],
                in_price_choices=[q['center'] for q in inside])


def trial(role):
    bench.scope.load_split(role)
    cases,_=bench.configure(role)
    merged=bench.FORENSICS/(role+'-原注具名反应扩围验收.json')
    snapshot=bench.read(merged)
    assert snapshot['code']==bench.sha(ROOT/'87_扩围验收独立试价.py')
    index={r['id']:r for r in snapshot['rows']}
    archive=extended.handoff.archive/role
    archive_seal=bench.read(archive/'几何候选封存.json')
    assert snapshot['nomination_seal']==bench.sha(archive/'几何候选封存.json')
    summaries=[]
    counters=defaultdict(lambda:defaultdict(Counter))
    for raw,ref in cases:
        row=index.get(ref['id'])
        if row is None:
            continue
        case=archive/(ref['id']+'.json')
        assert bench.sha(case)==archive_seal['files'][ref['id']]
        archived=bench.read(case)
        option=next((c for c in archived['options'] if 'official' in c['families']),None)
        official=option['window'] if option else None
        p=raw['published']
        args=dict(market=raw['dataset'],at=p['bar'],direction=p['direction'],
                  dl=dict(grade=p['grades']['dl'],span=official))
        revised=handoff(args)
        used=list(revised['pt']['parent']) if revised['pt']['parent'] is not None else None
        original=evaluate(raw,ref,official,row['witness_sets'],row['outcomes']['machine_DL_selected_price'])
        with_handoff=(original if used==official else evaluate(raw,ref,used,row['witness_sets'],
                      row['outcomes']['machine_DL_shadow_handoff']))
        outcomes=dict(original=original,with_handoff=with_handoff)
        summaries.append(dict(id=ref['id'],old_index=ref['n'],reference=ref['bands'][0],
                              direction=ref['side'],outcomes=outcomes))
        for group in ('all',ref['side'],ref['origin'],row['source']):
            for mode,arm in outcomes.items():
                counters[group][mode].update(['n',arm['stop']])
                if arm.get('known_price_matches'):
                    counters[group][mode].update(['can_certify_at_known_price'])
    out=bench.FORENSICS/(role+'-PT候选价与试价可达诊断.json')
    bench.save_once(out,dict(role=role,reference=bench.sha(merged),code=bench.sha(Path(__file__)),
                             stats=counters,rows=summaries))
    for mode,details in counters['all'].items():
        print(role,mode,dict(details),flush=True)


if __name__=='__main__':
    trial(sys.argv[1])
