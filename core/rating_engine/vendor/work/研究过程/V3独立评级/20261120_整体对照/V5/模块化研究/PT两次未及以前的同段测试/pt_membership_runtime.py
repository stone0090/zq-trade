"""Consume fitted coefficients and the physical PT object inside the frozen dependency chain."""
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parent/'公共入口_内沿与外侧旧高的两道障碍'))
import outer_clock
import pt_return_retest
from pt_membership_market import measure,describe,choose,new_tests
from scripts.v3_benchmark.modular_v5 import pt_policy
from scripts.v3_benchmark.modular_v5.contracts import Context,digest

VERSION='v5-research-outer-clock-pt-reaction-membership'
previous_review=pt_return_retest.review

def predict(snapshot,bundle,coefficients):
    if len(coefficients)!=3: raise ValueError('Two market features and intercept required')
    def review(ds,at,side,grades,head,stop_heads,*args,**kwargs):
        updated,trace=previous_review(ds,at,side,grades,head,stop_heads,*args,**kwargs)
        z=trace.get('restoration_evidence')
        if updated['pt']!='A' or side!='long' or not z:return updated,trace
        ctx=Context.freeze(ds,at,side);sha=digest(ctx.dataset);assert sha==z['input_sha']
        bars=ctx.dataset['bars'];start,end=z['start'],z['end']
        if end<=start:return updated,trace
        band=z['band'];unit=median(b['High']-b['Low'] for b in bars[max(start,end-63):end+1])
        readings=measure(bars,start,end,band,unit)
        if not readings or not readings['flag']:return updated,trace
        events=new_tests(bars,start,end,band)
        w=dict(left=start,peaks=[e['peak'] for e in events],contacts=[e['contacts'] for e in events],confirmed=[e['confirmed'] for e in events])
        features=describe(bars,w,end)
        retained=w['peaks'][choose(features,coefficients):]
        trace={**trace,'reaction_membership':dict(input_sha=sha,band=band,window=[start,end],events=w['peaks'],
               features=features,retained=retained,lower_probes=[e['peak'] for e in readings['lower_probes']])}
        if len(retained)!=2:return updated,trace
        revised={**updated,'pt':'B'};trace.update(new='B',before_membership=updated['pt'])
        if grades['pt']!='B' and grades['lk']!='B' and grades['sf'] in ('1st','2nd'):
            gap=pt_policy.unresolved_gap(bars,side)
            if gap:
                feats=pt_policy.observations(bars,side)
                weakest=min(float(model.predict_proba([feats[k]])[0,1]) for k,model in stop_heads.items())
                trace.update(gap=gap,release_probability=weakest)
                if weakest<.5:revised.update(dict.fromkeys(('sf','ty','dn'),'不适用'))
        return revised,trace
    with patch.object(pt_return_retest,'review',review):
        r=outer_clock.predict(snapshot,bundle)
    return {**r,'research_variant':VERSION}
