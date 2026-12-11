"""A first-initiation clock proposal for an unfinished front-quality context.

Retrieval and assessment are different roles. A retrieved confirmation candle
can identify an earlier first body. The policy below is a frozen research
hypothesis for B-quality watch candidates, not a universal trading rule.
"""
from . import research_runtime
from v3_entry_events import measure_entry


def candidate(dataset,coords,old_index,retrieval_index):
    old=coords[old_index];retrieved=coords[retrieval_index];trace=dict(old=list(old[:2]),retrieval=list(retrieved[:2]),candidate=None,status='keep_original')
    if old[1]!='long' or retrieved[1]!=old[1]:trace['reason']='unsupported_or_different_direction';return old_index,trace
    if retrieved[0]>old[0] or tuple(retrieved[2:])!=tuple(old[2:]):trace['reason']='different_or_later_proposal_episode';return old_index,trace
    at=retrieved[0];rows=dataset['bars'][:at+1];launch=at-int(measure_entry(rows,old[1])['proposal_bars'])+1
    index=next((i for i,c in enumerate(coords) if c[:2]==(launch,old[1]) and tuple(c[2:])==tuple(old[2:])),None)
    if index is None or launch>=old[0]:trace['reason']='no_earlier_first_launch_proposal';return old_index,trace
    anchor=float(old[2]);bars=dataset['bars'];before=bars[launch-1]['Close'] if launch else bars[launch]['Open']
    if not (bars[launch]['Open']<=anchor or before<=anchor):trace['reason']='launch_already_above_proposal_object';return old_index,trace
    crosses=[i for i in range(launch,old[0]+1) if bars[i]['Close']>=anchor]
    if not crosses:trace['reason']='no_confirmed_passage_by_old_clock';return old_index,trace
    first=crosses[0]
    if any(bars[i]['Close']<anchor for i in range(first,old[0]+1)):
        trace['reason']='proposal_object_reset_between_launch_and_old_clock';return old_index,trace
    trace.update(candidate=[launch,old[1]],status='first_launch_candidate',anchor=anchor,first_close_passage=first,
                 evidence_end=old[0],interpretation='Retrospective event retrieval; grading at the proposed clock uses only that prefix.')
    return index,trace


def front_watch(grades):
    return grades['dl']=='S' and all(grades[d] in ('S','A','B') for d in ('pt','lk')) and 'B' in (grades['pt'],grades['lk'])
