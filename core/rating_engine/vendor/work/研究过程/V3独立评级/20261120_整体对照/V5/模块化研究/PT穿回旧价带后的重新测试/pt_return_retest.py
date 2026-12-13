"""Isolated V5 market runtime. Restored reactions are evaluated inside the PT review."""
from pathlib import Path
import importlib.util
from unittest.mock import patch
from core import teacher_v3_runtime as runtime
from v3_entry_events import measure_entry
from scripts.v3_benchmark.modular_v5 import pt_policy,pt_witness_binding
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from 完整离带 import measure

OUT=Path(__file__).resolve().parent
prior_path=OUT.parent/'PT旧反应在所选价带越线后的有效性/pt_selected_band_reset.py'
spec=importlib.util.spec_from_file_location('v5_research_pt_reset_dependency',prior_path)
prior=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
VERSION='v14-pt-selected-band-reset-and-retest'
original_review=pt_witness_binding.review


def review(ds,at,side,grades,head,stop_heads,*args,**kwargs):
    updated,trace=original_review(ds,at,side,grades,head,stop_heads,*args,**kwargs)
    band=trace.get('PT_object_binding',{}).get('selected_band')
    if side!='long' or updated['pt']!='A' or band is None:
        return updated,trace
    ctx=Context.freeze(ds,at,side)
    sha=digest(ctx.dataset)
    bars=ctx.dataset['bars']
    parent=runtime.select_structure(dict(dataset=ctx.dataset,sha256=sha),side)['main']
    if parent is None: raise ValueError('Bound PT object without its market parent')
    launch=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    start,end=parent[0],min(parent[1],launch-1)
    observation=measure(bars,start,end,band)
    trace={**trace,'restoration_evidence':dict(input_sha=sha,band=band,start=start,end=end,reading=observation)}
    if not observation or not observation['qualifies']:return updated,trace
    revised={**updated,'pt':'B'}
    trace.update(new='B',before_retest='A')
    # Reapply the original, conditional downstream release check to this downgrade.
    if grades['pt']!='B' and grades['lk']!='B' and grades['sf'] in ('1st','2nd'):
        gap=pt_policy.unresolved_gap(bars,side)
        if gap:
            features=pt_policy.observations(bars,side)
            weakest=min(float(model.predict_proba([features[k]])[0,1]) for k,model in stop_heads.items())
            trace.update(gap=gap,release_probability=weakest)
            if weakest<.5:revised.update(dict.fromkeys(('sf','ty','dn'),'不适用'))
    return revised,trace


def predict(snapshot,bundle):
    with patch.object(pt_witness_binding,'review',review):
        result=prior.predict(snapshot,bundle)
    return {**result,'research_variant':VERSION}
