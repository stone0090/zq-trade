"""Direction-normalized pullback and consolidation inside a specified parent."""
import numpy as np
from scipy.signal import find_peaks

def measure(bars, side, span, at):
    if not span or side not in ('long','short'): return None
    start,end=span
    end=min(end,at-1)
    if not 0<=start or end-start<17:return None
    rows=bars[start:end+1]
    sign=1 if side=='long' else -1
    close=sign*np.array([r['Close'] for r in rows])
    unit=np.median([r['High']-r['Low'] for r in rows])
    floor,roof=np.quantile(close,[.1,.9])
    width=max(float(roof-floor),float(unit),1e-8)
    smooth=np.median(np.lib.stride_tricks.sliding_window_view(close,3),axis=1)
    # Indices refer to the center candle of the median; the entire window is closed.
    head=int(np.argmin(smooth))+1
    peaks=find_peaks(smooth,distance=4,prominence=max(.15*width,.75*unit))[0]+1
    lows=find_peaks(-smooth,distance=4,prominence=max(.15*width,.75*unit))[0]+1
    for low in reversed(lows):
        before=peaks[(peaks>head)&(peaks<low)]
        if len(before) and len(close)-1-low>=4:break
    else:return None
    peak=int(before[-1]);low=int(low)
    level=smooth[peak-1];bottom=smooth[low-1];depth=level-bottom
    if depth<=0:return None
    tail=close[low+1:];mid=(level+bottom)/2
    rebounds=np.flatnonzero(tail>=mid)
    relapse=(float(np.mean(tail[rebounds[0]:]<mid)) if len(rebounds) else 1.)
    last=tail[-min(8,len(tail)):]
    facts=dict(shoulder_above_head=float((bottom-smooth[head-1])/width),
               giveback=float(depth/width),relative_duration=(len(close)-low)/(len(close)-head),
               recovery=float((np.median(last)-bottom)/depth),relapse=relapse,
               end_spread=float((np.quantile(last,.8)-np.quantile(last,.2))/width))
    return dict(span=[start,end],head=start+head,peak=start+peak,low=start+low,facts=facts)
