"""Derive PT evidence used for qualification from one pure market measurement."""
from statistics import median

from pt_check import Context,digest
from pt_module import measure as observe_PT
from pt_reaction_stream import measure as stream_PT
from scripts.v3_benchmark.modular_v5.pt import normalize


def record(raw,event,approach,side):
    peak=event['peak']
    group=dict(
        peak=peak,
        contacts=list(event['contacts']),
        away=event['away'],
        arrival=approach,
        actual_price=raw[peak]['High' if side=='long' else 'Low'],
        body_at_peak=[raw[peak]['Open'],raw[peak]['Close']],
        retreat_close=raw[event['away']]['Close'],
    )
    assert group['contacts'][0]<=peak<=group['contacts'][-1]<group['away']
    return group


def certify(value, observation=None):
    result=observe_PT(value) if observation is None else observation
    ctx=Context.freeze(value['market'],value['at'],value['direction'])
    assert result['input_sha']==digest(ctx.dataset) and result['side']==ctx.side
    if result['line_candidate'] is None:
        return dict(qualifies=False,nomination=None,used_tests=[],retracted_tests=[],
                    explicit_status=result['status'])
    start,end=result['parent']
    source=ctx.dataset['bars']
    evidence=result['evidence']
    proof=result['eligibility_proof']
    removed=set(proof['retracted_original_visits'])
    accepted=[];retracted=[]
    for event in evidence['accepted']:
        if event['peak'] in removed:
            retracted.append(record(source,event,'confirmed_return_or_prior_release',ctx.side))
        else:
            accepted.append(record(source,event,'retained_candidate_reaction',ctx.side))
    if proof['boundary_reaction_confirms_third']:
        price_side=1 if ctx.side=='long' else -1
        band=sorted(price_side*q for q in evidence['band'])
        rows=normalize(source[start:end+1],ctx.side)
        unit=max(float(median(b['High']-b['Low'] for b in rows[-64:])),1e-10)
        details=stream_PT(rows,band,unit)
        new=next(e for e in details['standard'] if e['first']==0)
        corrected=dict(peak=start+new['peak'],away=start+new['away'],contacts=[start+k for k in new['contacts']])
        accepted.insert(0,record(source,corrected,'first_visible_contact_from_inside',ctx.side))
    observed=[]
    for event in accepted:
        assert start<=event['contacts'][0]<=event['peak']<event['away']<=end<=ctx.at
        observed.extend(event['contacts'])
    assert len(observed)==len(set(observed))
    assert not result['gate'] or len(accepted)>=3
    return dict(qualifies=bool(result['gate']),nomination=dict(center=result['line_candidate'],band=evidence['band'],
                scope=[start,end]),used_tests=accepted if result['gate'] else [],retracted_tests=retracted,
                candidate_tests=accepted,explicit_status=result['status'],entry_sha=result['input_sha'],
                outside_breaks=list(evidence['body_cross']),outside_gaps=list(evidence['gap_cross']),
                inward_recaptures=list(evidence['recovery']),awaiting_next_reaction=proof['pending'])
