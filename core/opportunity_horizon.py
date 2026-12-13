"""Attention windows from observed six-dimensional rules, never entry permission."""

LABELS={'soon':'近日有机会','week':'近1周有机会','fortnight':'近2周有机会','other':'近两周没机会'}
DAYS={'week':1,'fortnight':7,'other':14}
POLICY_VERSION='attention-v4'

def _classify_direction(grades,card=None):
    card=card or {}
    from core.decision import grade_at_least
    from core.platform_evidence import platform_recovery_review
    from core.release_evidence import release_review
    dl=grades.get('dl_grade');pt=grades.get('pt_grade');lk=grades.get('lk_grade');sf=grades.get('sf_grade')
    if dl!='S' or not grade_at_least(pt,'B') or not grade_at_least(lk,'B') or sf not in ('1st','2nd'):
        return 'other','基础结构不足、释放阶段不适合或条件尚未确定'
    if not grade_at_least(pt,'A') or not grade_at_least(lk,'A'):
        return 'fortnight','已有独立结构，关键位或轮廓仍需完善'
    qualification_notes=[]
    if platform_recovery_review(card,pt)['required']:
        qualification_notes.append('平台恢复资格待复核')
    release=release_review(card,sf)
    if release['required'] and release['status']=='rejected':return 'other','释放阶段证据不满足'
    if sf=='2nd' or (release.get('reset_required') and release['status']!='verified'):
        return 'week','等待释放后的调整或新独立结构证据完善'
    if release['required'] and release['status']!='verified':
        qualification_notes.append('释放恢复资格待复核')
    if grade_at_least(grades.get('ty_grade'),'A'):
        reason='基础结构及统一区间较成熟，关注动能启动'
        if qualification_notes:reason+='；'+'、'.join(qualification_notes)+'，未取得交易提醒资格'
        return 'soon',reason
    return 'week','基础结构较好，等待统一区间形成'

ATTENTION_VERSION='directional-attention-v2'

def attention_review(grades,card=None):
    """Review pre-launch attention without assigning a DN or entry permission.

    The main auto card deliberately leaves SF pending until a DN selects a
    direction. That is not evidence that both directional structures failed.
    Measure SF/TY separately against each saved platform on the SAME selected
    DL and frozen input. Qualification guards remain in the entry/alert
    decision; attention never replaces main grades or grants permission.
    """
    card=card or {}
    horizon,reason=_classify_direction(grades,card)
    out={'version':ATTENTION_VERSION,'horizon':horizon,'reason':reason,
         'branches':{},'notification_eligible':False}
    if card.get('analysis_direction')!='unknown' or grades.get('sf_grade')!='待定':return out
    if (card.get('dn_result') or {}).get('pending') is not True:return out
    if grades.get('dl_grade')!='S' or grades.get('lk_grade') not in ('S','A','B'):return out
    import hashlib,json
    from copy import deepcopy
    from dataclasses import fields,asdict
    import pandas as pd
    from core.types import StructureResult,PlatformResult,AnalyzerConfig,GradeScore
    from core.serializer import _serialize
    from core.analyzer.platform import _set_active
    from core.analyzer.release import analyze_release
    from core.analyzer.squeeze import analyze_squeeze
    source=card.get('input_evidence') or {};dataset=source.get('dataset') or {}
    digest=hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    bars=dataset.get('bars') or [];dl=card.get('dl_result') or {}
    start,end,count=(dl.get(k) for k in ('structure_start_idx','structure_end_idx','kline_count'))
    if (not bars or source.get('sha256')!=digest or
        any(type(v) is not int for v in (start,end,count)) or
        not 0<=start<=end<len(bars) or end-start+1!=count or
        [b.get('id') for b in bars]!=list(range(len(bars)))):
        out['issue']='冻结输入或已选DL边界未通过绑定校验';return out
    frame=pd.DataFrame(bars);frame.index=pd.to_datetime(frame.pop('time'))
    if pd.Timestamp(dataset.get('cutoff'))!=frame.index[-1]:
        out['issue']='冻结输入截止不一致';return out
    frame=frame[['Open','High','Low','Close','Volume']]
    config=AnalyzerConfig()
    structure=StructureResult(**{k:v for k,v in dl.items() if k in {f.name for f in fields(StructureResult)}})
    structure.score=GradeScore[dl['score']]
    out.update(input_sha256=digest,cutoff=dataset['cutoff'],
               structure_start_idx=start,structure_end_idx=end,
               config_sha256=hashlib.sha256(json.dumps(asdict(config),sort_keys=True).encode()).hexdigest())
    for side,kind in (('long','resistance'),('short','support')):
        platform=deepcopy(card.get('pt_result') or {})
        if platform.get(kind+'_score') not in ('S','A','B'):continue
        pt=PlatformResult(**platform)
        for key in ('score','resistance_score','support_score'):
            setattr(pt,key,GradeScore[getattr(pt,key)])
        _set_active(pt,kind)
        direction='bullish' if side=='long' else 'bearish'
        sf=analyze_release(frame,structure,config,direction=direction,platform=pt)
        ty=analyze_squeeze(frame,structure,config,platform=pt,direction=direction)
        # A review of an unspecified/other direction cannot certify a
        # conditional branch. Keep its recovery evidence pending as before.
        branch_card={**card,'pt_result':_serialize(pt),'sf_result':_serialize(sf),'release_phase_evidence':{}}
        branch_grades={**grades,'pt_grade':str(pt.score),
                       'sf_grade':'待定' if sf.pending else str(sf.score),
                       'ty_grade':'待定' if ty.pending else str(ty.score),'dn_grade':'待定'}
        h,why=_classify_direction(branch_grades,branch_card)
        # A conditional branch cannot erase a retained reset/rejection.
        from core.release_evidence import release_review
        retained=release_review(card,branch_grades['sf_grade'])
        if retained['status']=='rejected':
            h,why='other','释放阶段证据不满足'
        elif retained['reset_required'] and retained['status']!='verified' and h=='soon':
            h,why='week','等待释放后的新独立结构证据完善'
        out['branches'][side]={'horizon':h,'reason':why,'grades':branch_grades,
                              'sf_result':_serialize(sf),'ty_result':_serialize(ty),
                              'platform_type':kind,'direction_is_conditional':True}
    order={'soon':0,'week':1,'fortnight':2,'other':3}
    if out['branches']:
        side,branch=min(out['branches'].items(),key=lambda x:order[x[1]['horizon']])
        if order[branch['horizon']]<order[horizon]:
            out.update(horizon=branch['horizon'],reason=('向上' if side=='long' else '向下')+'条件关注：'+branch['reason']+'；DN尚未形成，不代表交易方向或入场许可')
    return out

def classify(grades,card=None):
    review=attention_review(grades,card)
    return review['horizon'],review['reason']
