from collections import Counter,defaultdict
from 核验自动DL import HERE,STUDY,Context,digest,read,save
from 短暂回到报价内后是否仍属早次突破 import earliest
from 从后次开盘价回溯完整的价外往返 import excursions


def assess(bars,at,side,e):
    start=e['start']
    if start<90 or start>=at:return None
    sign=1 if side=='long' else -1
    key='High' if sign==1 else 'Low'
    prior=bars[start-90:start]
    extreme=max(sign*z['Close'] for z in prior)
    wick=max(sign*z[key] for z in prior)
    age=at-start
    first=e['members'][0]
    outside=first['returned']-start
    reset=at-e['members'][-1]['returned']
    finish=sign*bars[start]['Close']
    return dict(age=age,first_duration=outside,reset=reset,early_close=sign*finish,old_close=sign*extreme,old_wick=sign*wick,
                young=age<90,edge=finish>=extreme,wick=finish>=wick,brief=reset<=outside)


def run():
    meta={str(m['n']):m for m in read(HERE/'正式180例清单.json')}
    data=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    base=read(HERE/'回溯价外首根后完整180例.json')
    old_menu=read(HERE/'短暂收回时较早起算的完整市场提名.json')
    out={}
    for k,m in meta.items():
        ds=data[k];b=base[k];at,s,sha=b['bar'],b['direction'],b['entry_sha']
        ctx=Context.freeze(ds,at,s);assert digest(ds)==m['sha'] and digest(ctx.dataset)==sha
        old=[at,s,sha];bars=ctx.dataset['bars'];ev,_=excursions(bars,at,s);e=earliest(ev,'shorter')
        arms=('direct','young','young_edge','young_brief','young_edge_brief','young_wick_brief')
        picks=dict.fromkeys(arms,old)
        fact=assess(bars,at,s,e) if e and e['start']!=e['original'] else None
        if e and e['start']!=e['original']:
            new=[e['start'],s,digest(Context.freeze(ds,e['start'],s).dataset)];picks['direct']=new
            if fact:
                for arm in arms[1:]:
                    if all(fact[tag] for tag in arm.split('_')):picks[arm]=new
        assert old_menu[k]['picks']['shorter/direct']==picks['direct']
        out[k]=dict(old=old,picks=picks,fact=fact)
    save('合并突破早次与后来回试的市场选择.json',out)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    given=read(HERE/'给定入口扩展到各自短窗市场输出.json')
    stats=defaultdict(Counter);changes=defaultdict(list)
    for k,z in out.items():
        m=meta[k];truth=refs[k]['target'];assert given[k]['clock']==truth
        ok=given[k]['arms']['four_exact']==refs[k]['expected'];before=ok and z['old']==truth
        for arm,cl in z['picks'].items():
            after=ok and cl==truth
            for g in ('all',m['split'],*(['outside'] if m['n'] not in (90,167) else [])):
                stats[arm+'/'+g].update(n=1,before=before,after=after,entry=cl==truth,changed=cl!=z['old'],gain=after and not before,loss=before and not after)
            if after!=before:changes[arm+'/'+m['split']+('/gain' if after else '/loss')].append(m['n'])
    save('相同突破短暂回试的逐项消融与DL得失.json',dict(counts=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')})
if __name__=='__main__':run()
