"""SF facts and stage evidence are separate from adjustment sufficiency."""
from statistics import median
from .contracts import ModuleResult


def measure(context,release):
    a,b=release;cut=context.launch-1 if context.launch is not None else context.at
    if not 0<=a<=b<=cut:raise ValueError('Prior release must precede actual launch or visible observation cutoff')
    if context.parent is not None and a<context.parent[0]:
        raise ValueError('Release precedes this parent')
    bars=context.dataset['bars'];sign=1 if context.side=='long' else -1
    high=lambda r:sign*r['High' if sign==1 else 'Low']
    low=lambda r:sign*r['Low' if sign==1 else 'High']
    c=lambda r:sign*r['Close']
    run=bars[a:b+1];rest=bars[b+1:cut+1]
    unit=max(median(r['High']-r['Low'] for r in bars[max(0,a-32):b+1]),1e-8)
    top=max(map(high,run));bottom=min(map(low,run));height=max(top-bottom,unit)
    facts=dict(release_count=len(run),release_height=height,unit=unit,
        release_net=c(run[-1])-sign*run[0]['Open'],
        release_body_sum=sum(sign*(r['Close']-r['Open']) for r in run),
        adjustment_count=len(rest),adjustment_observed=bool(rest),
        adjustment_sufficient=None,observation_without_launch=context.launch is None,
        release_after_parent=a>context.parent[1] if context.parent else None,
        same_structure_verified=None)
    if rest:
        closes=list(map(c,rest));interval=max(map(high,rest))-min(map(low,rest))
        facts.update(drawback=(top-min(map(low,rest)))/height,
            recovered_fraction=(closes[-1]-bottom)/height,
            adjustment_range_ratio=interval/height,
            adjustment_net_ratio=(closes[-1]-closes[0])/height,
            adjustment_body_ratio=median(abs(r['Close']-r['Open']) for r in rest)/unit,
            extension_beyond_release=(max(map(high,rest))-top)/height,
            closes_beyond_release=sum(v>top for v in closes))
    spans={'release':[a,b]}
    if rest:spans['adjustment']=[b+1,cut]
    return ModuleResult('sf',context.key,'explicit_release_adjustment_facts_v1','measured',facts,spans).validate(context)


def assess(context,prior_release_verified=None,parent_consumed=None,search_complete=False):
    for value in (prior_release_verified,parent_consumed):
        if value is not None and type(value) is not bool:raise ValueError('Evidence must be Boolean or unknown')
    facts=dict(prior_release_verified=prior_release_verified,parent_consumed=parent_consumed,
               search_complete=search_complete,adjustment_sufficient=None)
    grade=None
    if parent_consumed is True:grade='3rd'
    elif parent_consumed is False:
        if prior_release_verified is True:grade='2nd'
        elif prior_release_verified is False and search_complete:grade='1st'
    return ModuleResult('sf',context.key,'explicit_stage_evidence_v1',
        'graded' if grade else 'missing_evidence',facts,{},grade).validate(context)
