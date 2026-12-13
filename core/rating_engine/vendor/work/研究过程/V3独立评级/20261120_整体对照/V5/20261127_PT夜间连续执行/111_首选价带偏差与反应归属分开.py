"""Separate an off-center line within the same reaction family from selecting another object."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('market_only_options',ROOT/'104_既有价带的同源留出排序.py')
methods=module_from_spec(spec)
spec.loader.exec_module(methods)
b=methods.b
cap=methods.physical.cap
core=cap.prior.extended


def shared_chronological_visits(lhs,rhs):
    """Ordered one-to-one proof that can never match one reaction twice."""
    left=[set(x['contacts']) for x in lhs]
    right=[set(x['contacts']) for x in rhs]
    last=[0]*(len(right)+1)
    for a in left:
        holds=[0]
        for j,c in enumerate(right,1):
            both=bool(a & c)
            holds.append(max(holds[-1],last[j],last[j-1]+both))
        last=holds
    return last[-1]


def inspect(raw,ref,ids,args,aligned):
    expected=cap.normalized_groups(ids)
    first,choices=methods.state(args)
    if not aligned:
        return dict(result='entry_conflict',candidates=len(choices))
    early=first['nomination']
    original=first['used_tests']
    same_price=b.inside(early,ref)
    great=same_price and cap.tests_match(original,expected)
    correct=[(c,tests) for c in choices if b.inside(c,ref) for tests in c['histories']
             if cap.tests_match(tests,expected)]
    if great:
        result='correct'
    elif not correct:
        result='no_permitted_option_has_both'
    elif not first['qualifies']:
        result='original_not_qualified'
    elif any(shared_chronological_visits(original,z)>=3 for _,z in correct):
        result='same_three_actual_groups_other_representative'
    else:
        result='another_group_of_actual_reactions'
    same_band=False
    if early:
        same_band=any(max(early['band'][0],c['band'][0])<=min(early['band'][1],c['band'][1])
                      for c,_ in correct)
    alternate=max((shared_chronological_visits(original,events) for _,events in correct),default=0)
    unique=len({float(format(c['center'],'.10g')) for c,_ in correct})
    return dict(result=result,candidates=len(choices),right_price=same_price,
                actual_matches=great,choice_was_eligible=first['qualifies'],oracle_both=bool(correct),
                overlapping_bands_with_correct_alternative=same_band,
                right_alternative_prices=unique,largest_same_visit_overlap=alternate)


def run(role):
    guard=core.handoff.trial.windows.trial.guard
    guard.load_split(role)
    samples,_=b.configure(role)
    index=b.read(b.FORENSICS/(role+'-原注具名反应扩围验收.json'))
    named={z['id']:z['witness_sets'] for z in index['rows']}
    store=core.handoff.archive/role
    pins=b.read(store/'几何候选封存.json')
    tally=defaultdict(lambda:defaultdict(Counter))
    detail=[]
    for sample,ref in samples:
        rid=ref['id']
        if rid not in named:
            continue
        src=store/(rid+'.json')
        assert b.sha(src)==pins['files'][rid]
        q=next((v for v in b.read(src)['options'] if 'official' in v['families']),None)
        p=sample['published']
        ds=sample['dataset']
        ref_args=dict(market=ds,at=ref['at'],direction=ref['side'],dl=dict(grade='S',span=ref['parent']))
        formal_args=dict(market=ds,at=p['bar'],direction=p['direction'],
                         dl=dict(grade=p['grades']['dl'],span=q['window'] if q else None))
        point=(p['bar'],p['direction'],p['entry_sha'])==(ref['at'],ref['side'],ref['prefix_sha'])
        values={}
        for mode,args,ok in (('given_DL',ref_args,True),('published_DL',formal_args,point)):
            evidence=inspect(sample,ref,named[rid],args,ok)
            values[mode]=evidence
            for key in ('all',ref['origin'],ref['side'],ref['grade']):
                stats=tally[key][mode]
                stats.update(['n',evidence['result']])
                if evidence['result']!='entry_conflict':
                    stats['oracle_candidate_matches']+=evidence['oracle_both']
                    stats['overlapping_bands_despite_wrong_reactions']+=(
                        evidence['result']=='another_group_of_actual_reactions' and
                        evidence['overlapping_bands_with_correct_alternative'])
        detail.append(dict(id=rid,n=ref['n'],reference=ref['bands'][0],diagnosis=values))
    report=b.FORENSICS/(role+'-首选价偏与反应归属诊断.json')
    b.save_once(report,dict(study=b.sha(Path(__file__)),features=b.sha(ROOT/'104_既有价带的同源留出排序.py'),
        reviewed_input=b.sha(store/'几何候选封存.json'),scope=role,metrics=tally,
        rows=detail if role=='development' else [],technical_only=True))
    for k,v in tally['all'].items():
        print(role,k,dict(v),flush=True)


if __name__=='__main__':
    run(sys.argv[1])
