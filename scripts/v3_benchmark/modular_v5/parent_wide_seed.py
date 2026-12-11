"""Fallback context from an omitted outer price object and actual body passage.

Keep every already extended accepted context. Only an unchanged narrow context
may propose an earlier start, using the existing90bar search and fitted selector.
No reference parent, band, counts, symbol or case identity enters this function.
"""
from .pt_pool import prepare_expanded
from .parent_pt_reactions import winner,completed_tests
from v3_entry_events import measure_entry


def select(frozen,side,accepted,accepted_trace,selector):
    main=accepted['main'];trace=dict(status='unchanged',base=main,chosen=main)
    if side!='long' or not main or accepted_trace['status']!='unchanged':return accepted,trace
    bars=frozen['dataset']['bars'];at=len(bars)-1;left,end=main;end=min(end,at-1)
    if end-left<5 or 'target_center' not in accepted_trace:return accepted,trace
    begin=max(0,left-90);pair=prepare_expanded(frozen['dataset'],f'{at}_{side}',parent=[begin,main[1]],wick=True)
    if not pair:return accepted,trace
    center,unit=winner(pair,selector);old_center=accepted_trace['target_center'];old_unit=accepted_trace['unit']
    trace.update(wide_seed=center,unit=unit,old_seed=old_center,search=[begin,end])
    if max(center-unit*.5,old_center-old_unit*.5)<=min(center+unit*.5,old_center+old_unit*.5):return accepted,trace
    launch=at-int(measure_entry(bars,side)['proposal_bars'])+1
    if not any(r['Open']<=center<r['Close'] for r in bars[launch:]):return accepted,trace
    proof_end=min(end,launch-1);band=[center-unit*.5,center+unit*.5]
    beyond=[i for i in range(begin,proof_end+1) if bars[i]['Close']>band[1]]
    proof_start=beyond[-1]+1 if beyond else begin
    if proof_end-proof_start<6:return accepted,trace
    events=completed_tests(bars[proof_start:proof_end+1],band,unit)
    for e in events:e.update(peak=e['peak']+proof_start,away=e['away']+proof_start)
    good=[e for e in events if e['accepted']]
    trace.update(launch=launch,band=band,proof_window=[proof_start,proof_end],events=events,candidates=[])
    if len(good)<3 or not any(e['peak']<left for e in good):return accepted,trace
    # Start at an observed completed test. Do not prepend an arbitrary trough
    # that may borrow the directional approach preceding the first test.
    for start in sorted({e['peak'] for e in good if e['peak']<left}):
        if main[1]-start+1<90 or sum(e['peak']>=start for e in good)<3:continue
        candidate=[start,main[1]];new_pair=prepare_expanded(frozen['dataset'],f'{at}_{side}',parent=candidate,wick=True)
        if not new_pair:continue
        new_center,new_unit=winner(new_pair,selector)
        overlaps=max(center-unit*.5,new_center-new_unit*.5)<=min(center+unit*.5,new_center+new_unit*.5)
        trace['candidates'].append(dict(parent=candidate,selected_center=new_center,same_object_overlap=bool(overlaps)))
        if overlaps:
            trace.update(status='earlier_body_crossed_outer_object',chosen=candidate)
            return {**accepted,'main':candidate},trace
    return accepted,trace
