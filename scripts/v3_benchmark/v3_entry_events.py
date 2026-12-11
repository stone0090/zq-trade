"""Measure an entry in chronological order, using the prefix available at observation."""
import numpy as np


def measure_entry(bars, direction):
    side=1 if direction=='long' else -1
    o,c=(np.array([side*r[k] for r in bars]) for k in ('Open','Close'))
    h,l=(np.array([side*r[k] for r in bars]) for k in (('High','Low') if side==1 else ('Low','High')))
    end=len(c)-1
    first=end
    typical=max(1e-8,float(np.median(h[-64:-3]-l[-64:-3])))
    # Earlier large same-direction candles in the last three may own the start.
    for i in range(max(1,end-2),end):
        if c[i]-c[i-1]>typical*.85 and c[i]-o[i]>typical*.45 and min(l[i+1:])>l[i]:
            first=i
            break
    pre=slice(max(0,first-96),first)
    floor,ceil=float(np.quantile(l[pre],.08)),float(np.quantile(h[pre],.92))
    width=max(typical,ceil-floor)
    features={'proposal_bars':end-first+1,'price_band_width':width/typical,
              'gap_at_start':(o[first]-c[first-1])/typical,
              'body_advance':(c[end]-o[first])/typical,
              'band_cross_margin':(c[end]-ceil)/typical,
              'rejection_at_end':(h[end]-c[end])/max(h[end]-l[end],1e-8)}
    for size in (4,8,16,32):
        tail=slice(first-size,first)
        body=np.abs(c[tail]-o[tail])
        features.update({
            f'tail_{size}_width':(max(h[tail])-min(l[tail]))/width,
            f'tail_{size}_drift':(c[first-1]-o[first-size])/width,
            f'tail_{size}_body':float(np.median(body))/typical,
            f'tail_{size}_to_edge':(ceil-float(np.median(c[tail])))/width,
            f'push_over_tail_{size}':(c[end]-o[first])/max(float(np.mean(h[tail]-l[tail])),typical*.1)})
    for length in (32,64,96):
        start=max(0,first-length)
        closes=c[start:first]
        lows=np.minimum.accumulate(l[start:first])
        highs=h[start:first]
        excursion=highs-lows
        peak=int(np.argmax(excursion))
        features.update({f'prior_push_{length}':float(excursion[peak])/width,
                         f'since_peak_{length}':len(closes)-1-peak,
                         f'giveback_{length}':float(highs[peak]-min(l[start+peak:first]))/width})
    return {k:float(v) for k,v in features.items()}


DIMS = ('dl','pt','lk','sf','ty','dn')
RATED = {'S','A','B','C','1st','2nd','3rd','未形成'}
ORDER = {'待定':-1,'C':0,'B':1,'A':2,'S':3}
STAGES = {'1st':1,'2nd':2,'3rd':3}


def gated(grades):
    g=dict(grades)
    if g['dl']!='S':
        g.update(dict.fromkeys(DIMS[1:],'不适用'))
    elif g['pt'] not in ('S','A','B') or g['lk'] not in ('S','A','B'):
        g.update(dict.fromkeys(DIMS[3:],'不适用'))
    elif g['sf'] not in ('1st','2nd'):
        g.update(ty='不适用',dn='不适用')
    elif g['ty'] not in ('S','A','B'):
        g['dn']='不适用'
    return g




def measure_repeated_tests(bars, side):
    """Features of distinct visits, where the reaction finished before the next visit."""
    sign=1 if side=='long' else -1
    first=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    prior=bars[:first]
    h=np.array([sign*r['High' if sign==1 else 'Low'] for r in prior])
    l=np.array([sign*r['Low' if sign==1 else 'High'] for r in prior])
    o=np.array([sign*r['Open'] for r in prior])
    c=np.array([sign*r['Close'] for r in prior])
    scale=max(float(np.median(h[-90:]-l[-90:])),1e-8)
    result={}
    for length in (75,120):
        left=max(0,len(prior)-length)
        hi,lo=h[left:],l[left:]
        level=float(np.quantile(hi,.91))
        edge=level-.4*scale
        width=max(float(level-np.quantile(lo,.1)),scale)
        tests=[]
        i=0
        while i<len(hi):
            if hi[i]<edge:
                i+=1
                continue
            j=i+1
            while j<len(hi) and not (hi[j]<edge and lo[j]<edge-max(scale,.15*width)):
                j+=1
            peak=i+int(np.argmax(hi[i:j]))
            tests.append((i,peak,j))
            i=j+1
        starts=np.array([a for a,_,_ in tests])
        peaks=np.array([hi[b] for _,b,_ in tests])
        body_cross=(np.minimum(o[left:],c[left:])<level)&(np.maximum(o[left:],c[left:])>level)
        cross=np.flatnonzero(body_cross)
        turns=[min(lo[end:next_start+1]) for (_,_,end),(next_start,_,_) in zip(tests,tests[1:])]
        tail=max(5,len(hi)//4)
        half=len(hi)//2
        f={
            'hits':len(tests),'body_crosses':int(sum(body_cross)),
            'post_cross_returns':int(sum(starts>cross[-1])) if len(cross) else len(tests),
            'peak_dispersion':float(np.ptp(peaks)/width) if len(peaks)>1 else 0.,
            'gap_median':float(np.median(np.diff(starts))) if len(starts)>1 else 0.,
            'retest_depth':float((level-np.median(turns))/width) if turns else 0.,
            'left_vs_right_floor':float((np.quantile(lo[half:],.15)-np.quantile(lo[:half],.15))/width),
            'right_vs_left_swing':float(np.ptp(c[-tail:])/max(np.ptp(c[left:left+half]),scale)),
            'edge_occupancy':float(np.mean(c[-tail:]>level-.25*width)),
            'recent_wick_ratio':float(np.median((hi[-5:]-lo[-5:]-np.abs(c[-5:]-o[-5:]))/np.maximum(hi[-5:]-lo[-5:],.1*scale))),
        }
        result.update({f'visits_{length}_{k}':v for k,v in f.items()})
    return result
