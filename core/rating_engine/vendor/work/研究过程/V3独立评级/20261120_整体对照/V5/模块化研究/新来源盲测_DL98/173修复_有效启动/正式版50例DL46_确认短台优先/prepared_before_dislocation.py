"""Retain the last prepared shelf when a disjoint move led to a failed continuation."""
from statistics import median

from impulse_terminal import detect


def choose(bars, choices, incumbent):
    t, post_side = incumbent
    end = len(bars)-1
    if t>=end or t<99:
        return incumbent, {}
    s = 1 if post_side=='long' else -1
    h,l = ('High','Low') if s==1 else ('Low','High')
    c = [s*b['Close'] for b in bars]
    if c[end]>=s*bars[t]['Open']:
        return incumbent,{}
    old_side = 'short' if post_side=='long' else 'long'
    candidates = set(choices)
    qualified=[]
    for g in range(max(97,t-18),t):
        a = g-1
        if (a,old_side) not in candidates or s*bars[g][l]<=s*bars[a][h]:
            continue
        gap = detect(bars[:g+2],g,post_side)
        if not gap or c[t]<=c[g]:
            continue
        unit = median(b['High']-b['Low'] for b in bars[g-32:g])
        close_shelf=c[g-12:g]
        if unit<=0 or max(close_shelf)-min(close_shelf)>2*unit:
            continue
        if median(c[g-44:g-12])-median(close_shelf)<2*unit:
            continue
        if c[end]<=max(close_shelf):
            continue
        qualified.append((a,g,gap,float(max(close_shelf)-min(close_shelf))))
    if len(qualified)!=1:
        return incumbent,{}
    a,g,gap,width=qualified[0]
    return (a,old_side),dict(gap_at=g,shelf_close_span=width,release=gap.impulse)
