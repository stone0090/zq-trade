"""Reuse the completed prelaunch LK A/B candidate in the current parent context.

Its facts describe the last measured pullback, not certified whole shoulders.
No fitting or C/S reclassification; preserve the original .65 backoff policy.
Dedicated research process only for scoped legacy feature/score adapters.
"""
from contextlib import contextmanager
from importlib.util import spec_from_file_location,module_from_spec
from unittest.mock import patch
import joblib
from .audit import model_spec_digest, read
from .contracts import Context,digest
from .lk_prelaunch import pick,FixedGrade
from core import teacher_v3_runtime as runtime
from v3_entry_events import measure_entry
import v5_joint_replay as joint

FIELDS=('shoulder_above_head','giveback','relative_duration','recovery','relapse','end_spread')


def load(study,profile):
    folder=study/'V5/模块化研究/LK首次启动前截止';fitted=joblib.load(folder/f'{profile}.joblib')
    assert fitted['spec_sha']==model_spec_digest(folder/'spec.json')
    spec=spec_from_file_location('frozen_lk_current_context',study/'V5/连续性核验/LK同父窗末次回撤/lk.py')
    kernel=module_from_spec(spec);spec.loader.exec_module(kernel)
    return fitted,kernel


def bound_measure(context,kernel):
    if context.parent is None:return None
    rows=context.dataset['bars'];launch=len(rows)-int(measure_entry(rows,context.side)['proposal_bars'])
    parent=[context.parent[0],min(context.parent[1],launch-1)]
    if parent[1]<parent[0]:return None
    result=kernel.measure(rows,context.side,parent,context.at)
    if result:assert tuple(result['facts'])==FIELDS and result['span'][1]<launch
    return result


def observe(ds,at,side,kernel):
    ctx=Context.freeze(ds,at,side);parent=runtime.select_structure(dict(dataset=ctx.dataset,sha256=digest(ctx.dataset)),side)['main']
    return bound_measure(Context.freeze(ds,at,side,parent),kernel)


@contextmanager
def candidate_scope(head,kernel):
    original_features=joint.case_features;original_score=joint.score_entry
    def features(ds,at,side,keys):
        result=original_features(ds,at,side,keys);result['saved_LK_observation']=observe(ds,at,side,kernel);return result
    def score(record,bundle,dl_override=None):
        old=original_score(record,bundle,dl_override);new=pick(head,record['saved_LK_observation'],old['lk'])
        if new==old['lk']:return old
        updated={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(new)}}
        return original_score(record,updated,dl_override)
    with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):yield
