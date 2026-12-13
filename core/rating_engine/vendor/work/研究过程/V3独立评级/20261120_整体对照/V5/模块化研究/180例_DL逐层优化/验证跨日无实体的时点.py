from collections import Counter,defaultdict
from 核验自动DL import Context,HERE,ROOT,STUDY,digest,read,save


def choose(bars,at,side,first):
    if not 0<=first<=at<len(bars) or at==0:
        return at,{}
    sign=1 if side=='long' else -1
    early,close=bars[first],bars[at]
    facts=dict(earlier_date=early['time'][:10]<close['time'][:10],
               directional_gap=sign*(close['Open']-bars[at-1]['Close'])>0,
               first_body=sign*(early['Close']-early['Open'])>0,
               flat_body=close['Close']==close['Open'])
    return (first if all(facts.values()) else at),facts


def main():
    current=read(HERE/'相邻外沿候选完整180例.json')
    meta=read(HERE/'正式180例清单.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    doc=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    clock=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    results={}
    for m in meta:
        k=str(m['n']);ds=src[k];d=doc[k];q=clock[k];c=current[k];side=c['direction'];at=c['bar']
        assert digest(ds)==m['sha']==d['market_sha']==q['sha'] and digest(d['coords'])==q['coords_sha']
        assert digest(Context.freeze(ds,at,side).dataset)==c['entry_sha']
        i=next(i for i,v in enumerate(d['coords']) if v[:2]==[at,side])
        first=q['start'][i]
        new,facts=choose(ds['bars'][:at+1],at,side,first)
        results[k]=dict(base=[at,side,c['entry_sha']],new=[new,side,digest(Context.freeze(ds,new,side).dataset)],
                        first=first,facts=facts)
    save('跨日无实体的市场选择.json',results)
    changes=defaultdict(list);totals=defaultdict(Counter)
    for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']:
        n=r['n'];z=results[str(n)];a=z['base']==r['target'];b=z['new']==r['target']
        for split in ('all',r['split']):
            totals[split].update(n=1,old=a,new=b,gain=b and not a,loss=a and not b,changed=z['base']!=z['new'])
        if a!=b:changes[r['split']+('/新增' if b else '/退步')].append(n)
    save('跨日无实体的入口得失.json',dict(counts=totals,changes=changes))
    print(dict(totals),dict(changes))


if __name__=='__main__':
    main()
