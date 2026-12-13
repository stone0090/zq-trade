"""Order live departures by the actual outer tested price they crossed."""
from dataclasses import dataclass, asdict
from statistics import median

from band_paths import catalog
from terminal_launch import launch_at


@dataclass(frozen=True)
class Breach:
    at: int
    side: str
    edge: float
    votes: int
    tested: tuple[int,...]
    travel: float


def breached(bars,at,side):
    if at<50:
        return None
    s=1 if side=='long' else -1
    tr=median(b['High']-b['Low'] for b in bars[at-32:at])
    current=s*bars[at]['Close']
    previous=s*bars[at-1]['Close']
    opening=s*bars[at]['Open']
    retained=min(s*b['Close'] for b in bars[at:])
    if tr<=0 or current-previous<tr or current<=opening:
        return None
    supported=[]
    for band, visits, roles in catalog(bars,at,side):
        lo,hi=sorted(s*p for p in band)
        if previous>lo or hi>=retained or len(visits)<2:
            continue
        # A defended level must have a local source as well as an earlier
        # repeat. A quote only seen in a much older episode does not count.
        if visits[-1]<at-24 or visits[-1]-visits[0]<4:
            continue
        if hi>current-tr*.25:
            continue
        supported.append(Breach(at,side,s*hi,roles,visits,float((current-previous)/tr)))
    if not supported:
        return None
    return max(supported,key=lambda hit:(s*hit.edge,hit.votes,len(hit.tested)))


def propose(bars,points,previous):
    at,side=previous
    end=len(bars)-1
    if at!=end or launch_at(bars,end,side) is not None or breached(bars,end,side) is not None:
        return previous,{}
    hits=[hit for i,s in points if end-9<=i<end and (hit:=breached(bars,i,s)) is not None]
    if len({x.side for x in hits})!=1:
        return previous,{}
    sign=1 if hits[0].side=='long' else -1
    winner=max(hits,key=lambda hit:(sign*hit.edge,hit.votes,len(hit.tested),-hit.at))
    f='High' if sign==1 else 'Low'
    terminal=bars[-1]
    if side==winner.side:
        retest='Low' if sign==1 else 'High'
        if sign*terminal['Close']>sign*bars[winner.at][f] or sign*terminal[retest]<=sign*winner.edge:
            return previous,{}
    if side!=winner.side and sign*terminal[f]>max(sign*b[f] for b in bars[winner.at:-1]):
        unit=median(b['High']-b['Low'] for b in bars[-33:-1])
        if sign*(terminal[f]-terminal['Close'])>=unit:
            return previous,{}
    return (winner.at,winner.side), {'live_outer_release':asdict(winner)}
