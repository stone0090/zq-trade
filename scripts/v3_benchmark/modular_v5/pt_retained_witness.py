"""Additional witness at the actual selected PT object, before first launch."""
import numpy as np
from .contracts import Context,digest
from .parent_pt_reactions import completed_tests,winner
from .pt_pool import prepare_expanded
from .pt_policy import review as original_review
from core import teacher_v3_runtime as runtime
from v3_entry_events import measure_entry
from v5_band_diagnostic import auto_band


def measured_tests(rows,band,unit,close_tolerance):
    if close_tolerance==0:return completed_tests(rows,band,unit)
    lower,upper=band;limit=upper+close_tolerance*unit;eps=max(abs(upper),1)*1e-8
    high=np.asarray([r['High'] for r in rows]);low=np.asarray([r['Low'] for r in rows]);close=np.asarray([r['Close'] for r in rows])
    touches=np.flatnonzero((high>=lower-eps)&(low<=upper+eps));groups=[]
    for i in touches:
        if not groups or np.any(high[groups[-1][-1]+1:i]<lower-unit*.5):groups.append([])
        groups[-1].append(int(i))
    result=[]
    for j,group in enumerate(groups):
        peak=max(group,key=lambda i:high[i]);end=groups[j+1][0] if j+1<len(groups) else len(rows)
        away=np.flatnonzero(high[group[-1]+1:end]<lower-unit*.5)
        if not len(away):continue
        first=group[-1]+1+int(away[0]);depth=float((sum(band)/2-min(low[first:end]))/unit)
        approached=peak>0 and close[peak-1]<=limit+eps;retained=close[peak]<=limit+eps
        result.append(dict(peak=peak,away=first,depth=depth,approached=bool(approached),retained=bool(retained),accepted=bool(approached and retained and depth>=2.)))
    return result


def assess(context,center,band=None,close_tolerance=0):
    if close_tolerance not in (0,.25):raise ValueError('Use frozen factorial tolerance')
    if context.side!='long' or context.parent is None or context.launch is None:return None
    start,end=context.parent;bars=context.dataset['bars'];rows=bars[start:end+1]
    if len(rows)<7:return None
    unit=max(float(np.median([b['High']-b['Low'] for b in rows[-64:]])),1e-8)
    band=list(map(float,band)) if band is not None else [float(center-unit*.5),float(center+unit*.5)]
    if center<float(np.quantile([b['Close'] for b in rows],.75)):return None
    if max(b['High'] for b in bars[context.launch:])<band[0]:return None
    beyond=[i+start for i,b in enumerate(rows) if b['Close']>band[1]+close_tolerance*unit]
    begin=beyond[-1]+1 if beyond else start
    if end-begin<6:return None
    tests=measured_tests(bars[begin:end+1],band,unit,close_tolerance)
    for r in tests:r.update(peak=r['peak']+begin,away=r['away']+begin)
    accepted=[r for r in tests if r['accepted']]
    if len(accepted)<3:return None
    return dict(algorithm='selected_PT_retained_close_witness_v1',context_key=context.key,
                band=band,center=float(center),unit=unit,parent=[start,end],launch=context.launch,
                after_last_close_above=begin,pivots=[r['peak'] for r in accepted],events=accepted,close_tolerance_units=close_tolerance)


def evidence(ds,at,side,head,band_mode='range',close_tolerance=0):
    if band_mode not in ('range','candidate'):raise ValueError('Unknown witness band mode')
    if side!='long':return None
    ctx=Context.freeze(ds,at,side);snap=dict(dataset=ctx.dataset,sha256=digest(ctx.dataset))
    main=runtime.select_structure(snap,side)['main']
    if not main:return None
    launch=at-int(measure_entry(ctx.dataset['bars'],side)['proposal_bars'])+1
    parent=[main[0],min(main[1],launch-1)]
    if parent[1]-parent[0]<6:return None
    pair=prepare_expanded(ctx.dataset,f'{at}_{side}',parent=main,wick=True)
    if not pair:return None
    center,_=winner(pair,head['selector'])
    band=None
    if band_mode=='candidate':
        end=min(main[1],at-1);prior=auto_band(ctx.dataset['bars'][main[0]:end+1]);half=(prior[1]-prior[0])/2
        band=[center-half,center+half]
    return assess(Context.freeze(ds,at,side,parent,launch),center,band,close_tolerance)


def review(ds,at,side,grades,head,stop_heads,enabled=True,band_mode='range',close_tolerance=0):
    # Start from the exact frozen policy. Only a supported additional witness
    # can undo its A->B downgrade and its consequent downstream stop.
    updated,trace=original_review(ds,at,side,grades,head,stop_heads,.5,candidate_prepare=prepare_expanded)
    if not enabled or trace.get('old')!='A' or trace.get('new')!='B':return updated,trace
    proof=evidence(ds,at,side,head,band_mode,close_tolerance)
    if not proof:return updated,trace
    cancelled={k:trace[k] for k in ('gap','release_probability') if k in trace}
    trace={k:v for k,v in trace.items() if k not in ('gap','release_probability')}
    trace.update(new='A',witness=proof,retained_wick_proof=proof)
    if cancelled:trace['cancelled_PT_downgrade_stop']=cancelled
    return dict(grades),trace
