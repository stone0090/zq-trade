"""Market-only entry point for the accepted isolated PT research control.

The caller selects a fitted source-disjoint profile for evaluation, or the
development profile for new data. No case IDs, labels, notes or expected clock
are accepted by predict. Production does not import this module.
"""
from dataclasses import dataclass
from pathlib import Path
import joblib
# Establish the historical benchmark module import path without running experiments.
from . import lk_prelaunch
from .pt_grade import PTPriorHead
from .contracts import MARKET_KEYS,digest
from .audit import model_spec_digest, read
from v5_witness_market_replay import infer


@dataclass
class ResearchBundle:
    original: tuple
    stop: dict
    pt: dict
    profile: str
    variant: str


def load(study,profile):
    study=Path(study)
    if profile not in ('development','fold-0','fold-1','fold-2','fold-3'):raise ValueError('Unknown fitted profile')
    trial=study/'V5/连续性核验'
    original=(joblib.load(trial/f'前置修正组合回放/{profile}.joblib'),
              joblib.load(trial/f'DL九十根单路回放/{profile}.joblib'),
              joblib.load(trial/f'整理中断与承接/原始行情分档回放/{profile}.joblib'),
              joblib.load(trial/f'动能实体与回吐/{profile}.joblib')['joint'])
    stop={k:joblib.load(trial/f'释放可评与止步/{profile}-{k}.joblib') for k in ('facts','with_contour')}
    pt=joblib.load(trial/f'父结构独立退离与前置否决/{profile}-折外选价及分级.joblib')
    folder=study/'V5/模块化研究/PT评级去直接启动特征'
    fitted=joblib.load(folder/f'{profile}.joblib')
    assert set(fitted['train_sources'])==set(pt['train_sources'])==set(original[0]['train_clusters'])
    assert fitted['spec_sha']==model_spec_digest(folder/'spec.json')
    updated={**pt,'grader':PTPriorHead(fitted['model'])}
    return ResearchBundle(original,stop,updated,profile,'modular-pt-prior-v1')


def predict(snapshot,bundle):
    if set(snapshot)!= {'dataset','sha256'} or set(snapshot['dataset'])-MARKET_KEYS:
        raise ValueError('Only a frozen market snapshot is accepted')
    if digest(snapshot['dataset'])!=snapshot['sha256']:raise ValueError('Frozen snapshot hash mismatch')
    return infer(snapshot,bundle.original,bundle.stop,bundle.pt)
