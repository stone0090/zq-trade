from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save
from 核验162例阶段目标与逐层实绩 import clock


def test_points(base_file,name,choose):
    meta=read(HERE/'正式180例清单.json');base=read(HERE/base_file)
    ds_all=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json');docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json');out={}
    for m in meta:
        k=str(m['n']);ds=ds_all[k];d=docs[k];t,s,sha=clock(base[k])
        assert digest(ds)==m['sha']==d['market_sha'] and digest(Context.freeze(ds,t,s).dataset)==sha
        choices,detail=choose(ds['bars'],t,s,d['coords'])
        avail={tuple(c[:2]) for c in d['coords']}|{(t,s)}
        assert all(tuple(cl) in avail for cl in choices.values())
        out[k]=dict(old=[t,s,sha],detail=detail,picks={a:[j,side,digest(Context.freeze(ds,j,side).dataset)] for a,(j,side) in choices.items()})
    save(name+'市场输出.json',out)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    grades=read(HERE/'四种父窗内历史报价的同价足长证据.json')
    stats=defaultdict(Counter);changes=defaultdict(lambda:defaultdict(list))
    for m in meta:
        k=str(m['n']);z=out[k];r=refs[k];dl=grades[k]['given']['arms']['all/quote']==r['expected'];before=z['old']==r['target'] and dl
        for a,cl in z['picks'].items():
            after=cl==r['target'] and dl
            for scope in ('all',m['split']):
                stats[a+'/'+scope].update(n=1,changed=cl!=z['old'],correct=after,gain=after and not before,loss=before and not after)
            if cl!=z['old']:changes[a]['changed'].append(m['n'])
            if before!=after:changes[a]['gain' if after else 'loss'].append(m['n'])
    save(name+'严格DL得失.json',dict(counts=stats,changes=changes))
    for a in next(iter(out.values()))['picks']:print(a,dict(stats[a+'/all']),dict(changes[a]) if stats[a+'/all']['changed']<12 else '')
    return out
