"""Find a prior body launch when the primary gap cannot reach SF."""
from statistics import median


def choose(bars, main, band):
    a, side, grades = (main[k] for k in ('bar','direction','grades'))
    if grades['dl']!='S' or grades['sf']!='不适用' or grades['pt']!='C' or a<34:
        return None
    s = 1 if side=='long' else -1
    high, low = ('High','Low') if s==1 else ('Low','High')
    # The primary bar must gap completely beyond the immediately prior range.
    if s*bars[a][low] <= s*bars[a-1][high]:
        return None
    for j in range(a-1,max(31,a-100),-1):
        before, bar = bars[j-1], bars[j]
        old_edge = s*before[high]
        opened, closed = s*bar['Open'], s*bar['Close']
        normal = median(b['High']-b['Low'] for b in bars[j-32:j])
        # An opening beyond the edge may still trade back into the old
        # range. The intrabar return distinguishes this from a full gap.
        if not (normal > 0 and s*bar[low]<=old_edge<closed and closed-opened>=normal):
            continue
        if min(s*b['Close'] for b in bars[j:a]) >= opened:
            return j
    return None
