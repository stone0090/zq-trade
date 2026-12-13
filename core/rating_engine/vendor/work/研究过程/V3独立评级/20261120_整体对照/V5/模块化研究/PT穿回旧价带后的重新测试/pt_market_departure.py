"""Price-only return and reaction measurements for the isolated research runtime."""
from scripts.v3_benchmark.modular_v5.pt_episodes import tests


def round_trip(rows,lo,hi):
    armed=False
    above=None
    last=None
    for i,b in enumerate(rows):
        if b['Close']<lo:
            if above is not None:
                last=(above,i)
                above=None
            armed=True
        elif b['Close']>hi and armed and above is None:
            above=i
    return last if above is None else None


def completed(bars,start,end,band,unit):
    if end<start:return []
    seq=tests(bars[start:end+1],band,unit)
    out=[]
    for e in seq:
        # The preceding real close may be outside the sliced event window.
        p=start+e['peak']
        approached=e['approached'] if e['peak']>0 else p>0 and bars[p-1]['Close']<=band[1]+max(abs(band[1]),1)*1e-8
        if approached and e['retained'] and e['depth']>=2:
            out.append(dict(peak=p,contacts=[start+i for i in e['contacts']],away=start+e['away'],depth=e['depth']))
    return out
