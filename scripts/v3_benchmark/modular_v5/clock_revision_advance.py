"""Qualify a revised clock using the inherited nonterminal proposal criterion.

The old retrieval pool deliberately admits both final-candle directions even
without signed progress. A cohort-expanded model cannot override its former
result solely through that exception. This protects a locator revision; it
does not judge trade eligibility or forbid the old final observation clock.
"""
import numpy as np
from .contracts import MARKET_KEYS,digest
from .clock_cohort_coverage import clock_layers,install_clocks
from .clock_measured_gate import choose
from .clock_reaction_price_tie import enrich
from .research_runtime_v12 import predict as previous_predict
from v3_event_locator import proposals


def qualify(original,revised,X):
    X=np.asarray(X,dtype=float);i=revised['index']
    if X.ndim!=2 or X.shape[1]!=16 or not 0<=i<len(X):raise ValueError('Aligned frozen16 clock facts required')
    exception=bool(X[i,1]) and bool(X[i,3]<.15)
    return dict(index=original['index'] if exception else i,apply_revision=not exception,reason='final_exception_without_proposal_advance_keep_original' if exception else 'revised_candidate_has_original_proposal_advance',proposal_lead=float(X[i,3]),final_exception=exception,threshold=.15)


def predict(snapshot,bundle,head16=None,head17=None):
    if set(snapshot)!={'dataset','sha256'} or set(snapshot['dataset'])-MARKET_KEYS or digest(snapshot['dataset'])!=snapshot['sha256']:raise ValueError('Frozen market-only snapshot required')
    coords,X=proposals(snapshot['dataset']);Z=enrich(snapshot['dataset'],coords,X);_,old10,*_,old4=clock_layers(bundle);changed=install_clocks(bundle,head16,head17);_,new10,*_,new4=clock_layers(changed)
    old=choose(old4.original[0]['locator'].predict_proba(X),old10.clock_head.predict_proba(Z),Z[:,-1]);new=choose(new4.original[0]['locator'].predict_proba(X),new10.clock_head.predict_proba(Z),Z[:,-1]);decision=qualify(old,new,X);selected=changed if decision['apply_revision'] else bundle;result=previous_predict(snapshot,selected);assert [result['bar'],result['direction']]==list(coords[decision['index']][:2])
    return {**result,'clock_revision_qualification':{**decision,'original_clock':list(coords[old['index']][:2]),'revised_clock':list(coords[new['index']][:2]),'selected_clock':list(coords[decision['index']][:2])}}
