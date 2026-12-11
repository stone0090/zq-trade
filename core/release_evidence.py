"""Release-phase evidence qualification; never infer a shape from grade or drift.

Indices refer to the exact frozen input. 'verified' is a review claim backed by
source/reviewer and input identity; no automatic W/M or release-size detector.
"""
import hashlib
import json

RELEASE_POLICY_VERSION = 'standard-release-evidence-v2'


def release_review(card, sf):
    raw_phase = card.get('release_phase_evidence')
    invalid_phase = bool(raw_phase) and not isinstance(raw_phase, dict)
    phase = raw_phase or {}
    if not isinstance(phase, dict):
        phase = {}
    reset_required = sf == '3rd' or phase.get('reset_required') is True
    invalid_reset = 'reset_required' in phase and type(phase['reset_required']) is not bool
    # A first-level grade cannot discard supplied release/review evidence.
    # Empty legacy cards keep their old grade mapping; no universal 1st veto.
    supplied = any(phase.get(k) for k in ('release','no_release','current_phase_review','adjustment','post_release_structure',
                                        'review_state','human_review','previous_release_data_time'))
    applies = sf == '2nd' or reset_required or supplied or invalid_phase or invalid_reset or (card.get('sf_result') or {}).get('release_evidence_required') is True
    out = {'policy_version': RELEASE_POLICY_VERSION, 'required': applies,
           'status': 'not_required', 'manual_review_required': False,
           'reset_required': reset_required, 'issues': [], 'evidence': phase}
    if not applies:
        return out
    issues = []
    if invalid_phase or invalid_reset:
        issues.append('释放证据或重置标记格式无效，不能用1st覆盖')
    source = card.get('input_evidence') or {}
    dataset = source.get('dataset') or {}
    bars = dataset.get('bars') or []
    digest = hashlib.sha256(json.dumps(dataset, ensure_ascii=False, sort_keys=True,
                                      separators=(',', ':')).encode()).hexdigest()
    bound = bool(bars and source.get('sha256') == digest and phase.get('input_sha256') == digest)
    if not bound:
        issues.append('释放证据未绑定有效的本次冻结K线')
    human = phase.get('human_review') or {}
    if bound and phase.get('review_state') == 'rejected' and human.get('reviewer') and human.get('source_ref'):
        out.update(status='rejected',manual_review_required=False,issues=[],
                   human_review=human)
        return out
    if phase.get('review_state') in ('pending', 'revoked', 'rejected'):
        issues.append('释放人工复核未通过、已撤回或不属于本次冻结输入')
        out.update(status='unverified', manual_review_required=True, issues=issues)
        return out

    def interval(name):
        label = {'release':'释放区间','no_release':'明确无释放的积累区间','adjustment':'释放后的调整结构',
                 'ty_at_adjustment_end':'调整尾部的TY','post_release_structure':'释放后的新独立结构'}[name]
        value = phase.get(name)
        if (not isinstance(value, dict) or value.get('status') != 'verified'
                or not value.get('source_ref') or not value.get('reviewer')):
            issues.append(label + '缺少已核验来源与复核人')
            return None
        start, end = value.get('start_bar'), value.get('end_bar')
        if (type(start) is not int or type(end) is not int
                or not 0 <= start <= end < len(bars)):
            issues.append(label + '边界无效或不在本次冻结K线内')
            return None
        return start, end

    no_release = phase.get('no_release')
    if no_release and sf == '1st' and not reset_required:
        span = interval('no_release')
        dl = card.get('dl_result') or {}
        trigger = (card.get('dn_result') or {}).get('trigger_idx')
        end = dl.get('structure_end_idx')
        if type(trigger) is int and type(end) is int and 0 <= trigger < len(bars):
            end = min(end, trigger - 1)
        if not span or span != (dl.get('structure_start_idx'), end):
            issues.append('无释放声明未覆盖本次已选积累结构')
        if phase.get('release'):
            issues.append('无释放声明与已提供释放区间相互矛盾')
        out.update(status='unverified' if issues else 'verified',
                   manual_review_required=bool(issues), issues=issues)
        return out
    release = interval('release')
    if sf == '1st' and not reset_required:
        # Verifying that a release exists is not approving the present phase.
        qualification = phase.get('current_phase_review') or {}
        if not (isinstance(qualification, dict) and qualification.get('status') == 'verified'
                and qualification.get('phase') == '1st'
                and qualification.get('input_sha256') == digest
                and qualification.get('reviewer') and qualification.get('source_ref')):
            issues.append('仅核验释放区间不等于核验当前1st阶段；缺少当次明确阶段复核')
    if sf == '2nd':
        adjustment = interval('adjustment')
        ty = interval('ty_at_adjustment_end')
        trigger = (card.get('dn_result') or {}).get('trigger_idx')
        observed_ty = card.get('ty_result') or {}
        if release and adjustment and not release[1] < adjustment[0]:
            issues.append('调整必须位于释放结束之后')
        if adjustment and ty and not (adjustment[0] <= ty[0] <= ty[1] == adjustment[1]):
            issues.append('TY未处于已核验调整的尾部')
        if ty and (ty[0], ty[1]) != (observed_ty.get('squeeze_start_idx'), observed_ty.get('squeeze_end_idx')):
            issues.append('复核TY边界与本次算法TY不一致')
        if ty and (type(trigger) is not int or not ty[1] < trigger < len(bars)):
            issues.append('TY与启动K线时序未核验')
    if reset_required:
        episode = phase.get('reset_episode_id')
        release_claim = phase.get('release') or {}
        if not episode or release_claim.get('episode_id') != episode:
            issues.append('释放复核未对应此前待重置的事件')
        structure = interval('post_release_structure')
        if release and structure:
            if not release[1] < structure[0]:
                issues.append('新独立结构含释放结束前的K线')
            trigger = (card.get('dn_result') or {}).get('trigger_idx')
            accumulation_end = min(structure[1], trigger - 1) if type(trigger) is int and 0 <= trigger < len(bars) else structure[1]
            if accumulation_end - structure[0] + 1 < 90:
                issues.append('释放后的新独立结构不足90根K线')
            dl = card.get('dl_result') or {}
            if structure != (dl.get('structure_start_idx'), dl.get('structure_end_idx')):
                issues.append('复核的新结构边界与本次DL不一致')
        # A remembered third-level observation must refer to the same episode.
        remembered = phase.get('previous_release_data_time')
        if remembered and release:
            from datetime import datetime
            try:
                if datetime.fromisoformat(str(bars[release[1]]['time'])) > datetime.fromisoformat(remembered):
                    issues.append('重置证据不能用更晚的释放替代此前待复核事件')
            except (ValueError, TypeError, KeyError):
                issues.append('此前释放时间无法核验')
    out.update(status='unverified' if issues else 'verified',
               manual_review_required=bool(issues) or sf in ('2nd', '3rd'), issues=issues)
    return out


def release_position_override(card, sf):
    review = release_review(card, sf)
    if review['status'] == 'rejected':
        return ('不做', '人工复核确认释放阶段条件不满足'), review
    if sf == '3rd':
        return ('不做', 'SF=3rd，等待释放后的全新独立结构；重置边界需人工复核'), review
    if review['required'] and review['status'] != 'verified':
        return ('等待', '释放阶段证据待人工复核：' + '；'.join(review['issues'])), review
    if sf == '2nd':
        # Course positive cases confirm shape/entry, not an automatic risk amount.
        return ('等待', 'SF=2nd调整与TY尾部证据已核验，入场及仓位仍需人工复核'), review
    return None, review
