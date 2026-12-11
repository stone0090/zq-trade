"""Version-pinned market-only research: retained PT groups and direct A/B review.

Uses frozen fitted heads and unchanged upstream automatic clock selection.
Candidate preparation is passed explicitly; inference mutates no shared globals.
"""
from dataclasses import replace
from .research_runtime import load as load_v1
from .contracts import MARKET_KEYS,digest
from .pt_pool import prepare_expanded
from .pt_policy import review
from v5_gap_market_replay import predict as predict_before_pt
from evaluate_v3_frozen import analyze,classify,LABELS

VERSION='modular-pt-pool-direct-v2'


def load(study,profile):
    return replace(load_v1(study,profile),variant=VERSION)


def validate(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned research bundle')
    if set(snapshot)!={'dataset','sha256'} or set(snapshot['dataset'])-MARKET_KEYS:
        raise ValueError('Only a frozen market snapshot is accepted')
    if digest(snapshot['dataset'])!=snapshot['sha256']:raise ValueError('Frozen snapshot hash mismatch')


def finish(snapshot,old,bundle):
    """Finish an actual cached upstream receipt; used to avoid repeating replay."""
    validate(snapshot,bundle)
    if old['source_sha']!=snapshot['sha256']:raise ValueError('Upstream receipt belongs to another snapshot')
    at=old['bar'];side=old['direction'];prefix={**snapshot['dataset'],'bars':snapshot['dataset']['bars'][:at+1]}
    prefix['cutoff']=prefix['bars'][-1]['time']
    if digest(prefix)!=old['entry_sha']:raise ValueError('Upstream entry prefix hash mismatch')
    updated,trace=review(snapshot['dataset'],at,side,old['grades'],bundle.pt,bundle.stop,.5,
                         candidate_prepare=prepare_expanded)
    horizon=old['research_horizon']
    if old['grades']['sf']!=updated['sf'] and (old['recovered'] or old['horizon_source']=='located_event_to_close'):
        at_close=analyze(snapshot,'auto');horizon=LABELS[classify(at_close['grades'],at_close.get('components'))[0]]
    if updated['pt']=='B' and old['grades']['pt']!='B' and horizon==LABELS['week']:horizon=LABELS['fortnight']
    return {**old,'grades':updated,'research_horizon':horizon,'pt_review':trace,'research_variant':VERSION}


def predict(snapshot,bundle):
    validate(snapshot,bundle)
    old=predict_before_pt(snapshot,bundle.original,bundle.stop)
    return finish(snapshot,old,bundle)
