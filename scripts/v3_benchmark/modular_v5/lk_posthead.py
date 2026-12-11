"""Separate post-head distribution from the frozen last-pullback facts.

These temporal regions are measurements, not asserted GT shoulder boundaries.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from .lk_saved_candidate import observe as old_observe,pick,FixedGrade,FIELDS
import v5_joint_replay as joint

EXTRA=('posthead_median','posthead_floor','posthead_spread','late_median',
       'late_floor','late_spread','late_directness','posthead_fraction')


def enrich(observed,bars,side):
    if not observed:return None
    start,end=observed['span'];sign=1 if side=='long' else -1
    rows=bars[start:end+1];close=sign*np.asarray([r['Close'] for r in rows]);head=observed['head']-start
    low,high=np.quantile(close,[.1,.9]);unit=float(np.median([r['High']-r['Low'] for r in rows]));width=max(float(high-low),unit,1e-8)
    head_level=float(np.median(close[max(0,head-1):head+2]));post=close[head+1:];late=post[-32:]
    p=np.quantile(post,[.1,.2,.5,.8]);t=np.quantile(late,[.1,.2,.5,.8])
    extra=dict(posthead_median=float((p[2]-head_level)/width),posthead_floor=float((p[0]-head_level)/width),
        posthead_spread=float((p[3]-p[1])/width),late_median=float((t[2]-low)/width),late_floor=float((t[0]-low)/width),
        late_spread=float((t[3]-t[1])/width),late_directness=float(abs(late[-1]-late[0])/max(float(np.abs(np.diff(late)).sum()),unit,1e-8)),
        posthead_fraction=float(len(post)/len(close)))
    assert tuple(observed['facts'])==FIELDS and tuple(extra)==EXTRA
    return {**observed,'facts':{**observed['facts'],**extra},'posthead_context':[observed['head']+1,end],
            'late_context':[end-len(late)+1,end]}


@contextmanager
def candidate_scope(head,kernel):
    original_features=joint.case_features;original_score=joint.score_entry
    def features(ds,at,side,keys):
        result=original_features(ds,at,side,keys)
        result['posthead_LK_observation']=enrich(old_observe(ds,at,side,kernel),ds['bars'][:at+1],side)
        return result
    def score(record,bundle,dl_override=None):
        old=original_score(record,bundle,dl_override);new=pick(head,record['posthead_LK_observation'],old['lk'])
        if new==old['lk']:return old
        updated={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(new)}}
        return original_score(record,updated,dl_override)
    with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):yield
