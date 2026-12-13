"""Isolated actual fixed-entry replay with one supplied market window.

References are admitted in this diagnostic harness only. The market payload,
coordinate, models and grading rules stay fixed in each arm.
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

from 窗口对照输入 import HERE, DOCUMENTED, source_rows
from DL模块评测 import upstream
from scripts.v3_benchmark.modular_v5.contracts import Context, digest
from scripts.v3_benchmark.modular_v5.facts import plain


def identity(structure):
    obj=structure.get('main')
    return tuple(obj) if obj is not None else None


def replace(structure, parent):
    rear=structure.get('rear')
    if rear is not None and not (parent[0] < rear[0] <= rear[1] <= parent[1]):
        rear=None
    return {**structure,'main':list(parent),'rear':rear}


def trace_window(row, arm):
    """Keep named input readers distinct so any fallback remains visible."""
    w=upstream.clock.runtime()
    from core import teacher_v3_runtime as teacher
    from scripts.v3_benchmark.modular_v5 import pt_market_input, research_runtime_v3
    from 未完成外沿试探的研究入口 import fixed,grade_at,saved_heads

    market=row['chart']
    at,side,stamp=row['target']
    target=Context.freeze(market,at,side)
    assert digest(target.dataset)==stamp
    replacement=tuple(row['reference_window']) if arm=='reference' else None
    events=[]
    base=w.ty.bank.engine
    producer=type(base).observations.__globals__

    def match(snapshot,direction):
        return direction==side and snapshot.get('sha256')==stamp

    def selector(origin, function, pair):
        def bound(snapshot,direction,*args,**kwargs):
            result=function(snapshot,direction,*args,**kwargs)
            if not match(snapshot,direction):
                return result
            structure,notes=result if pair else (result,None)
            raw=identity(structure)
            if replacement is not None:
                structure=replace(structure,replacement)
                if pair:
                    notes={**notes,'chosen':list(replacement),'status':'diagnostic_supplied_parent'}
            events.append(dict(stage=origin,computed=raw,supplied=identity(structure),
                               rear=structure.get('rear')))
            return (structure,notes) if pair else structure
        return bound

    def structural_inputs(chart,t,d):
        ctx,spans,counts,band=observations(chart,t,d)
        if t==at and d==side:
            assert digest(ctx.dataset)==stamp
            events.append(dict(stage='fixed_observations',span=spans.get('selected_structure'),
                               count=counts.get('selected_structure'),
                               band_span=band.spans.get('parent'),
                               band=band.facts.get('selected_band')))
        return ctx,spans,counts,band

    def features(ds,t,d,keys):
        result=joint_features(ds,t,d,keys)
        if result['sha']==stamp and (t,d)==(at,side):
            index=keys.index('v3_count')
            events.append(dict(stage='head_input',main_count=int(result['vector'][index])))
        return result

    def score(record,heads,dl_override=None):
        value=joint_score(record,heads,dl_override)
        if record['sha']==stamp:
            events.append(dict(stage='head_grade',value=value['dl'],explicit_override=dl_override,
                               main_count=int(record['vector'][heads['features'].index('v3_count')])))
        return value

    def v3_span(frame,start,end,*args,**kwargs):
        value=measure_window(frame,start,end,*args,**kwargs)
        if len(frame)==at+1 and kwargs.get('direction')==side:
            events.append(dict(stage='structure_measurement',span=(start,end),
                               grade=value['conditional_grades']['dl_grade']))
        return value

    def pricing(raw, event_name):
        def observe(ds,d,old,*args,**kw):
            grade=raw(ds,d,old,*args,**kw)
            if d==side and digest(ds)==stamp:
                events.append(dict(stage=event_name,before=old,after=grade,
                                   span=args[0].get('selected_structure') if args and isinstance(args[0],dict) else None,
                                   band=args[1] if len(args)>1 else None))
            return grade
        return observe

    def risk(ctx,spans,counts,quotes,*args):
        value=risk_impl(ctx,spans,counts,quotes,*args)
        if ctx.side==side and digest(ctx.dataset)==stamp:
            events.append(dict(stage='market_veto',span=spans.get('selected_structure'),
                               apply=bool(value['apply']),end=value['end']))
        return value

    observations=base.observations
    joint_features=fixed.joint.case_features
    joint_score=fixed.joint.score_entry
    measure_window=teacher.diagnose_structure_span
    risk_impl=fixed.market_veto
    with ExitStack() as scope, w.deps.threadpool_limits(limits=1):
        scope.enter_context(patch.object(teacher,'select_structure',
            selector('legacy_parent',teacher.select_structure,False)))
        scope.enter_context(patch.object(research_runtime_v3,'select',
            selector('scoped_parent',research_runtime_v3.select,True)))
        scope.enter_context(patch.object(pt_market_input,'extend_parent',
            selector('pt_input_parent',pt_market_input.extend_parent,True)))
        scope.enter_context(patch.dict(producer,{'extend_parent':
            selector('observation_parent',producer['extend_parent'],True)}))
        scope.enter_context(patch.object(teacher,'diagnose_structure_span',v3_span))
        scope.enter_context(patch.object(base,'observations',structural_inputs))
        scope.enter_context(patch.object(fixed.joint,'case_features',features))
        scope.enter_context(patch.object(fixed.joint,'score_entry',score))
        scope.enter_context(patch.object(fixed,'market_veto',risk))
        for name in ('rate_dl_with_quotes','rate171'):
            scope.enter_context(patch.object(fixed,name,pricing(getattr(fixed,name),name)))
        result=w.deps.at(w.ty.bank,market,w.ty.engine.menu(market),(at,side))
        assert (result['bar'],result['direction'],result['entry_sha'])==(at,side,stamp)
        grade,signals=grade_at(target.dataset['bars'],side,result['grades']['dl'],saved_heads())
    events.append(dict(stage='geometry_assessment',before=result['grades']['dl'],after=grade,signals=signals))
    return plain(dict(fixed=result['grades']['dl'],geometry_grade=grade,events=events))


def run(row):
    a=trace_window(row,'machine')
    b=trace_window(row,'reference')
    return {k:v for k,v in row.items() if k!='chart'}|dict(machine=a,reference=b)


def main():
    rows=list(source_rows())
    ready=[r for r in rows if r['qualified']]
    mode=sys.argv[1] if len(sys.argv)>1 else 'pilot'
    assert mode in ('pilot','all')
    if mode=='pilot':
        ready=[r for r in ready if r['active_before'] and r['symbol'] in ('KMI','CHRW','600664','300144')]
    directory=HERE/'逐例窗口对照'
    directory.mkdir(exist_ok=True)
    todo=[r for r in ready if not (directory/(r['id']+'.json')).is_file()]
    if todo:
        with ProcessPoolExecutor(min(6,len(todo))) as pool:
            pending=[pool.submit(run,r) for r in todo]
            for idx,job in enumerate(as_completed(pending),1):
                p=job.result()
                with (directory/(p['id']+'.json')).open('x') as f:
                    json.dump(p,f,ensure_ascii=False,allow_nan=False,indent=2)
                if mode=='pilot' or idx%20==0 or idx==len(todo):
                    print(idx,len(todo),p['symbol'],p['machine']['fixed'],p['reference']['fixed'],flush=True)
    results=[json.loads((directory/(r['id']+'.json')).read_text()) for r in ready]
    counts=Counter()
    for p in results:
        role=p['role']
        before=p['machine']['fixed']==p['expected']
        after=p['reference']['fixed']==p['expected']
        counts[role+'/n']+=1
        counts[role+'/initial_correct']+=before
        counts[role+'/reference_correct']+=after
        counts[role+'/gain']+=after and not before
        counts[role+'/loss']+=before and not after
    report=dict(counts=dict(counts),exclusions=dict(Counter(r['role'] for r in rows if not r['qualified'])),
                rows=results,source_sha=sha256(DOCUMENTED.read_bytes()).hexdigest(),
                code_sha=sha256(Path(__file__).read_bytes()).hexdigest())
    with (HERE/f'完整窗口对照-{mode}.json').open('x') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts),flush=True)


if __name__=='__main__':
    main()
