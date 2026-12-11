"""One process-local parent producer for complete recipe14 assessment.

Only research context factories are rebound. Runtime.select_structure is
scoped and restored on all exits; actual DL/PT/LK callers share this binding.
Independent diagnostic producers that bypass it are not silently repurposed.
"""
from contextlib import contextmanager
from unittest.mock import patch
import json
from . import research_runtime_v3 as parent,entry_assessment
from . import research_runtime_v14 as current
from .clock_cohort_coverage import clock_layers
from .contracts import Context,digest
from .facts import plain
from .parent_pt_reactions import select as accepted_select
from core.teacher_v3_structure import select_structure as raw_select
from core import teacher_v3_runtime as runtime
from .ty_classifier import point as supplied_point,TYHead


def saved_form(value):
    return json.loads(json.dumps(plain(value),allow_nan=False))


class SharedParents:
    def __init__(self,selector,decisions=None,mode='accepted'):
        if mode not in ('accepted','body','no_body'):raise ValueError('Named parent policy required')
        self.selector,self.decisions,self.mode=selector,decisions,mode
        self.cache={};self.calls=[];self.depth=0

    def select(self,frozen,side):
        context=Context.freeze(frozen['dataset'],len(frozen['dataset']['bars'])-1,side)
        if digest(context.dataset)!=frozen['sha256']:raise ValueError('Exact frozen market identity required')
        key=frozen['sha256'],side
        if key not in self.cache:
            raw=raw_select(frozen,side);accepted,trace=accepted_select(frozen,side,raw,self.selector)
            if self.mode=='accepted':chosen=accepted
            else:
                decision=self.decisions[key]
                if saved_form(decision['raw'])!=saved_form(raw) or saved_form(decision['accepted'])!=saved_form(accepted):raise ValueError('Frozen parent decision no longer matches current producer')
                chosen={**accepted,'main':decision[self.mode]['structure']['main']}
                if saved_form(chosen)!=saved_form(decision[self.mode]['structure']):raise ValueError('Policy changed fields beyond the parent range')
            if chosen.get('rear')!=raw.get('rear'):raise ValueError('Original rear must remain unchanged')
            self.cache[key]=chosen
        self.calls.append(dict(input_sha=key[0],side=side,main=self.cache[key]['main'],rear=self.cache[key].get('rear')))
        return self.cache[key]

    @contextmanager
    def context_scope(self,bundle):
        if bundle.pt['selector'] is not self.selector:raise ValueError('Version-pinned selector identity required')
        with parent._scope_lock:
            self.depth+=1
            try:
                if self.depth==1:
                    with patch.object(runtime,'select_structure',self.select):yield
                else:yield
            finally:self.depth-=1

    @contextmanager
    def bindings(self):
        with patch.object(parent,'context_scope',self.context_scope),patch.object(entry_assessment,'context_scope',self.context_scope):yield


def point(dataset,at,side,bundle,shared):
    b4=clock_layers(bundle.previous.previous)[-1]
    if b4.pt['selector'] is not shared.selector:raise ValueError('Parent and grading selector mismatch')
    with shared.bindings():
        result,facts=supplied_point(dataset,at,side,bundle.previous.previous,TYHead(bundle.TY_model,'prior11'))
    result.update(lk_AB15_observation=facts['LK_AB15_observation'],
        lk_AB15_evidence=facts['LK_AB15_evidence'],lk_C_evidence=facts['LK_C_evidence'],
        parent_policy=shared.mode)
    return result,facts


def predict(snapshot,bundle,shared):
    with shared.bindings():return current.predict(snapshot,bundle)
