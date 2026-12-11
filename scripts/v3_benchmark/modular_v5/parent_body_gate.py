"""Ablate only the launch-body predicate in the frozen wide-parent fallback.

The seed and completed body-policy decisions may be reused after their input,
selector and accepted-parent identity is verified by the calling collector.
Other event-dependent seed measurements remain inherited. No independent
accumulation or full DN-independence claim follows from removing one predicate.
"""
from copy import deepcopy
from . import parent_wide_seed as old
from v3_entry_events import measure_entry


def continue_without_body(frozen,side,accepted,accepted_trace,selector,body_trace):
    trace=deepcopy(body_trace);main=accepted['main']
    if side!='long' or main is None or accepted_trace['status']!='unchanged' or 'wide_seed' not in trace:
        return {**accepted,'main':trace['chosen']},trace
    center,unit=trace['wide_seed'],trace['unit'];old_center=accepted_trace['target_center'];old_unit=accepted_trace['unit']
    if max(center-unit*.5,old_center-old_unit*.5)<=min(center+unit*.5,old_center+old_unit*.5):
        return {**accepted,'main':trace['chosen']},trace
    bars=frozen['dataset']['bars'];at=len(bars)-1;launch=at-int(measure_entry(bars,side)['proposal_bars'])+1
    body=any(r['Open']<=center<r['Close'] for r in bars[launch:])
    # A passed body guard makes every subsequent old decision reusable.
    if body:
        return {**accepted,'main':trace['chosen']},trace
    if 'launch' in trace:raise ValueError('Failed body guard conflicts with frozen trace')
    begin,end=trace['search'];proof_end=min(end,launch-1);band=[center-unit*.5,center+unit*.5]
    beyond=[i for i in range(begin,proof_end+1) if bars[i]['Close']>band[1]]
    proof_start=beyond[-1]+1 if beyond else begin
    trace['removed_predicate']=dict(body_cross_present=False,launch=launch,
        scope='Only the old body-cross gate is disabled; inherited launch cutoff and seed features remain.')
    if proof_end-proof_start<6:return accepted,trace
    events=old.completed_tests(bars[proof_start:proof_end+1],band,unit)
    for event in events:event.update(peak=event['peak']+proof_start,away=event['away']+proof_start)
    good=[e for e in events if e['accepted']]
    trace.update(launch=launch,band=band,proof_window=[proof_start,proof_end],events=events,candidates=[])
    if len(good)<3 or not any(e['peak']<main[0] for e in good):return accepted,trace
    for start in sorted({e['peak'] for e in good if e['peak']<main[0]}):
        if main[1]-start+1<90 or sum(e['peak']>=start for e in good)<3:continue
        candidate=[start,main[1]]
        pair=old.prepare_expanded(frozen['dataset'],f'{at}_{side}',parent=candidate,wick=True)
        if not pair:continue
        new_center,new_unit=old.winner(pair,selector)
        overlap=max(center-unit*.5,new_center-new_unit*.5)<=min(center+unit*.5,new_center+new_unit*.5)
        trace['candidates'].append(dict(parent=candidate,selected_center=new_center,same_object_overlap=bool(overlap)))
        if overlap:
            trace.update(status='earlier_outer_object_without_body_gate',chosen=candidate)
            return {**accepted,'main':candidate},trace
    return accepted,trace
