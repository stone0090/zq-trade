"""Explicit PT confidence/backoff policy, preserving frozen witness and stops."""
from . import research_runtime
import v5_bound_excursion_replay as boundary
from v5_nested_pt_supervision import evidence
from v5_release_eligibility import facts
from v5_upper_edge_witness import verified_reactions
from v5_adverse_gap_evidence import unresolved_gap
from v5_release_stop_replay import observations


def review(ds,at,side,grades,head,stop_heads,threshold=.75,candidate_prepare=None):
    if threshold not in (.5,.75):raise ValueError('Use the frozen direct or conservative policy')
    old=grades['pt'];key=f'{at}_{side}'
    if side!='long' or old not in ('A','B'):return grades,{}
    pair=(candidate_prepare or boundary.prepare)(ds,key,wick=True)
    if not pair:return grades,{}
    rows=ds['bars'][:at+1];x=evidence(pair,head['selector'])+facts(rows,side)
    classifier=head['grader'];prob=float(classifier.predict_proba([x])[0,list(classifier.classes_).index('B')])
    new=old
    if max(prob,1-prob)>=threshold:new='B' if prob>.5 else 'A'
    proof=verified_reactions(ds,key) if old=='A' and new=='B' else None
    if proof:new=old
    updated={**grades,'pt':new};trace=dict(prob=prob,old=old,new=new,witness=proof)
    if new=='B' and old!='B' and grades['lk']!='B' and grades['sf'] in ('1st','2nd'):
        gap=unresolved_gap(rows,side)
        if gap:
            features=observations(rows,side)
            weakest=min(float(model.predict_proba([features[k]])[0,1]) for k,model in stop_heads.items())
            trace.update(gap=gap,release_probability=weakest)
            if weakest<.5:updated.update(dict.fromkeys(('sf','ty','dn'),'不适用'))
    return updated,trace
