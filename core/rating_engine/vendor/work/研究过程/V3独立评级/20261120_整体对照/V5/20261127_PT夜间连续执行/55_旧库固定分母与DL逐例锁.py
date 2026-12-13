"""Reproduce old automatic scores and compare a sealed offline PT-only candidate."""
from collections import defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import argparse
import copy
import re
import runpy

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('research_scope',ROOT/'52_两批封存与研究范围复核.py')
scope=module_from_spec(spec)
spec.loader.exec_module(scope)
base=scope.scope.replay
DIMS=base.DIMS
score=runpy.run_path(str(base.SCORER))['score']
from scripts.v3_benchmark.v3_entry_events import gated
OUT=ROOT/'PT技术验证'
BENCHMARK=OUT/'旧库逐例DL锁与固定分母核验.json'

GRADE_PROTOCOL={d:{'S','A','B','C','不适用','待定','未形成'} for d in DIMS}
GRADE_PROTOCOL.update(dl={'S','C'},sf={'不适用','待定','未形成','1st','2nd','3rd'})


def rows():
    return scope.load_split('development')+scope.load_split('validation')


def summaries(data):
    views=defaultdict(list)
    for r in data:
        views[r['origin']].append(r['id'])
        views[r['role']].append(r['id'])
        views['research_230'].append(r['id'])
    return views


def validate_receipt(data,candidate):
    assert candidate['baseline_release']==scope.scope.RELEASE
    assert candidate['scope_sha']==scope.sha(scope.ACTIVE)
    assert re.fullmatch('[a-f0-9]{64}',candidate['implementation_sha'])
    assert set(candidate['entries'])=={r['id'] for r in data}
    group_labels={r['reference']['group'] for r in data}|{r['published']['group'] for r in data}
    result={}
    for r in data:
        i=r['id']
        entry=candidate['entries'][i]
        assert entry['market_sha']==base.digest(r['dataset'])
        p=entry['prediction']
        assert p['group'] in group_labels
        assert type(p['bar']) is int and p['direction'] in ('long','short')
        assert set(p['grades'])==set(DIMS)
        for d,g in p['grades'].items():
            assert g in GRADE_PROTOCOL[d],(i,d,g)
        assert gated(p['grades'])==p['grades'],(i,'six-axis gate')
        locked=base.Context.freeze(r['dataset'],p['bar'],p['direction']).dataset
        assert base.digest(locked)==p['entry_sha']
        result[i]=p
    return result


def point(r):
    return (r['bar'],r['direction'],r['entry_sha'])


def record(r,p):
    at,side,sha=point(p)
    flat={c['dim']:(at,side,sha,p['grades'][c['dim']])==(
         c['at'],c['side'],c['input_sha'],c['reference']) for c in r['cells']}
    cumulative={}
    for i,d in enumerate(DIMS,1):
        parts=DIMS[:i]
        if all(x in flat for x in parts):
            cumulative[d]=all(flat[x] for x in parts)
    return dict(whole=all(flat.values()),opportunity=p['group']==r['group'],
                prefix=cumulative,per_dimension=flat)


