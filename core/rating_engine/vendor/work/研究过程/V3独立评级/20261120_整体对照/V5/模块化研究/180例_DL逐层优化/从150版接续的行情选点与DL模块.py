"""在 150 版的选点与 DL 之上，独立计算研究增量。输入市场行情、原候选及对应源外头。"""
from 第二根回落后第三根能否成为独立收线 import series
from 从后次开盘价回溯完整的价外往返 import excursions
from 核重复起算新收线的全链实际分级 import describe
from 短暂回到报价内后是否仍属早次突破 import earliest
from 把合并后的早次突破与旧收盘外沿及本次回试对齐 import assess
from 独立核跨九十根同价试探到当前收线 import measure,measure_entry
from 同价试探间隔能否容下九十根独立窗口 import coverage


def third_close(bars,old,coords,starts):
    t,side=old
    proposed=set()
    for coord,a in zip(coords,starts,strict=True):
        at,s=coord[:2]
        if s!=side or at-a!=2 or t not in (a,at+1):continue
        f=series(bars,at,s)
        if not f or not f['next_extended']:continue
        third,fourth=bars[at:at+2]
        if max(third['Low'],fourth['Low'])<=min(third['High'],fourth['High']):
            proposed.add(at)
    return (next(iter(proposed)),side) if len(proposed)==1 else old


def historical_breakout(ds,old,coords,native_point,active_native,model):
    t,side=old;bars=ds['bars']
    if not active_native or tuple(native_point)!=old:return old
    events,gap=excursions(bars,t,side)
    if not gap or not events:return old
    early=max(events,key=lambda v:(v['area'],v['start']))['start']
    if early<90 or any(tuple(c[:2])==(early,side) for c in coords):return old
    follow=min(3,len(bars)-1-t)
    features=[describe(dict(bars=bars[:at+follow+1]),at,side)[1] for at in (t,early)]
    later_score,earlier_score=model.predict_proba(features)[:,1]
    return (early,side) if earlier_score>later_score else old


def merged_retest(bars,old):
    t,s=old;events,_=excursions(bars,t,s)
    e=earliest(events,'shorter')
    if e is None or e['start']==e['original']:return old
    f=assess(bars,t,s,e)
    return (e['start'],s) if f and f['young'] and f['edge'] and f['brief'] else old


def choose(ds,initial,coords,starts,native_point,active_native,model):
    first=third_close(ds['bars'],tuple(initial),coords,starts)
    second=historical_breakout(ds,first,coords,native_point,active_native,model)
    third=merged_retest(ds['bars'],second)
    return first,second,third


def rate_dl(prefix,side,prior,span,band):
    if prior!='C':return prior
    bars=prefix['bars'];at=len(bars)-1
    end=at-int(measure_entry(bars,side)['proposal_bars'])
    f=measure(bars,at,side,span,band,end)
    if not f['through']:return prior
    return 'S' if any(gap['max_gap']<90 for gap in coverage(bars,side,f)) else prior


def rate_dl_with_quotes(prefix,side,prior,spans,band):
    from 同一价位持续试探的历史实价与机选窗对照 import historical_evidence
    fixed=rate_dl(prefix,side,prior,spans.get('selected_structure'),band)
    if fixed!='C':return fixed
    bars=prefix['bars'];at=len(bars)-1
    end=at-int(measure_entry(bars,side)['proposal_bars'])
    evidence=historical_evidence(bars,side,spans,band,end)
    return 'S' if any(v['quote'] for v in evidence.values()) else fixed
