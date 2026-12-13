"""Describe complete price swings and whether their two rails persist across stages."""
import numpy as np


def confirmed_turns(values, reversal):
    """Return body-price pivots confirmed by an opposite move inside the prefix."""
    lo = hi = 0
    direction = 0
    turns = []
    for i, value in enumerate(values):
        if direction >= 0 and value >= values[hi]:
            hi = i
        if direction <= 0 and value <= values[lo]:
            lo = i
        if direction == 0:
            if values[hi]-values[lo] >= reversal:
                if hi>lo:
                    turns.append((lo, values[lo], -1))
                    direction=1
                else:
                    turns.append((hi, values[hi], 1))
                    direction=-1
        elif direction==1 and values[hi]-value>=reversal:
            turns.append((hi,values[hi],1))
            direction=-1
            lo=i
        elif direction==-1 and value-values[lo]>=reversal:
            turns.append((lo,values[lo],-1))
            direction=1
            hi=i
    return turns


def swing_descriptions(turns):
    """Each record is two completed legs. Compare the strong and weak rails."""
    rounds=[]
    for a,b,c in zip(turns,turns[1:],turns[2:]):
        opposite=b[1]
        outer=sorted((a[1],c[1]))
        rail=(outer[0]+outer[1])/2
        low,high=sorted((opposite,rail))
        width=high-low
        rounds.append(dict(start=a[0],end=c[0],center=(a[0]+c[0])/2,
                           low=low,high=high,width=width,drift=abs(c[1]-a[1])/max(width,1e-6),
                           sign=a[2]))
    return rounds


def relation(a,b):
    """Distance of both rail values and fraction repeated within their shared width."""
    width=max(min(a['width'],b['width']),1e-6)
    dist=max(abs(a['low']-b['low']),abs(a['high']-b['high']))/width
    same=(min(a['high'],b['high'])-max(a['low'],b['low']))/width
    return dist,same


def best_gap(pairs):
    if not pairs:
        return [4.,-2.,0.,0.]
    rels=[(a,b,*relation(a,b)) for a,b in pairs]
    _,_,distance,shared=min(rels,key=lambda r:(r[2],-r[3]))
    repeat=sum(dist<=.6 and overlap>=.5 for _,_,dist,overlap in rels)
    lag=max((b['center']-a['center'] for a,b,dist,overlap in rels if dist<=.6 and overlap>=.5),default=0)
    return [distance,shared,min(8,repeat)/8,lag/100]


def geometry(matrix,q,end):
    if q<36 or end-q<16:
        return None
    left=max(0,q-36,end-225)
    bars=matrix[left:end+1]
    scale=float(np.median(bars[-80:,1]-bars[-80:,2]))
    if scale<=0:
        return None
    paid=bars[:,(0,3)].mean(axis=1)
    paid=(paid-paid[-1])/scale
    q-=left
    n=len(paid)
    tail=max(q+4,n-27)
    facts=[]
    for size in (1.5,3.,6.):
        turns=confirmed_turns(paid,size)
        rounds=swing_descriptions(turns)
        before=[r for r in rounds if r['end']>=q-18 and r['start']<=q]
        recent=[r for r in rounds if r['end']>=tail]
        complete=[r for r in rounds if r['start']>=q and r['end']<tail]
        later=[r for r in rounds if r['end']>=q]
        early=[r for r in later if r['center']<=q+18]
        compare=lambda a,b: [(r,s) for r in a for s in b if
                              r['end']<=s['start'] and r['sign']==s['sign']]
        all_pairs=compare(early,recent)
        facts.extend(best_gap(all_pairs))
        facts.extend(best_gap(compare(before,recent)))
        facts.extend(best_gap(compare(early,complete)))
        facts.extend(best_gap(compare(complete,recent)))
        # A three-epoch recurrence certifies both rails at successive stages.
        # It cannot be supplied by a single late return to an old price.
        three=[]
        for a,b in compare(early,complete):
            for c in recent:
                if b['end']<=c['start'] and a['sign']==c['sign']:
                    three.append(max(relation(a,b)[0],relation(b,c)[0],relation(a,c)[0]))
        facts.extend([min(three,default=4.), min(12,len(before))/12,min(12,len(recent))/12,
                      min(12,len(complete))/12])
        # Measure ordered excursions and repeated attachment on both rails.
        # Pivot drift is scale-free and computed using only completed pivots.
        spans=[r for r in later if r['start']>=q]
        facts.extend([float(np.median([r['drift'] for r in spans])) if spans else 1.,
                      max((r['width'] for r in spans),default=0.)/size,
                      len(turns)/max(10,n/10)])
    return np.array(facts,dtype=float)
