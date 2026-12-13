from collections import Counter,defaultdict
from functools import lru_cache
from 独立核跨九十根同价试探到当前收线 import HERE,ROOT,STUDY,Context,digest,read,save,visits,measure_entry
from 从四个机器窗估算整理根数区间 import NAMES


def witness(bars,side,span,band,end):
    if not span or not band:return None
    a,b=span;b=min(b,end);sign=1 if side=='long' else -1
    far=max(sign*z for z in band)
    if b-a+1<90 or not sign*bars[-1]['Open']<=far<sign*bars[-1]['Close']:return None
    # A close outside terminates the sequence. Use only tests after the last such close.
    boundary=max((i for i in range(a,end+1) if sign*bars[i]['Close']>far),default=a-1)
    events=[e for e in visits(bars,band,b,side) if e['role']=='test' and e['start']>=a and e['last']>boundary]
    if not events or end-events[-1]['last']>=90:return None
    first=len(events)-1
    while first>0 and events[first]['start']-events[first-1]['last']-1<90:first-=1
    left=events[first]['last'];right=events[-1]['start']
    if right-left+1<90:return None
    return dict(band=band,left=left,right=right,end=end,visits=len(events)-first)


def historical_evidence(bars,side,spans,selected_band,end):
    sign=1 if side=='long' else -1;field='High' if side=='long' else 'Low'
    op,cl=[sign*bars[-1][key] for key in ('Open','Close')]
    record={}
    for name in NAMES:
        span=spans[name]
        if not span:continue
        fixed=selected_band
        bound=min(span[1],end)-89
        quotes=sorted({b[field] for b in bars[span[0]:max(span[0],bound+1)] if op<=sign*b[field]<cl})
        hist=[ev for price in quotes if (ev:=witness(bars,side,span,[price,price],end))]
        record[name]=dict(fixed=witness(bars,side,span,fixed,end),quote=hist,n=len(quotes))
    return record


def run():
    meta={str(x['n']):x for x in read(HERE/'正式180例清单.json')}
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    base=read(HERE/'跨九十根试探持续至本次突破的完整180例.json')
    prev=read(HERE/'连续同价试探到当前截止的市场输出.json')
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    bands=read(ROOT/'DL同价带跨九十根证据/market_facts.json');ws=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    out={};stats=defaultdict(Counter);delta=defaultdict(list)
    for k,m in meta.items():
        out[k]={};ds=src[k];assert digest(ds)==m['sha']
        @lru_cache(None)
        def material(t,side,sha):
            ctx=Context.freeze(ds,t,side);assert digest(ctx.dataset)==sha
            bars=ctx.dataset['bars'];key=f'{k}/{t}_{side}';w=ws[key];d=bands[key]
            assert w['input_sha']==d['input_sha']==sha
            end=t-int(measure_entry(bars,side)['proposal_bars'])
            return historical_evidence(bars,side,w['roles']['spans'],d['facts'].get('selected_band'),end)
        for mode in ('auto','given'):
            cl=prev[k][mode]['clock'];prior=prev[k][mode]['arms']['through_continuous']
            if mode=='auto':assert prior==base[k]['grades']['dl'] and cl==[base[k]['bar'],base[k]['direction'],base[k]['entry_sha']]
            record=material(*cl) if prior=='C' else {}
            choice={}
            for role in ('selected','all'):
                rows=[v for name,v in record.items() if role=='all' or name==NAMES[0]]
                for source in ('fixed','quote'):
                    a=role+'/'+source;g='S' if any(v[source] for v in rows) else prior
                    choice[a]=g;r=refs[k];same=cl==r['target'];before=same and prior==r['expected'];after=same and g==r['expected']
                    for split in ('all',m['split']):
                        stats[mode+'/'+a+'/'+split].update(n=1,before=before,after=after,changed=prior!=g,gain=after and not before,loss=before and not after)
                    if before!=after:delta[mode+'/'+a+'/'+m['split']+('/gain' if after else '/loss')].append(m['n'])
            assert choice['selected/fixed']==prior
            out[k][mode]=dict(clock=cl,prior=prior,record=record,arms=choice)
    save('四种父窗内历史报价的同价足长证据.json',out)
    save('机选与历史实价在四种父窗的DL得失.json',dict(counts=stats,changes=delta))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')},dict(delta))

if __name__=='__main__':run()
