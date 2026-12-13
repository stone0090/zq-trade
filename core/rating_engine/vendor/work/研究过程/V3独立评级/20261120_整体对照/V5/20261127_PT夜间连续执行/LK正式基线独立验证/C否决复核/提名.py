"""Review a C when independent template lines jointly support the same B contour."""


def nominate(previous, caption):
    if previous['grades']['dl']!='S' or previous['grades']['lk']!='C':
        return None
    stage=caption['stages'][-1]['trace']
    if stage['sha']!=previous['entry_sha'] or stage['arms']['both']!='B':
        return None
    observation=caption['observed']
    if not observation:
        return None
    facts=observation['facts']
    heads=stage['picks'][-1]
    # A pre-veto B can be reinstated with unanimous independent contour
    # evidence when the local pivot is unobserved.
    if (heads['raw']==heads['chosen']=='B' and not facts['local_pullback_present']
            and stage['pairs'] and all(p['shape']==p['facts']=='B' for p in stage['pairs'])):
        return 'B'
    # For a primary C, require an actually observed pullback and a tail
    # concentrated above the prior lower distribution rather than widening.
    if (heads['raw']==heads['chosen']=='C' and facts['local_pullback_present']
            and facts['late_floor']>0 and facts['late_spread']<facts['posthead_spread']):
        return 'B'
    return None
