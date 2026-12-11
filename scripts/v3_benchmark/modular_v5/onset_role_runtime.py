"""Market-only first-initiation role policy with the actual PT module in use."""
from dataclasses import replace
import numpy as np
from .contracts import Context
from .onset_role_clock import candidate,front_watch
from .clock_gate import event_views
from .locator_relative import MarketClock
from .research_runtime_v3 import context_scope
from . import research_runtime_v4 as current
from .entry_assessment import before_pt
from .pt_retained_witness import review as original_review
from .pt_main_time_runtime import review as time_review,predict as time_predict


def choose(snapshot,bundle,retrieval_model,time_model=None):
    if bundle.variant!=current.VERSION:raise ValueError('Expected accepted research bundle')
    from .research_runtime_v2 import validate,VERSION
    validate(snapshot,replace(bundle,variant=VERSION))
    coords,views=event_views(snapshot['dataset']);X=views['old'];old_index=int(np.argmax(bundle.original[0]['locator'].predict_proba(X)[:,1]));retrieval_index=int(np.argmax(retrieval_model.predict_proba(views['retrieval'])[:,1]))
    index,trace=candidate(snapshot['dataset'],coords,old_index,retrieval_index)
    if index!=old_index:
        at,side=coords[index][:2];ctx=Context.freeze(snapshot['dataset'],at,side)
        with context_scope(bundle):
            before=before_pt(ctx,bundle)
            if time_model is None:g,pt=original_review(ctx.dataset,at,side,before['pre_pt'],bundle.pt,bundle.stop,True,'candidate',0)
            else:g,pt=time_review(ctx.dataset,at,side,before['pre_pt'],bundle.pt,bundle.stop,time_model)
        trace.update(front_grades=g,front_input_sha=before['input_sha'],front_watch=front_watch(g))
        if not front_watch(g):index=old_index;trace.update(status='keep_original',reason='first_launch_not_B_quality_watch_context')
        else:trace['status']='choose_first_initiation_for_B_quality_watch_context'
    trace['chosen']=list(coords[index][:2])
    return coords,X,index,trace


def predict(snapshot,bundle,retrieval_model,time_model=None):
    coords,X,index,trace=choose(snapshot,bundle,retrieval_model,time_model)
    p=np.column_stack((np.ones(len(X)),np.zeros(len(X))));p[index]=[0.,1.]
    base={**bundle.original[0],'locator':MarketClock(X,p)};wrapped=replace(bundle,original=(base,*bundle.original[1:]))
    result=current.predict(snapshot,wrapped) if time_model is None else time_predict(snapshot,wrapped,time_model)
    assert (result['bar'],result['direction'])==tuple(trace['chosen'])
    if trace['status']=='choose_first_initiation_for_B_quality_watch_context':assert result['grades']==trace['front_grades']
    return {**result,'clock_role':trace,'research_variant':'retrieved_first_initiation_role_trial'+('_PTtime' if time_model is not None else '')}
