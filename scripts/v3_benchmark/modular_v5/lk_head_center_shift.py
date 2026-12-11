"""One pre-/post-head center comparison in the existing owned LK window.

The old median3 head and all15 facts stay fixed. Regions before and after that
head are temporal observations, not certified complete shoulder boundaries.
"""
import numpy as np
from .contracts import ModuleResult
from .lk_partial import FEATURES as OLD

NAME='post_minus_pre_head_close_median_over_parent_width'
FEATURES=(*OLD,NAME)


def measure(context,observation):
    if context.parent is not None or context.launch is not None or len(context.dataset['bars'])!=context.at+1:
        raise ValueError('Blank, exactly closed market context required')
    if observation is None:return ModuleResult('lk',context.key,'lk_pre_post_head_center_v1','missing_evidence',dict(reason='missing_existing_LK_observation',observation=None),{}).validate(context)
    if tuple(observation['facts'])!=OLD:raise ValueError('Original named partial15 facts required')
    start,end=observation['span'];head=observation['head']
    if not 0<=start<head<end<=context.at:raise ValueError('Existing head and both temporal regions must be observed')
    rows=context.dataset['bars'][start:end+1];sign=1 if context.side=='long' else -1
    close=sign*np.asarray([r['Close'] for r in rows]);i=head-start;low,high=np.quantile(close,[.1,.9]);unit=float(np.median([r['High']-r['Low'] for r in rows]));width=max(float(high-low),unit,1e-8)
    head_level=float(np.median(close[max(0,i-1):i+2]));before=float(np.median(close[:i]));after=float(np.median(close[i+1:]));old_post=(after-head_level)/width
    if not np.isclose(old_post,observation['facts']['posthead_median'],rtol=1e-12,atol=1e-12):raise ValueError('Existing head/window/scale no longer matches original post-head fact')
    value=float((after-before)/width);augmented={**observation,'facts':{**observation['facts'],NAME:value},'observed_fields':[*observation.get('observed_fields',[]),NAME]}
    return ModuleResult('lk',context.key,'lk_pre_post_head_center_v1','measured',
        dict(value=value,observation=augmented,normalized_pre_head_center=(before-head_level)/width,
            normalized_post_head_center=old_post,pre_bars=i,post_bars=len(close)-i-1,width=width,
            scope='One measured center difference only; no new head/parent/launch or shoulder/grade inference.'),
        dict(measurement=[start,end],pre_head=[start,head-1],existing_head=[head,head],post_head=[head+1,end])).validate(context)
