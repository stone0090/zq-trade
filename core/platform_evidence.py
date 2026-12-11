"""Qualification of the active platform's legacy penetration recovery.

Counts and grades remain observations, not verified independent test events.
There is deliberately no user-supplied ``verified`` bypass in this policy.
"""
PLATFORM_POLICY_VERSION = 'standard-platform-recovery-pending-v1'
PLATFORM_PENDING_REASON = '平台实体穿越后的恢复规则及独立测试事件未核验，待人工复核'


def platform_recovery_review(card, pt_grade):
    pt = card.get('pt_result') or {}
    side = pt.get('platform_type')
    body = pt.get(f'{side}_body_penetrations') if side in ('resistance', 'support') else None
    tests = pt.get(f'{side}_post_pen_tests') if side in ('resistance', 'support') else None
    # This guard targets the existing recovery branch, not untouched standard charts.
    required = (pt_grade in ('S', 'A', 'B') and isinstance(body, (int, float))
                and body > 0 and isinstance(tests, (int, float)) and tests > 0)
    source = card.get('input_evidence') or {}
    return {'policy_version': PLATFORM_POLICY_VERSION, 'required': required,
            'status': 'pending' if required else 'not_required',
            'manual_review_required': required, 'active_side': side,
            'body_penetrations': body, 'legacy_post_pen_tests': tests,
            'input_sha256': source.get('sha256'),
            'independent_events_status': 'unverified' if required else 'not_applicable',
            'recovery_rule_status': 'unverified' if required else 'not_applicable',
            'issues': [PLATFORM_PENDING_REASON] if required else []}
