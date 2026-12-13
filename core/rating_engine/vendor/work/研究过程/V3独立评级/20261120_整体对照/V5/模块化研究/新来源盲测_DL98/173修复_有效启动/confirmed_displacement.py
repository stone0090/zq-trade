"""Capture an initial escape from a repeatedly tested price range."""
from dataclasses import asdict, dataclass
from statistics import median


from band_paths import catalog


@dataclass(frozen=True)
class Escape:
    at: int
    side: str
    band: tuple[float,float]
    tests: tuple[int,...]
    unit: float
    prev_close: float
    first_close: float
    gap_outside: bool


def escapes(bars, at, side):
    if at<32:
        return []
    sign=1 if side=='long' else -1
    unit=median(float(b['High']-b['Low']) for b in bars[at-32:at])
    if unit<=0:
        return []
    old,ex=bars[at-1],bars[at]
    op,cl,previous=(sign*ex['Open'],sign*ex['Close'],sign*old['Close'])
    distal=sign*ex['Low' if sign==1 else 'High']
    out=[]
    for interval,tests,_ in catalog(bars,at,side):
        low,high=sorted(sign*q for q in interval)
        if previous>low or cl<=high or cl-previous<unit:
            continue
        gap=distal>high
        if not gap and not (op<=low and cl-high>=unit*.5):
            continue
        if tests[0]>=at-3:
            continue
        out.append(Escape(at,side,interval,tests,unit,old['Close'],ex['Close'],gap))
    # Track breadth by the actual test visits, never by the instrument.
    return sorted(out,key=lambda z:(-len(z.tests),-int(z.gap_outside),-z.tests[-1]))


def first_of_episode(bars,candidates,origin):
    """An earlier escape followed by narrower closes, with no distinct later break."""
    t,side=origin
    sign=1 if side=='long' else -1
    point_set=set(candidates)
    times=[at for at in range(max(32,t-3),t) if (at,side) in point_set]
    if not times:
        return origin,{}
    for at in times:
        first=bars[at]
        cl=sign*first['Close']
        full=sign*first['High' if sign==1 else 'Low']
        following=bars[at+1:t+1]
        cnext=[sign*b['Close'] for b in following]
        step=cl-sign*bars[at-1]['Close']
        # A second close can extend the move but cannot outrank it just
        # because the original release itself got stretched later.
        if step<=0 or max(cnext)>full or max(cnext)-cl>step*.5:
            continue
        moves=escapes(bars,at,side)
        if not moves:
            continue
        borders=[max(sign*q for q in movement.band) for movement in moves]
        later=escapes(bars,t,side)
        old_outer=max(borders)
        # A wick into the range is a fresh retest, not purely confirmation.
        inner='Low' if sign==1 else 'High'
        if min(sign*b[inner] for b in following)<=old_outer:
            continue
        if any(min(sign*q for q in movement.band)>old_outer and movement.tests[0]<at
               for movement in later):
            continue
        if min(sign*b['Close'] for b in bars[at:])<=old_outer:
            continue
        chosen=next(e for e in moves if max(sign*q for q in e.band)==old_outer)
        if not chosen.gap_outside and sign*bars[t]['Close']>cl:
            continue
        return (at,side), {'escape':asdict(chosen),'confirmation_at':t}
    return origin,{}
