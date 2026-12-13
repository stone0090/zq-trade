from collections import Counter,defaultdict
from 核验自动DL import HERE,STUDY,Context,digest,read,save


def excursions(bars,at,side):
    sign=1 if side=='long' else -1
    level=sign*bars[at]['Open']
    hi='High' if side=='long' else 'Low';lo='Low' if side=='long' else 'High'
    if at<2 or sign*bars[at]['Close']<=level:return [],False
    gap=sign*bars[at][lo]>sign*bars[at-1][hi]
    prior=sign*bars[0]['Close']-level
    events=[];active=None;total=0.
    for i in range(1,at):
        excess=sign*bars[i]['Close']-level
        if prior<=0<excess:
            active=i;total=0.
        if active is not None:
            if excess>0:total+=excess
            else:
                events.append(dict(start=active,returned=i,area=total))
                active=None
        prior=excess
    return events,gap


def run():
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    meta={str(x['n']):x for x in read(HERE/'正式180例清单.json')}
    base=read(HERE/'第三根重过首根后完整180例.json')
    market={}
    for k,m in meta.items():
        p=base[k];t,s=p['bar'],p['direction'];ds=src[k]
        ctx=Context.freeze(ds,t,s)
        assert digest(ds)==m['sha'] and digest(ctx.dataset)==p['entry_sha']
        bars=ctx.dataset['bars'];e,gap=excursions(bars,t,s)
        mirror=[dict(Open=-2*b['Open'],Close=-2*b['Close'],High=-2*b['Low'],Low=-2*b['High']) for b in bars]
        reflected,mg=excursions(mirror,t,'short' if s=='long' else 'long')
        assert mg==gap and reflected==[{**v,'area':2*v['area']} for v in e]
        picks={};old=[t,s,p['entry_sha']]
        for scope in ('all','gap'):
            for arm in ('last','area'):
                eligible=e if scope=='all' or gap else []
                best=max(eligible,key=lambda v:v['start'] if arm=='last' else (v['area'],v['start'])) if eligible else None
                at=best['start'] if best else t
                picks[scope+'/'+arm]=[at,s,digest(Context.freeze(ds,at,s).dataset)]
        market[k]=dict(old=old,gap=gap,price=bars[t]['Open'],events=e,picks=picks)
    save('以后次开盘定位历史价外过程的市场提名.json',market)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    given=read(HERE/'给定入口扩展到各自短窗市场输出.json')
    counts=defaultdict(Counter);diff=defaultdict(list);rows=[]
    for k,m in meta.items():
        z=market[k];r=refs[k];truth=r['target']
        assert given[k]['clock']==truth
        ok=given[k]['arms']['four_exact']==r['expected'];before=z['old']==truth and ok
        assert before==(z['old']==truth and base[k]['grades']['dl']==r['expected'])
        proposed=[v['start'] for v in z['events']]
        covered=truth[1]==z['old'][1] and truth[0] in proposed
        if ok and truth!=z['old']:
            rows.append(dict(n=m['n'],split=m['split'],gap=z['gap'],n_events=len(proposed),covered=covered,
                             rank=1+sum(v['area']>next(w['area'] for w in z['events'] if w['start']==truth[0]) for v in z['events']) if covered else None))
        for arm,cl in z['picks'].items():
            hit=ok and cl==truth
            for scope in ('all',m['split'],*(['outside'] if m['n'] not in (58,163,167) else [])):
                counts[arm+'/'+scope].update(n=1,changed=cl!=z['old'],entry=cl==truth,before=before,after=hit,gain=hit and not before,loss=before and not hit)
            if before!=hit:diff[arm+'/'+m['split']+('/gain' if hit else '/loss')].append(m['n'])
    save('以后次开盘回溯较早突破的可达性及代价.json',dict(counts=counts,changes=diff,rows=rows))
    print({k:dict(v) for k,v in counts.items() if k.endswith('/all')})
    print('eligible',[(r['n'],r['rank'],r['gap']) for r in rows if r['covered']],dict((k,v) for k,v in diff.items() if 'gain' in k or k.startswith('gap/')))


if __name__=='__main__':run()
