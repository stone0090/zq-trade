"""Causal PT contacts and close-confirmed departures, not automatic grades.

Use the existing two-range reaction scale for the departure between contacts.
This is a fixed research hypothesis, not a claimed universal teacher threshold.
No duration minimum, supplied event positions or reference prices enter it.
"""
import numpy as np
from .contracts import ModuleResult
from .pt import normalize


def tests(rows,band,unit,close_tolerance=0):
    if close_tolerance!=0:raise ValueError('This factor keeps zero close tolerance')
    lo,hi=band;center=(lo+hi)/2;unit=max(float(unit),1e-8);eps=max(abs(hi),1)*1e-8
    high=np.asarray([r['High'] for r in rows]);low=np.asarray([r['Low'] for r in rows]);close=np.asarray([r['Close'] for r in rows])
    contacts=np.flatnonzero((high>=lo-eps)&(low<=hi+eps));groups=[]
    for value in contacts:
        i=int(value)
        departed=bool(groups and np.any(close[groups[-1][-1]+1:i]<=center-2*unit+eps))
        if not groups or departed:groups.append([])
        groups[-1].append(i)
    result=[]
    for j,group in enumerate(groups):
        peak=max(group,key=lambda i:high[i]);end=groups[j+1][0] if j+1<len(groups) else len(rows)
        away=np.flatnonzero(high[group[-1]+1:end]<lo-unit*.5)
        if not len(away):continue
        first=group[-1]+1+int(away[0]);depth=float((center-min(low[first:end]))/unit)
        close_depth=float((center-min(close[first:end]))/unit)
        approached=peak>0 and close[peak-1]<=hi+eps;retained=close[peak]<=hi+eps
        result.append(dict(peak=peak,away=first,depth=depth,approached=bool(approached),retained=bool(retained),
            accepted=bool(approached and retained and depth>=2.),contacts=group,
            close_departure_depth=close_depth,departure_rule='two_unit_close_between_contact_groups'))
    return result


def measure(context,band):
    if not band[0]<=band[1]:raise ValueError('Ordered band required')
    if context.parent is None:
        return ModuleResult('pt',context.key,'close_departure_episodes_v1','missing_evidence',{'reason':'missing_parent'},{}).validate(context)
    start,end=context.parent;rows=normalize(context.dataset['bars'][start:end+1],context.side)
    if len(rows)<4:
        return ModuleResult('pt',context.key,'close_departure_episodes_v1','missing_evidence',{'reason':'short_parent'},{'parent':context.parent}).validate(context)
    unit=max(float(np.median([b['High']-b['Low'] for b in rows[-64:]])),1e-8)
    signed=band if context.side=='long' else [-band[1],-band[0]]
    events=tests(rows,signed,unit)
    for r in events:
        r.update(peak=r['peak']+start,away=r['away']+start,contacts=[i+start for i in r['contacts']])
    return ModuleResult('pt',context.key,'close_departure_episodes_v1','measured',dict(
        band=list(band),unit=unit,events=events,retained_completed_count=sum(r['accepted'] for r in events),
        limitation='Close separation is a fixed quantitative hypothesis; local33 event labels do not prove independence or an A grade.'),
        {'parent':context.parent}).validate(context)
