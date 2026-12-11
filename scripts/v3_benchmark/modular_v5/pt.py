"""Independent PT measurements in one parent and one supplied price band.

Pure observation, with full-body crossings, gaps, close transitions and completed
returns exposed separately. A touch and a completed independent test are not
interchangeable. Raw returns and a stricter inner-band subset have separate counts.
"""
from pathlib import Path
from statistics import median
import sys
from .contracts import ModuleResult
from .facts import plain

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v5_band_close_transition import observed_layers
from v5_band_diagnostic import reaction_facts


def normalize(rows, side):
    if side=='long':return [dict(r) for r in rows]
    return [{**r,'Open':-r['Open'],'Close':-r['Close'],'High':-r['Low'],'Low':-r['High']} for r in rows]


def measure(context, band):
    if not band[0]<=band[1]:raise ValueError('Band endpoints must be ordered')
    if context.parent is None:
        return ModuleResult('pt',context.key,'explicit_parent_band_events_v1','missing_evidence',{},{}).validate(context)
    start,end=context.parent;original=context.dataset['bars'][start:end+1]
    if len(original)<4:
        return ModuleResult('pt',context.key,'explicit_parent_band_events_v1','missing_evidence',{},
                            {'parent':context.parent}).validate(context)
    rows=normalize(original,context.side)
    normalized=list(band) if context.side=='long' else [-band[1],-band[0]]
    vector,trace=observed_layers(rows,normalized);lo,hi=normalized
    def at(indices):return [int(i)+start for i in indices]
    def groups(key):return [at(v) for v in trace[key]]
    bodies_up=[];bodies_down=[];gaps_up=[];gaps_down=[]
    for i,r in enumerate(rows):
        if r['Open']<lo and r['Close']>hi:bodies_up.append(i+start)
        if r['Open']>hi and r['Close']<lo:bodies_down.append(i+start)
        if i:
            if rows[i-1]['Close']<lo and r['Open']>hi:gaps_up.append(i+start)
            if rows[i-1]['Close']>hi and r['Open']<lo:gaps_down.append(i+start)
    touches=[i+start for i,r in enumerate(rows) if r['High']>=lo and r['Low']<=hi]
    unit=float(median(r['High']-r['Low'] for r in rows))
    outer_peaks={int(v[1]) for v in trace['outer_visits']}
    inner_only=[v for v in trace['after_return'] if int(v[1]) not in outer_peaks
                and rows[int(v[1])]['High']<=hi+.5*max(unit,1e-8)]
    events=dict(touches=touches,body_cross_direction=bodies_up,body_cross_opposite=bodies_down,
        gap_cross_direction=gaps_up,gap_cross_opposite=gaps_down,
        close_cross_direction=at(trace['close_up']),close_cross_opposite=at(trace['close_down']),
        completed_returns=groups('after_return'),inner_only_returns=[at(v) for v in inner_only],
        interrupted_returns=groups('interrupted'),
        pending_return=start+int(trace['pending']) if trace['pending'] is not None else None,
        completed_before_and_after=groups('inner'),outer_returns=groups('outer_visits'))
    facts=dict(band=list(map(float,band)),events=events,
        completed_post_recovery_count=len(events['completed_returns']),
        inner_only_post_recovery_count=len(events['inner_only_returns']),
        legacy_reaction_vector=plain(reaction_facts(rows,normalized)),legacy_layer_vector=plain(vector),
        unit=unit,
        warning='Legacy event measurements, not independently verified test semantics or a grade.')
    return ModuleResult('pt',context.key,'explicit_parent_band_events_v1','measured',facts,
                        {'parent':context.parent}).validate(context)


def measure_target_event(context,span,band):
    """Match the documented local touch/rejection task, not full test independence."""
    a,b=span
    if not 0<=a<=b<context.at:raise ValueError('Event must precede assessment')
    if not band[0]<=band[1]:raise ValueError('Band endpoints must be ordered')
    rows=normalize(context.dataset['bars'],context.side)
    lo,hi=band if context.side=='long' else (-band[1],-band[0])
    unit=median(r['High']-r['Low'] for r in rows[max(0,a-40):a])
    eps=max(abs(lo),abs(hi),1)*2**-23
    event=rows[a:b+1];after=rows[b+1:min(context.at+1,b+9)]
    peak=max(r['High'] for r in event)
    touch=any(r['High']>=lo-eps and r['Low']<=hi+eps for r in event)
    retreat=any(r['Close']<lo-eps and peak-r['Low']>=unit for r in after)
    return dict(touch=touch,retreat=retreat,local_rejection=touch and lo-eps<=peak<=hi+.25*unit+eps and retreat,
                unit=unit,peak=peak,span=[a,b],post_cutoff=min(context.at,b+8))
