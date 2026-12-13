"""Grade the market's DN observation without changing any upstream decision."""
from statistics import median

from scripts.v3_benchmark.modular_v5.contracts import Context, digest
from scripts.v3_benchmark.modular_v5.dn import measure


def location(r):
    return r['bar'], r['direction'], r['entry_sha']


def grade_with_evidence(ctx, span, launch, band, old):
    if span is None or launch is None or not 0 <= span[0] <= span[1] < launch <= ctx.at:
        return {}
    grades = {}
    bars = ctx.dataset['bars']
    f = measure(ctx,span,launch,band).facts
    sign = 1 if ctx.side=='long' else -1
    typical = median(row['High']-row['Low'] for row in bars[max(0,launch-32):launch])
    if typical <= 0:
        return grades

    # A weak push may not reset the three-bar confirmation window.
    if not f['within_three']:
        if old in ('S','A','B') and max(f['bodies'][:3]) < typical:
            grades['weak_beyond_three']='C'
        return grades

    # Close must clear the selected key band by the third bar.
    if (old in ('S','A','B') and f['confirmation_length']==3 and band
            and sign*bars[launch-1]['Close'] <= sign*(band[1] if sign==1 else band[0])
            and not f['closed_beyond_band']):
        grades['third_close_in_band']='C'

    favorable_gap = sum(max(g,0) for g in f['gaps'])
    # Count actual open-close motion separately. A gap-dominated breakout
    # that gives back most of its actual push cannot receive A or S.
    if (old in ('S','A') and f['confirmation_length']==1 and f['body_sum']>0
            and favorable_gap > f['body_sum']
            and f['end_retrace'] * 2 >= f['body_sum']):
        grades['gap_and_giveback']='B'

    # When adding a second modest candle, retain A only if the move has
    # actually held more past the band than it has given back.
    if (old in ('S','A') and f['confirmation_length']==2 and band
            and f['closed_beyond_band'] and max(f['bodies']) < 1.5*typical
            and f['margin']*f['ty_range'] < f['end_retrace']):
        grades['soft_two_bar_clearance']='B'

    # Relative contrast to narrow TY is only one sufficient-strength test.
    # Require an independently standout bar for the highest grade.
    if old=='S' and f['confirmation_length']==1 and 0 < f['body_sum'] < 3*typical:
        grades['ordinary_single_body']='A'

    # Two independent positive bodies can rank S when one is standout and
    # the finished move retains more beyond the band than it gives back.
    if (old=='A' and f['confirmation_length']==2 and band and f['closed_beyond_band']
            and min(f['bodies']) >= typical and max(f['bodies']) >= 3*typical
            and f['margin']*f['ty_range'] > f['end_retrace']
            and f['body_sum'] > favorable_gap):
        grades['strong_completed_pair']='S'
    return grades


ORDER = ('weak_beyond_three','third_close_in_band','gap_and_giveback',
         'soft_two_bar_clearance','ordinary_single_body','strong_completed_pair')


def screen(market, prediction, ty, band):
    current = prediction['grades']
    if (location(prediction) != location(ty) or ty['ty'] not in ('S','A','B')
            or current['dn'] not in ('S','A','B')):
        return {}
    at, side, sha = location(prediction)
    ctx = Context.freeze(market,at,side)
    if digest(ctx.dataset) != sha:
        raise ValueError('Mismatched immutable price prefix')
    return grade_with_evidence(ctx,ty['span'],ty['launch'],band,current['dn'])


def apply(market, prediction, ty, band, enabled=ORDER):
    possible=screen(market,prediction,ty,band)
    for name in enabled:
        if name in possible:
            return possible[name], name
    return prediction['grades']['dn'], None
