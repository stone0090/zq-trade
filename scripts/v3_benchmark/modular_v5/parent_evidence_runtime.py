"""Research-only shared parent preference; complete response traces permit reuse."""
from copy import deepcopy
from .contracts import Context,digest
from .parent_market_pool import ParentMarketPool
from .parent_path_preference import rank_rows
from .parent_shared_runtime import SharedParents,saved_form,point as original_point,predict as original_predict
from .parent_pt_reactions import select as accepted_select
from core.teacher_v3_structure import select_structure as raw_select


def guarded_choice(accepted,proposed):
    if accepted['main'] is None:return accepted,'missing_original_parent_domain'
    if proposed is None:return accepted,'missing_candidate_pool'
    rear=accepted.get('rear')
    if rear is not None and not proposed[0]<rear[0]<=rear[1]<=proposed[1]:return accepted,'original_rear_not_contained'
    return {**accepted,'main':list(proposed)},'ranked_parent' if list(proposed)!=list(accepted['main']) else 'same_parent'


class EvidenceParents(SharedParents):
    def __init__(self,selector,model=None,arm='disabled_original',pool=None,base_cache=None):
        super().__init__(selector,mode='accepted');self.model,self.arm=model,arm;self.pool=pool if pool is not None else ParentMarketPool();self.base_cache=base_cache if base_cache is not None else {};self.decisions={};self.contexts={}
    def select(self,frozen,side):
        ctx=Context.freeze(frozen['dataset'],len(frozen['dataset']['bars'])-1,side)
        if digest(ctx.dataset)!=frozen['sha256']:raise ValueError('Exact closed parent input SHA required')
        key=frozen['sha256'],side
        if key not in self.cache:
            base_key=(key[0],side,id(self.selector))
            if base_key not in self.base_cache:
                raw=raw_select(frozen,side);accepted,trace=accepted_select(frozen,side,raw,self.selector);self.base_cache[base_key]=deepcopy((raw,accepted,trace))
            raw,accepted,trace=deepcopy(self.base_cache[base_key]);ranking=None
            if self.model is None:chosen,reason=accepted,'disabled_original_control'
            elif accepted['main'] is None:chosen,reason=accepted,'missing_original_parent_domain'
            else:
                observed=self.pool.produce(ctx)
                if observed.status=='measured':
                    rows=[(r['span'],r['features22']) for r in observed.facts['candidates']];ranking=rank_rows(rows,self.model);chosen,reason=guarded_choice(accepted,ranking['chosen'])
                else:chosen,reason=accepted,'missing_candidate_pool'
            if chosen.get('rear')!=raw.get('rear'):raise ValueError('Original rear changed')
            self.cache[key]=deepcopy(chosen);self.contexts[key]=ctx;self.decisions[key]=dict(input_sha=key[0],side=side,at=ctx.at,raw_main=raw['main'],accepted_main=accepted['main'],chosen_main=chosen['main'],rear=chosen.get('rear'),reason=reason,ranking=ranking,scope='Ranked whole-parent hypothesis, not independent-structure proof')
        answer=deepcopy(self.cache[key]);self.calls.append(dict(input_sha=key[0],side=side,at=ctx.at,answer_sha=digest(saved_form(answer)),main=answer['main'],rear=answer.get('rear')));return answer


def point(dataset,at,side,bundle,shared):
    r,f=original_point(dataset,at,side,bundle,shared);r['parent_policy']=shared.arm;r['parent_decision']=shared.decisions[r['input_sha'],side];return r,f


def predict(snapshot,bundle,shared):
    r=original_predict(snapshot,bundle,shared)
    return {**r,'source_research_variant':r.get('research_variant'),'research_variant':'modular-parent-evidence-trial-'+shared.arm,'parent_policy':shared.arm}


def trace_prefixes(dataset,shared):
    """Record all responses; retain rare nonstandard input snapshots explicitly."""
    calls=deepcopy(shared.calls);extra={}
    for c in calls:
        prefix=Context.freeze(dataset,c['at'],c['side'])
        if digest(prefix.dataset)!=c['input_sha']:
            extra[c['input_sha']]=shared.contexts[c['input_sha'],c['side']].dataset
    return dict(calls=calls,extra_datasets=extra,scope='Complete chronological parent-response trace of this actual execution')


def same_responses(dataset,trace,shared):
    """Same adaptive-query responses imply identical deterministic downstream flow.

No grades or GT labels are compared to authorize reuse. A changed response
requires a real full execution; caller discards probe calls before that run.
"""
    for c in trace['calls']:
        ds=trace['extra_datasets'].get(c['input_sha'])
        if ds is None:ds=Context.freeze(dataset,c['at'],c['side']).dataset
        if digest(ds)!=c['input_sha']:raise ValueError('Retained trace input prefix no longer matches')
        answer=shared.select(dict(dataset=ds,sha256=c['input_sha']),c['side'])
        if digest(saved_form(answer))!=c['answer_sha']:return False
    return True