def compare(data,output):
    old={r['id']:r['published'] for r in data}
    gt={r['id']:r['reference'] for r in data}
    views=summaries(data)
    reports={}
    changes=dict(whole_gained=[],whole_lost=[],dl_facts_changed=[],lk_grade_changed=[],
                 opportunity_gained=[],opportunity_lost=[])
    diff=defaultdict(list)
    for ident,previous in old.items():
        p=output[ident]
        if (*point(previous),previous['grades']['dl'])!=(*point(p),p['grades']['dl']):
            changes['dl_facts_changed'].append(ident)
        if previous['grades']['lk']!=p['grades']['lk']:
            changes['lk_grade_changed'].append(ident)
        x,y=record(gt[ident],previous),record(gt[ident],p)
        for k in ('whole','opportunity'):
            if x[k]!=y[k]:
                changes[k+('_gained' if y[k] else '_lost')].append(ident)
        for name in ('prefix','per_dimension'):
            for d,right in y[name].items():
                if right!=x[name][d]:
                    diff[name+'/'+d+('/gained' if right else '/lost')].append(ident)
    for name,ids in views.items():
        r={i:gt[i] for i in ids}
        b=score({i:old[i] for i in ids},r)
        a=score({i:output[i] for i in ids},r)
        idset=set(ids)
        assert all(a['prefix'][d]['total']==b['prefix'][d]['total'] for d in DIMS)
        reports[name]=dict(baseline=b,candidate=a,
             changed_cases={k:sorted(idset&set(v)) for k,v in {**changes,**diff}.items()})
    validation=reports['validation']['candidate']['prefix']['pt']
    prior180=reports['original_180']['candidate']
    assertions=dict(
        exact_DL_unchanged=not changes['dl_facts_changed'],
        isolated_LK_grade_unchanged=not changes['lk_grade_changed'],
        validation_pt_improved=validation['total']==36 and validation['correct']>26,
        old_180_whole_improved=prior180['whole']['total']==180 and prior180['whole']['correct']>117)
    historical50=reports['promoted_50']['candidate']['prefix']['pt']
    return dict(groups=reports,technical_gates=assertions,
                meets_old_library_gate=all(assertions.values()),
                full_pt_90_targets=dict(
                    old_180=prior180['prefix']['pt']['total']==135 and prior180['prefix']['pt']['correct']>=122,
                    previously_exposed_50=historical50['total']==24 and historical50['correct']>=22))


def baseline(data):
    no_op={r['id']:r['published'] for r in data}
    report=compare(data,no_op)
    g=report['groups']
    assert len(data)==230
    expected=dict(original_180=(174,180,104,135,117,180),promoted_50=(46,50,5,24,28,50))
    for name,(a,b,c,d,e,f) in expected.items():
        v=g[name]['baseline']
        assert (v['prefix']['dl']['correct'],v['prefix']['dl']['total'])==(a,b)
        assert (v['prefix']['pt']['correct'],v['prefix']['pt']['total'])==(c,d)
        assert (v['whole']['correct'],v['whole']['total'])==(e,f)
        assert v==g[name]['candidate']
    regressions=copy.deepcopy(no_op)
    first=next(r for r in data if r['published']['grades']['dl']=='S')
    flip=regressions[first['id']]
    flip['grades']['dl']='C'
    for d in DIMS[1:]:
        flip['grades'][d]='不适用'
    assertion=compare(data,regressions)
    assert not assertion['technical_gates']['exact_DL_unchanged']
    assert report['technical_gates']['exact_DL_unchanged']
    assert not report['meets_old_library_gate']
    scope.save_once(BENCHMARK,dict(read_only_rescore=True,old_library_report=report,
                  comparator_sha=scope.sha(Path(__file__)),production_release=scope.scope.RELEASE,
                  scope_sha=scope.sha(scope.ACTIVE),scoring_algorithm_sha=base.sha(base.SCORER),
                  known_bad_DL_mutation_rejected=True))
    for name,result in g.items():
        print(name,result['baseline']['prefix']['dl'],result['baseline']['prefix']['pt'],result['baseline']['whole'])


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--candidate',type=Path)
    p.add_argument('--report',type=Path)
    args=p.parse_args()
    data=rows()
    if args.candidate is None:
        baseline(data)
        return
    if args.report is None:
        p.error('--report is required with --candidate')
    manifest=scope.read(args.candidate)
    candidate=validate_receipt(data,manifest)
    report=compare(data,candidate)
    scope.save_once(args.report,dict(receipt=scope.sha(args.candidate),comparison=report,
                                   comparator_sha=scope.sha(Path(__file__))))
    print(report['technical_gates'],flush=True)


if __name__=='__main__':
    main()
