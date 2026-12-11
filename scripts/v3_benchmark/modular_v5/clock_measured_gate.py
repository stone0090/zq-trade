"""Use the augmented clock only when its proposed price fact is observed.

This is module applicability, not a grade or case-specific switch. The frozen
old locator remains available when the added geometric price object is absent.
"""
import numpy as np
from .contracts import MARKET_KEYS,digest
from .clock_reaction_price_tie import enrich
from .clock_reaction_price_tie_benchmark import install_clock
from .research_runtime_v9 import predict as previous_predict
from v3_event_locator import proposals


def choose(old_prob,new_prob,extra):
    old=np.asarray(old_prob,dtype=float);new=np.asarray(new_prob,dtype=float);values=np.asarray(extra,dtype=float)
    if old.ndim!=2 or old.shape[1]!=2 or new.shape!=old.shape or values.shape!=(len(old),) or len(old)==0:raise ValueError('Aligned two-class probabilities and one fact required')
    if not np.isfinite(old).all() or not np.isfinite(new).all() or np.isinf(values).any():raise ValueError('Finite model probabilities; only native missing fact permitted')
    legacy=int(old[:,1].argmax());proposed=int(new[:,1].argmax());observed=bool(np.isfinite(values[proposed]));selected=proposed if observed else legacy
    return dict(index=selected,legacy_index=legacy,proposed_index=proposed,apply_augmented=observed,
        proposed_fact=float(values[proposed]) if observed else None,reason='new_price_object_observed' if observed else 'new_price_object_missing_keep_original_clock')


def predict(snapshot,bundle,head):
    if set(snapshot)!={'dataset','sha256'} or set(snapshot['dataset'])-MARKET_KEYS:raise ValueError('Only frozen market input accepted')
    if digest(snapshot['dataset'])!=snapshot['sha256']:raise ValueError('Frozen snapshot SHA mismatch')
    coords,X=proposals(snapshot['dataset']);Z=enrich(snapshot['dataset'],coords,X);base=bundle.previous.previous.previous.previous
    old=base.original[0]['locator'].predict_proba(X);new=head.predict_proba(Z);gate=choose(old,new,Z[:,-1]);prob=new if gate['apply_augmented'] else old
    result=previous_predict(snapshot,install_clock(bundle,X,prob));assert [result['bar'],result['direction']]==list(coords[gate['index']][:2])
    return {**result,'clock_evidence_gate':{**gate,'legacy_clock':list(coords[gate['legacy_index']][:2]),'proposed_clock':list(coords[gate['proposed_index']][:2]),'selected_clock':list(coords[gate['index']][:2])}}
