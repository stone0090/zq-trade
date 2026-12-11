"""Independent LK observations; an optional local pullback is not a shoulder.

The caller supplies the frozen market parent and an optional verified launch.
No launch is guessed here. Parent distribution and tail facts remain available
when the historical peak-after-global-head/low/recovery chain cannot be found.
"""
import numpy as np
from scipy.signal import find_peaks
from .contracts import ModuleResult
from .lk import measure as distribution

VERSION='lk_separate_observations_v1'


def measure(context):
    spans={'parent':context.parent}
    if context.parent is None:
        return ModuleResult('lk',context.key,VERSION,'missing_evidence',
            {'reason':'missing_parent'},spans).validate(context)
    start,end=context.parent;rows=context.dataset['bars'][start:end+1]
    if len(rows)<9:
        return ModuleResult('lk',context.key,VERSION,'missing_evidence',
            {'reason':'parent_shorter_than9_closed_bars','bars':len(rows)},spans).validate(context)
    sign=1 if context.side=='long' else -1
    close=sign*np.asarray([r['Close'] for r in rows],dtype=float)
    body=sign*np.asarray([(r['Open']+r['Close'])/2 for r in rows],dtype=float)
    unit=float(np.median([r['High']-r['Low'] for r in rows]));floor,roof=np.quantile(close,[.1,.9])
    width=max(float(roof-floor),unit,1e-8)
    smooth=np.median(np.lib.stride_tricks.sliding_window_view(close,3),axis=1)
    head=int(np.argmin(smooth))+1;prominence=max(.15*width,.75*unit)
    peaks=find_peaks(smooth,distance=4,prominence=prominence)[0]+1
    lows=find_peaks(-smooth,distance=4,prominence=prominence)[0]+1
    pairs=[]
    for low_value in lows:
        low=int(low_value);before=peaks[peaks<low]
        if not len(before):continue
        peak=int(before[-1]);level=smooth[peak-1];bottom=smooth[low-1];depth=level-bottom
        if depth<=0:continue
        remaining=len(close)-1-low
        pair=dict(peak=start+peak,low=start+low,peak_after_global_head=peak>head,
                  low_after_global_head=low>head,closed_bars_after_low=remaining,
                  completed_recovery_window=remaining>=4,depth_over_parent_width=float(depth/width))
        pairs.append(pair)
    selected=next((p for p in reversed(pairs) if p['peak_after_global_head'] and p['completed_recovery_window']),None)
    if selected:
        peak=selected['peak']-start;low=selected['low']-start
        level=smooth[peak-1];bottom=smooth[low-1];depth=level-bottom
        tail=close[low+1:];mid=(level+bottom)/2;rebounds=np.flatnonzero(tail>=mid)
        relapse=float(np.mean(tail[rebounds[0]:]<mid)) if len(rebounds) else 1.
        last=tail[-min(8,len(tail)):]
        local=dict(status='measured',span=[start,end],head=start+head,peak=start+peak,low=start+low,
            facts=dict(shoulder_above_head=float((bottom-smooth[head-1])/width),giveback=float(depth/width),
                       relative_duration=(len(close)-low)/(len(close)-head),
                       recovery=float((np.median(last)-bottom)/depth),relapse=relapse,
                       end_spread=float((np.quantile(last,.8)-np.quantile(last,.2))/width)))
    else:
        after_peaks=[int(p) for p in peaks if p>head]
        after_pairs=[p for p in pairs if p['peak_after_global_head']]
        if not len(peaks):reason='no_confirmed_peak'
        elif not after_peaks:reason='no_confirmed_peak_after_global_head'
        elif not after_pairs:reason='no_confirmed_low_after_posthead_peak'
        else:reason='fewer_than4_closed_bars_after_qualifying_low'
        local=dict(status='missing_evidence',reason=reason)
    tails={}
    for length in (8,32):
        values=body[-length:];q=np.quantile(values,[.1,.2,.5,.8]);k='last'+str(length)
        tails[k]=dict(bars=len(values),center=float((q[2]-floor)/width),
            floor=float((q[0]-floor)/width),spread=float((q[3]-q[1])/width),
            directness=float(abs(values[-1]-values[0])/max(float(np.abs(np.diff(values)).sum()),unit,1e-8)))
        spans[k]=[end-len(values)+1,end]
    parent_facts=distribution(context)
    assert parent_facts.status=='measured'
    facts=dict(parent_distribution=parent_facts.facts,tail_distribution=tails,
        global_head=dict(bar=start+head,position=head/(len(rows)-1),
                         smoothed_close_position=float((smooth[head-1]-floor)/width)),
        turns=dict(peaks=[int(p)+start for p in peaks],lows=[int(l)+start for l in lows],prominence=float(prominence)),
        local_pullback_candidates=pairs,legacy_local_pullback=local,
        shoulder_coordinates=dict(status='not_inferred',reason='local_pullbacks_and_temporal_blocks_do_not_prove_whole_shoulders'),
        cutoff_role='before_supplied_launch' if context.launch is not None else 'closed_observation_parent')
    spans['median3_head']=[start+head-1,start+head+1]
    return ModuleResult('lk',context.key,VERSION,'measured',facts,spans).validate(context)
