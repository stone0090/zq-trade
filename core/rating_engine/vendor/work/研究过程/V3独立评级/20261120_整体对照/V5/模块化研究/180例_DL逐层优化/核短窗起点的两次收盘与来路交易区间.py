from collections import Counter, defaultdict
from functools import lru_cache
import numpy as np
from threadpoolctl import threadpool_limits
from 同一结构多处截止学习共同起点 import frame,fit,estimate,cutoffs
from 保持登记长短比例再学习共同起点 import fit_matched
from 从四个机器窗估算整理根数区间 import lengths
from 核验自动DL import Context,HERE,ROOT,STUDY,digest,read,save


def check(bars,end,left):
    q=end-89
    if not 0<=q<left<end:
        return {}
    approach=bars[q:left]
    settles=[bars[j]['Close'] for j in (left,left+1)]
    out={}
    for name,cols in [('body',('Open','Close')),('wick',('Low','High'))]:
        low=min(b[c] for b in approach for c in cols)
        high=max(b[c] for b in approach for c in cols)
        out[name]=dict(low=low,high=high,closes=settles,apart=max(settles)<low or min(settles)>high)
    return out


def run(expanded=False, given=False):
    meta={str(m['n']):m for m in read(HERE/'正式180例清单.json')}
    base=read(HERE/'跳过原外沿后完整180例.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    reg={r['n']:r for r in read(ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows'] if str(r['n']) in meta}
    multi=read(HERE/'多个截止学习同一起点的市场输出.json')
    matched=read(HERE/'长短比例匹配的起点与自动DL市场输出.json')
    spans=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    starts=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    prefix=('给定入口' if given else '自动入口')+'扩展到各自短窗'
    filled=read(HERE/'完整180例四窗与短窗起点收盘意见.json') if expanded else {}
    if given:
        bank=read(HERE/'早试价另一端是否守住的冻结市场输出.json')['given']
        base={k:dict(bar=v['clock'][0],direction=v['clock'][1],entry_sha=v['clock'][2],grades=dict(dl=v['grades']['close'])) for k,v in bank.items()}
    @lru_cache(None)
    def models(ids):
        windows={}; mats={}
        for j in ids:
            r=reg[j];a,b=r['left'],r['end'];side=r['given']['side']
            windows[j]=a,b,side
            for e in cutoffs(a,b,True):
                mats[j,e]=frame(src[str(j)]['bars'],side,e)
        return fit(ids,mats,windows,False),fit(ids,mats,windows,True),fit_matched(ids,windows,mats)[0]
    out={}
    for k,m in meta.items():
        n=m['n'];b=base[k];cl=[b['bar'],b['direction'],b['entry_sha']];at,s,sha=cl
        ds=src[k];ctx=Context.freeze(ds,at,s);bars=ctx.dataset['bars']
        assert digest(ds)==m['sha'] and digest(ctx.dataset)==sha
        ls=lengths(spans,n,cl)
        out[k]=z=dict(clock=cl,lengths=ls,prior=b['grades']['dl'],arms=dict.fromkeys(('consensus','body','wick'),b['grades']['dl']))
        if expanded:
            z['arms']=dict.fromkeys(('four_exact','four_each','all_exact','all_each'),b['grades']['dl'])
        if b['grades']['dl']!='S' or (not expanded and (not ls or min(ls)<90)):continue
        u,v=multi[k],matched[k];ids=tuple(u['training'])
        assert list(ids)==v['training'] and all(meta[str(j)]['split']=='development' and meta[str(j)]['cluster']!=m['cluster'] and meta[str(j)]['symbol']!=m['symbol'] for j in ids)
        cached=cl==u['clock']==v['clock']
        reuse=filled.get(k,{})
        if cl==reuse.get('clock') and 'medians' in reuse:
            end=reuse['end'];medians=reuse['medians']
        elif cached:
            end=u['end'];assert end==v['end']
            medians=[x['median'] for x in [*u['arms'].values(),v]]
        else:
            d=docs[k];o=starts[k];idx=next((i for i,c in enumerate(d['coords']) if c[:2]==[at,s]),None)
            assert digest(d['coords'])==o['coords_sha'] and d['market_sha']==o['sha']==m['sha']
            from scripts.v3_benchmark.v3_entry_events import measure_entry
            end=at-int(measure_entry(bars,s)['proposal_bars'])
            if idx is not None:assert end==o['start'][idx]-1
            heads=models(ids)
            # Reproduce all three archived estimates before using the heads on a different prefix.
            for ll,rec,head in [(u['clock'],u['arms']['endpoint'],heads[0]),(u['clock'],u['arms']['multiple'],heads[1]),(v['clock'],v,heads[2])]:
                oldend=u['end'] if rec is not v else v['end']
                raw=estimate(head,frame(ds['bars'],ll[1],oldend))
                assert raw['median']==rec['median'] and raw['mode']==rec['mode'] and np.isclose(raw['prob_long'],rec['prob_long'],rtol=0,atol=1e-12)
            medians=[estimate(head,frame(bars,s,end))['median'] for head in heads]
        assert end<at
        z.update(cached=cached,end=end,medians=medians)
        if expanded:
            readings=[check(bars,end,left) for left in medians]
            z['evidence_by_start']=readings
            if all(ev and ev['body']['apart'] for ev in readings):
                z['arms']['all_each']='C'
                if len(set(medians))==1:z['arms']['all_exact']='C'
                if ls and min(ls)>=90:
                    z['arms']['four_each']='C'
                    if len(set(medians))==1:z['arms']['four_exact']='C'
            continue
        if len(set(medians))!=1 or not 0<end-medians[0]+1<90:continue
        e=check(bars,end,medians[0]);z['evidence']=e;z['arms']['consensus']='C'
        for name,ev in e.items():
            if ev['apart']:z['arms'][name]='C'
    save(prefix+'市场输出.json' if expanded else '完整180例四窗与短窗起点收盘意见.json',out)
    counts=defaultdict(Counter);changes=defaultdict(list)
    for k,z in out.items():
        r=refs[k];m=meta[k];same=z['clock']==r['target']
        for name,g in z['arms'].items():
            before=same and z['prior']==r['expected'];after=same and g==r['expected']
            for split in ('all',m['split']):
                counts[name+'/'+split].update(n=1,before=before,after=after,gain=after and not before,loss=before and not after)
            if before!=after:changes[name+'/'+m['split']+('/gain' if after else '/loss')].append(m['n'])
    save(prefix+'逐例得失.json' if expanded else '短窗起点跨出来路的自动DL逐例得失.json',dict(counts=counts,changes=changes))
    print(dict(counts),dict(changes),flush=True)


if __name__=='__main__':
    import sys
    with threadpool_limits(limits=2):run('--expanded' in sys.argv,'--given' in sys.argv)
