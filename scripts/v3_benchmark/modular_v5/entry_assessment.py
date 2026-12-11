"""Assess six compatibility heads at a supplied closed clock, not a locator.

No labels, expected parent or expected launch are accepted. Expose raw heads,
actual prerequisite assembly and post-review grades separately. The heads still
share historical features; this interface does not claim independent semantic
redesign or automatic clock selection.
"""
import numpy as np
from .contracts import digest
from .facts import plain
from . import research_runtime_v4 as current
from .research_runtime_v3 import context_scope
from .pt_retained_witness import review
from core import teacher_v3_runtime as runtime
import v5_joint_replay as joint
from v3_entry_events import gated
from v5_ninetieth_bar import at_boundary
from v5_momentum_bodies import price_facts,decide
from v5_adverse_gap_evidence import unresolved_gap
from v5_release_stop_replay import observations


def validate(context):
    if context.parent is not None or context.launch is not None:
        raise ValueError('Expected parent/launch cannot enter market-derived assessment')
    if len(context.dataset['bars'])!=context.at+1 or context.dataset['cutoff']!=context.dataset['bars'][-1]['time']:
        raise ValueError('Assessment must contain exactly its closed market prefix')


def before_pt(context,bundle):
    """Unscoped internal compatibility stage, for old-control equivalence audits."""
    validate(context);ds=context.dataset;at=context.at;side=context.side;rows=ds['bars']
    base,guard,stages,momentum=bundle.original
    f=joint.case_features(ds,at,side,base['features']);v=np.asarray(f['vector'],dtype=np.float32)
    raw={d:str(head.predict([v])[0]) for d,head in base['grades'].items()}
    raw['ty']=str(base['ty'].predict([f['ty']['facts']])[0])
    g=joint.score_entry(f,base);assembly=dict(g)
    x=at_boundary(rows,side) if g['dl']=='S' else None
    probability=float(guard.predict_proba([x])[0,1]) if x is not None else None
    if probability is not None and probability>=.75:g=gated({**g,'dl':'C'})
    physical=price_facts(rows,side);g={**g,'dn':decide(g['dn'],physical,momentum,'joint')}
    stopped=False;gap=None;probs={}
    if g['sf'] in ('1st','2nd') and 'B' in (g['pt'],g['lk']):
        gap=unresolved_gap(rows,side)
        if gap:
            features=observations(rows,side)
            probs={k:float(head.predict_proba([features[k]])[0,1]) for k,head in bundle.stop.items()}
            if min(probs.values())<.5:
                g={**g,**dict.fromkeys(('sf','ty','dn'),'不适用')};stopped=True
    assert f['sha']==digest(ds)
    return dict(input_sha=f['sha'],at=at,side=side,raw_heads=raw,initial_assembly=assembly,pre_pt=g,
                measurements=dict(ty=f['ty'],momentum=physical,dl_boundary_probability=probability,
                                  release_stopped=stopped,adverse_gap=gap,release_probabilities=probs))


def assess(context,bundle):
    validate(context)
    if bundle.variant!=current.VERSION:raise ValueError('Expected frozen current research recipe')
    with context_scope(bundle):
        result=before_pt(context,bundle)
        grades,trace=review(context.dataset,context.at,context.side,result['pre_pt'],bundle.pt,bundle.stop,
                            enabled=True,band_mode='candidate',close_tolerance=0)
        structure=runtime.select_structure(dict(dataset=context.dataset,sha256=result['input_sha']),context.side)
    return plain({**result,'grades':grades,'pt_review':trace,'parent':structure['main'],'rear':structure['rear'],
        'recipe':bundle.variant,'mode':'supplied_closed_clock_market_derived_context',
        'scope':'Raw compatibility heads and actual gates; no automatic locator or final-cutoff opportunity score.'})
