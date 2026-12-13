"""Group nearby crossed quotes supported by the same two observed reactions."""
from collections import defaultdict
from dataclasses import dataclass

from boundary_visits_history import crossed_levels


@dataclass(frozen=True)
class Band:
    touches: tuple[int,int]
    approach: str
    quotes: tuple[float,...]


def crossed_bands(bars, at, side, lookback):
    levels=defaultdict(set)
    for item in crossed_levels(bars,at,side,lookback):
        levels[(item.first_test,item.last_test,item.approach)].add(item.edge)
    previous_close=bars[at-1]['Close']
    bands=[Band((start,end),approach,tuple(sorted(quotes)))
           for (start,end,approach),quotes in levels.items()]
    return sorted(bands,key=lambda b:(-b.touches[1],-b.touches[0],
                                     min(abs(q-previous_close) for q in b.quotes)))
