"""Frozen, source-specific FX research branches; selected at lot creation only.

ASR and teaching frames establish research provenance, not full audio verification
or independent trade/GT evidence. No generalisation from style to any market.
"""
from copy import deepcopy

TRANSCRIPT_SHA256='701e15717a2fbc3db0472e1ddf5c2b130a40edc94ae0d9376a1a177536680c4d'
BRANCHES={
    'fx_swing3_ht2_long':{'direction':'long','evidence_id':'HT2-02/HT2-04',
        'transcript_ranges':[[139.9,176.9],[348.9,457.9]],
        'frame_seconds':145.46,'frame_sha256':'eba6b68afe04f81181e6342c3fbe1fae590e6be53a2fc262c10331a3f28a958d'},
    'fx_swing3_ht2_short':{'direction':'short','evidence_id':'HT2-15',
        'transcript_ranges':[[1685.9,1713.9]],
        'frame_seconds':1745.21,'frame_sha256':'08bb2474b2c76b6c064b45913866e6f86c344965e165e73d0f2d0c8f66de74c9'},
}


def frozen_fx_branch(choice,market,direction,style):
    if not choice or choice=='unspecified':return None
    if choice not in BRANCHES:raise ValueError('TTP分支来源选择无效')
    source=BRANCHES[choice]
    if market!='fx' or style!='swing5' or direction!=source['direction']:
        raise ValueError('FX 3R分支须与外汇、预选波段风格及方向一致，不能外推其他市场')
    return {'choice':choice,'policy_version':'fx-swing3-ht2-manual-v1','market':'fx',
            'style':'swing5','management_gate':3,'fixed_target_r':5,
            'source_course':'加餐-持仓训练2：一气呵成','transcript_sha256':TRANSCRIPT_SHA256,
            'teacher_audio_verified':False,'evidence_status':'ASR及双向课堂帧；原声/精确等号/实际执行待核',
            'research_only':True,**deepcopy(source)}


def fx_branch_matches(lot):
    branch=lot.get('ttp_branch')
    if not isinstance(branch,dict):return False
    try:return branch==frozen_fx_branch(branch.get('choice'),lot['market'],lot['direction'],lot['style'])
    except ValueError:return False
