"""Single spacing feature on the accepted61-column PT grading architecture."""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from .contracts import Context,digest
from .pt_grade import KEEP
from .pt_pool import prepare_expanded,auto_band
from .pt_time_persistence import measure
from .pt_retained_witness import review as original_review
from . import retained_trial_runtime as assembly
from . import research_runtime_v3 as parent
from . import research_runtime_v4 as current
from .wide_seed_runtime import context_scope as wide_scope
from core import teacher_v3_runtime as runtime


class TimeAugmentedHead:
    def __init__(self,model,scalar,expected_prior35):self.model=model;self.scalar=scalar;self.expected=np.asarray(expected_prior35)
    @property
    def classes_(self):return self.model.classes_
    def predict_proba(self,X):
        values=np.asarray(X)
        if values.ndim!=2 or values.shape[1]!=66:raise ValueError('Expected frozen66 PT schema')
        np.testing.assert_allclose(values[:,:35],np.tile(self.expected,(len(values),1)),rtol=1e-12,atol=1e-12)
        return self.model.predict_proba(np.column_stack((values[:,KEEP],np.full(len(values),self.scalar))))
    def predict(self,X):return self.classes_[np.argmax(self.predict_proba(X),axis=1)]


def review(ds,at,side,grades,head,stop,model):
    if side!='long' or grades['pt'] not in ('A','B'):return original_review(ds,at,side,grades,head,stop,True,'candidate',0)
    ctx=Context.freeze(ds,at,side);main=runtime.select_structure(dict(dataset=ctx.dataset,sha256=digest(ctx.dataset)),side)['main']
    pair=prepare_expanded(ctx.dataset,f'{at}_{side}',parent=main,wick=True) if main else None
    if not pair:return original_review(ds,at,side,grades,head,stop,True,'candidate',0)
    opts,_=pair;i=int(np.argsort(head['selector'].predict([v['x'] for v in opts]))[0]);winner=opts[i]
    end=min(main[1],at-1);rows=ctx.dataset['bars'][main[0]:end+1];prior=auto_band(rows);half=(prior[1]-prior[0])/2;band=[float(winner['center']-half),float(winner['center']+half)]
    measured=measure(rows,band);bound=TimeAugmentedHead(model,measured['value'],winner['grade_features'])
    g,trace=original_review(ds,at,side,grades,{**head,'grader':bound},stop,True,'candidate',0)
    return g,{**trace,'time_persistence_input':dict(value=measured['value'],maximum_gap=measured['maximum_supported_index_gap'],band=band,
        window=[main[0],end],bars=len(rows),algorithm='three_strong_geometric_group_gap_persistence_v1')}


@contextmanager
def context_scope(bundle,wide=False):
    with (wide_scope(bundle) if wide else parent.context_scope(bundle)):yield


def predict(snapshot,bundle,model,wide=False):
    if bundle.variant!=current.VERSION:raise ValueError('Expected accepted V4 research bundle')
    def bound_review(ds,at,side,grades,head,stop,enabled=True,band_mode='candidate',close_tolerance=0):
        if not enabled or band_mode!='candidate' or close_tolerance!=0:raise ValueError('Frozen current policy required')
        return review(ds,at,side,grades,head,stop,model)
    with patch.object(assembly,'review',bound_review):
        if wide:
            with patch.object(parent,'context_scope',wide_scope):r=current.predict(snapshot,bundle)
        else:r=current.predict(snapshot,bundle)
    return {**r,'research_variant':'main_PT61_plus_spacing_trial'+('_wide' if wide else '')}
