from collections import Counter,defaultdict
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits
from 同一结构多处截止学习共同起点 import frame,cutoffs,estimate
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def fit_matched(ids,windows,matrices):
    xs=[];ys=[];weights=[];weights_by_class=Counter();counts=Counter()
    for j in ids:
        a,b,s=windows[j];is_long=b-a+1>=90
        ends=[t for t in cutoffs(a,b,True) if (t-a+1>=90)==is_long]
        assert b in ends;counts[is_long]+=len(ends)
        for t in ends:
            x=matrices[j,t];pos=np.arange(len(x))==a
            w=np.where(pos,1.,1./(len(x)-1))/len(ends)
            xs.append(x);ys.append(pos);weights.append(w)
            weights_by_class[is_long]+=w.sum()/2
    for flag,v in weights_by_class.items():
        assert np.isclose(v,sum((windows[j][1]-windows[j][0]+1>=90)==flag for j in ids))
    head=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=7,min_samples_leaf=15,l2_regularization=1,
                                        learning_rate=.1,early_stopping=False,random_state=0)
    return head.fit(np.vstack(xs),np.concatenate(ys),sample_weight=np.concatenate(weights)),dict(short=counts[False],long=counts[True])


def main():
    meta={m['n']:m for m in read(HERE/'正式180例清单.json')}
    source=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    reg={r['n']:r for r in read(ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows'] if r['n'] in meta}
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    base=read(HERE/'累计推进父窗外沿的完整180例.json')
    old=read(HERE/'多个截止学习同一起点的市场输出.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json');origin=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    matrices={};windows={};out={};given={};heads={}
    for n,r in reg.items():
        a,b=r['left'],r['end'];t,s,sha=refs[n]['target'];ds=source[str(n)]
        assert digest(ds)==meta[n]['sha'] and digest(Context.freeze(ds,t,s).dataset)==r['given']['sha']==sha
        assert (b-a+1>=90)==(refs[n]['expected']=='S');windows[n]=(a,b,s)
        for e in cutoffs(a,b,True):matrices[n,e]=frame(ds['bars'],s,e)
    for n,m in meta.items():
        k=str(n);ds=source[k];b=base[k];t,s=b['bar'],b['direction'];ids=tuple(old[k]['training'])
        assert all(meta[j]['split']=='development' and meta[j]['symbol']!=m['symbol'] and meta[j]['cluster']!=m['cluster'] for j in ids)
        if ids not in heads:heads[ids]=fit_matched(ids,windows,matrices)
        head,counts=heads[ids];d=docs[k];o=origin[k]
        assert digest(ds)==d['market_sha']==o['sha']==m['sha'] and digest(d['coords'])==o['coords_sha']
        end=o['start'][next(i for i,c in enumerate(d['coords']) if c[:2]==[t,s])]-1
        ctx=Context.freeze(ds,t,s);assert digest(ctx.dataset)==b['entry_sha'] and end<t
        v=estimate(head,frame(ctx.dataset['bars'],s,end));p=v['prob_long']
        out[k]=dict(clock=[t,s,b['entry_sha']],base=b['grades']['dl'],end=end,training=ids,training_cutoffs=counts,
                    guard=v['letter'] if p<=.1 or p>=.9 else b['grades']['dl'],**v)
        if n in reg:
            a,e,side=windows[n];v=estimate(head,matrices[n,e]);v['pairs']={}
            for lo,hi in ((75,105),(89,90)):
                if e-a+1>=hi:v['pairs'][str(lo)]=[estimate(head,frame(ds['bars'],side,a+x-1))['letter'] for x in (lo,hi)]
            given[k]=v
    save('长短比例匹配的起点与自动DL市场输出.json',out)
    stats=defaultdict(Counter);changes=defaultdict(list)
    for n,m in meta.items():
        k=str(n);r=refs[n];z=out[k];aligned=z['clock']==r['target'];old_hit=aligned and z['base']==r['expected']
        for arm in ('letter','guard'):
            hit=aligned and z[arm]==r['expected']
            for split in ('all',m['split']):stats[arm+'/'+split].update(n=1,dl=hit,old=old_hit,changed=z[arm]!=z['base'])
            if hit!=old_hit:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
        if k in given:
            v=given[k];a=windows[n][0]
            for split in ('all',m['split']):
                stats['given/'+split].update(n=1,letter=v['letter']==r['expected'],mode_exact=v['mode']==a,median_exact=v['median']==a,short_correct=v['letter']==r['expected']=='C')
                for age,verdict in v['pairs'].items():stats['given/'+split].update({age:1,age+'_both':verdict==['C','S']})
    save('长短比例匹配的技术指标与严格DL.json',dict(counts=stats,changes=changes,given=given))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print({k:v for k,v in changes.items() if k.startswith('guard')})


if __name__=='__main__':
    with threadpool_limits(limits=2):main()
