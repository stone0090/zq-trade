from collections import Counter,defaultdict
import joblib
from threadpoolctl import threadpool_limits
from 从后次开盘价回溯完整的价外往返 import excursions
from 核重复起算新收线的全链实际分级 import describe
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def earliest(events,method):
    if not events:return None
    best=max(range(len(events)),key=lambda j:(events[j]['area'],events[j]['start']))
    j=best
    while j:
        a,b=events[j-1:j+1]
        gap=b['start']-a['returned']
        assert gap>=1
        limit=min(a['returned']-a['start'],b['returned']-b['start'])
        if not (gap==1 if method=='one' else gap<limit):break
        j-=1
    return dict(original=events[best]['start'],start=events[j]['start'],members=events[j:best+1])


def run():
    meta={str(m['n']):m for m in read(HERE/'正式180例清单.json')}
    source=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    base=read(HERE/'回溯价外首根后完整180例.json')
    native=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    profiles=read(STUDY/'learned-events.json');models={};out={}
    for k,m in meta.items():
        b=base[k];old=[b['bar'],b['direction'],b['entry_sha']];t,s,sha=old;ds=source[k];d=native[k]
        assert digest(ds)==m['sha']==d['market_sha'] and digest(Context.freeze(ds,t,s).dataset)==sha
        events,gap=excursions(ds['bars'][:t+1],t,s);arms={};facts={}
        for mode in ('one','shorter'):
            e=earliest(events,mode);facts[mode]=e
            keys=(mode+'/direct',mode+'/native',mode+'/equal');arms.update(dict.fromkeys(keys,old))
            if not e or e['original']==e['start']:continue
            at=e['start'];cl=[at,s,digest(Context.freeze(ds,at,s).dataset)];arms[keys[0]]=cl
            if at<90 or t<90:continue
            fold=profiles[k]['profile']
            if fold not in models:models[fold]=joblib.load(STUDY/f'V5/连续性核验/前置修正组合回放/{fold}.joblib')['locator']
            model=models[fold];follow=min(3,len(ds['bars'])-1-t)
            assert m['cluster'] not in read(STUDY/f'profiles-visits/{fold}.json')['train_clusters']
            for tag in ('native','equal'):
                xs=[]
                for point in (t,at):
                    series=ds if tag=='native' else dict(bars=ds['bars'][:point+follow+1])
                    xs.append(describe(series,point,s)[1])
                p=model.predict_proba(xs)[:,1].tolist();e[tag]=p
                if p[1]>p[0]:arms[mode+'/'+tag]=cl
        out[k]=dict(old=old,picks=arms,episodes=facts,gap=gap)
    save('短暂收回时较早起算的完整市场提名.json',out)
    ref={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    given=read(HERE/'给定入口扩展到各自短窗市场输出.json')
    stats=defaultdict(Counter);changes=defaultdict(list)
    for k,z in out.items():
        m=meta[k];truth=ref[k]['target'];ok=given[k]['arms']['four_exact']==ref[k]['expected']
        before=ok and z['old']==truth
        for arm,cl in z['picks'].items():
            hit=ok and cl==truth
            for split in ('all',m['split'],*(['outside'] if m['n'] not in (90,167) else [])):
                stats[arm+'/'+split].update(n=1,changed=cl!=z['old'],before=before,after=hit,gain=hit and not before,loss=before and not hit)
            if hit!=before:changes[arm+'/'+m['split']+('/gain' if hit else '/loss')].append(m['n'])
    save('短暂收回归于同一突破的全库得失.json',dict(counts=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')})
    print({k:v for k,v in changes.items() if '/gain' in k or k.startswith('one/equal')})
if __name__=='__main__':
    with threadpool_limits(limits=1):run()
