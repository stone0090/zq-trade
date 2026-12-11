"""Complete missing development clock supervision; never pass truth to inference."""
from dataclasses import replace
from .research_runtime_v12 import VERSION


def clock_layers(bundle):
    if bundle.variant!=VERSION:raise ValueError('Expected the complete recipe12 research bundle')
    b11=bundle.previous;b10=b11.previous;b9=b10.previous;b8=b9.previous;b7=b8.previous;b5=b7.previous;b4=b5.previous
    return b11,b10,b9,b8,b7,b5,b4


def install_clocks(bundle,head16=None,head17=None):
    b11,b10,b9,b8,b7,b5,b4=clock_layers(bundle)
    if head16 is not None and head16.n_features_in_!=16:raise ValueError('Expected16-column fallback head')
    if head17 is not None and head17.n_features_in_!=17:raise ValueError('Expected17-column augmented head')
    base=b4.original[0] if head16 is None else {**b4.original[0],'locator':head16}
    n4=replace(b4,original=(base,*b4.original[1:]));n5=replace(b5,previous=n4);n7=replace(b7,previous=n5);n8=replace(b8,previous=n7);n9=replace(b9,previous=n8);n10=replace(b10,previous=n9,clock_head=b10.clock_head if head17 is None else head17)
    return replace(bundle,previous=replace(b11,previous=n10))


def eligible_additions(meta,cells,original_rows,coords_by_n,allowed):
    """Fitting-only reference use: coherent clock, development, allowed source.

    Original rows are not relabeled or reordered. This function returns only
    missing cases whose one unambiguous clock already belongs to the frozen
    market candidate pool. Grade letters are not input features or targets.
    """
    used={r['n'] for r in original_rows};result=[];excluded=[]
    for m in sorted(meta,key=lambda r:r['n']):
        n=m['n'];reason=None
        if m['split']!='development':reason='not_development'
        elif m['cluster'] not in allowed:reason='source_not_allowed'
        elif n in used:continue
        clocks=sorted({(c['at'],c['side']) for c in cells if c['n']==n})
        if reason is None and len(clocks)!=1:reason='reference_clock_not_unique'
        coords=coords_by_n[n]
        if reason is None and list(clocks[0]) not in [list(c[:2]) for c in coords]:reason='reference_clock_not_in_frozen_pool'
        if reason is not None:excluded.append(dict(n=n,reason=reason));continue
        y=[tuple(c[:2])==clocks[0] for c in coords]
        if sum(y)!=1:raise ValueError('One unique positive candidate required')
        negatives=sum(not value for value in y);weights=[1. if value else 1/max(1,negatives) for value in y]
        result.append(dict(n=n,source=m['cluster'],input_sha=m['sha'],coords=coords,targets=y,weights=weights,target_origin='coherent_frozen_scored_clock_development_only'))
    return result,excluded
