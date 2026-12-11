"""Hypothesize a longer parent from earlier reactions at the selected PT object.

No independent-structure certification or forced grade follows. Keep the old
end/rear, allow at most90 earlier bars, and require three completed reactions,
including one omitted by the old left edge. Confirmation and object continuity
are explicit facts, never reference labels or case-specific bounds.
"""
import numpy as np
from .pt_pool import prepare_expanded


def completed_tests(rows,band,unit):
    lower,upper=band;close=np.asarray([r['Close'] for r in rows])
    high=np.asarray([r['High'] for r in rows]);low=np.asarray([r['Low'] for r in rows]);eps=max(abs(upper),1)*1e-8
    touched=np.flatnonzero((high>=lower-eps)&(low<=upper+eps));groups=[]
    for i in touched:
        if not groups or np.any(high[groups[-1][-1]+1:i]<lower-unit*.5):groups.append([])
        groups[-1].append(int(i))
    result=[]
    for j,group in enumerate(groups):
        peak=max(group,key=lambda i:high[i]);end=groups[j+1][0] if j+1<len(groups) else len(rows)
        away=np.flatnonzero(high[group[-1]+1:end]<lower-unit*.5)
        if not len(away):continue
        first=group[-1]+1+int(away[0]);depth=float((sum(band)/2-min(low[first:end]))/unit)
        approached=peak>0 and close[peak-1]<=upper+eps;retained=close[peak]<=upper+eps
        result.append(dict(peak=peak,away=first,depth=depth,approached=bool(approached),retained=bool(retained),
            accepted=bool(approached and retained and depth>=2.)))
    return result


def winner(pair,selector):
    opts,unit=pair;scores=selector.predict([v['x'] for v in opts]);i=int(np.argsort(scores)[0])
    return float(opts[i]['center']),float(unit)


def select(frozen,side,structure,selector):
    main=structure['main'];trace=dict(base=main,chosen=main,status='unchanged')
    if side!='long' or not main:return structure,trace
    ds=frozen['dataset'];bars=ds['bars'];at=len(bars)-1;left,end=main;end=min(end,at-1)
    if end-left<5:return structure,trace
    pair=prepare_expanded(ds,f'{at}_{side}',parent=main,wick=True)
    if not pair:return structure,trace
    center,unit=winner(pair,selector);band=[center-unit*.5,center+unit*.5];begin=max(0,left-90)
    reactions=completed_tests(bars[begin:end+1],band,unit)
    for r in reactions:r.update(peak=r['peak']+begin,away=r['away']+begin)
    trace.update(target_center=center,unit=unit,band=band,reactions=reactions,candidates=[])
    accepted=[r for r in reactions if r['accepted']]
    if len(accepted)<3 or not any(r['peak']<left for r in accepted):return structure,trace
    starts=set()
    for r in accepted:
        if r['peak']>=left:continue
        peak=r['peak'];a=max(begin,peak-32)
        trough=a+int(np.argmin([b['Low'] for b in bars[a:peak+1]]))
        starts.update((peak,trough))
    for start in sorted(starts):
        if start>=left or main[1]-start+1<90:continue
        if sum(r['peak']>=start for r in accepted)<3:continue
        candidate=[start,main[1]];new_pair=prepare_expanded(ds,f'{at}_{side}',parent=candidate,wick=True)
        new_center,new_unit=winner(new_pair,selector)
        # Two one-range uncertainty intervals must overlap. Do not extend a
        # parent merely to switch to another pressure object.
        overlaps=max(center-unit*.5,new_center-new_unit*.5)<=min(center+unit*.5,new_center+new_unit*.5)
        trace['candidates'].append(dict(span=candidate,selected_center=new_center,band_overlaps=bool(overlaps)))
        if overlaps:
            trace.update(chosen=candidate,status='earlier_same_band_reactions')
            return {**structure,'main':candidate},trace
    return structure,trace
