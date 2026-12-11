"""M35 successor contract. M29/M32 contract and saved results remain unchanged."""
from web.services.scan_joint_m29.contract import INTENT as LEGACY_INTENT
VERSION='joint-evidence-m35-events-v1'
INTENT={k:tuple(v) for k,v in LEGACY_INTENT.items()}
for branch in ('key_level_pullback_breakout','key_level_pullback_reaction'):
    old=INTENT[branch];INTENT[branch]=(old[0],'at_least_three_tests_with_reaction',*old[1:])
for branch in ('poc_reliance_breakout','poc_direct_breakout'):
    old=INTENT[branch];INTENT[branch]=(old[0],'key_location_qualification',*old[1:])

def branch_contracts():
    return {'policy_version':VERSION,'legacy_contract':'joint-evidence-m32-time-v1',
            'branches':[{'branch':b,'conditions':list(v),
                         'entry_subtype':{'key_level_breakout':'breakout','key_level_pullback_breakout':'retest_ty','key_level_pullback_reaction':'retest_reaction','poc_reliance_breakout':'poc_lean','poc_direct_breakout':'breakout'}[b],
                         'location_branch':'concentration' if b.startswith('poc_') else 'key_level','common_PT_required':True,
                         'three_key_tests_required':b.startswith('key_level'),
                         'TY_required':b!='key_level_pullback_reaction',
                         'state':'unknown'} for b,v in INTENT.items()],
            'original_audio_verified':False,'automatic_pattern_recognition':False,
            'teacher_qualification':False,'notification_eligible':False}
