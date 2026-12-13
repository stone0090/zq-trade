"""独立比较先扫过区间另一侧、随后在一根内反穿的事件，使用冻结菜单。"""
from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save
from 核验162例阶段目标与逐层实绩 import clock


def proposals(bars,t,s,coords):
    sign=1 if s=='long' else -1
    hi,lo=('High','Low') if sign==1 else ('Low','High')
    o,h,l,c=([sign*b[key] for b in bars] for key in ('Open',hi,lo,'Close'))
    selected=next((p for p in coords if p[:2]==[t,s]),None)
    if t==0 or selected is None:return {},[]
    gaps={'any':True,'gap':o[t]>h[t-1],'outside':o[t]>h[t-1] and l[t]>sign*selected[2]}
    menu=[]
    for i,side,*_ in coords:
        if side!=s or not max(90,t-90)<=i<t or c[i]<=o[i]:continue
        if min(l[i+1:t+1])<=l[i] or c[t]<=h[i]:continue
        j=i-1
        while j>=max(0,i-90) and l[i]<l[j] and c[i]>h[j]:j-=1
        width=i-1-j
        if width:menu.append((width,i))
    picks={}
    for gate,ok in gaps.items():
        for w in (4,8,16,32):
            hits=[p for p in menu if p[0]>=w] if ok else []
            picks[f'{gate}/{w}']=max(hits)[1] if hits else t
    return picks,menu


def test(base_name, filename, choose):
    meta=read(HERE/'正式180例清单.json');base=read(HERE/base_name)
    ds_all=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    out={}
    for m in meta:
        k=str(m['n']);ds=ds_all[k];d=docs[k];t,s,sha=clock(base[k])
        assert digest(ds)==m['sha']==d['market_sha'] and digest(Context.freeze(ds,t,s).dataset)==sha
        arms,detail=choose(ds['bars'],t,s,d['coords'])
        out[k]=dict(old=[t,s,sha],detail=detail,picks={name:[j,s,digest(Context.freeze(ds,j,s).dataset)] for name,j in arms.items()})
    save(filename+'市场输出.json',out)
    refs={str(x['n']):x for x in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    grades=read(HERE/'四种父窗内历史报价的同价足长证据.json')
    stats=defaultdict(Counter);diff=defaultdict(lambda:defaultdict(list))
    arms=sorted({arm for z in out.values() for arm in z['picks']})
    for m in meta:
        k=str(m['n']);z=out[k];target=refs[k]['target'];dl=grades[k]['given']['arms']['all/quote']==refs[k]['expected'];before=z['old']==target and dl
        for arm in arms:
            cl=z['picks'].get(arm,z['old']);after=cl==target and dl
            for scope in ['all',m['split']]:
                stats[arm+'/'+scope].update(n=1,correct=after,changed=cl!=z['old'],gain=after and not before,loss=before and not after)
            if cl!=z['old']:diff[arm]['changed'].append(m['n'])
            if before!=after:diff[arm]['gain' if after else 'loss'].append(m['n'])
    save(filename+'严格DL得失.json',dict(counts=stats,changes=diff))
    for arm in arms:print(arm,dict(stats[arm+'/all']),dict(diff[arm]) if stats[arm+'/all']['changed']<=8 else '')
    return out

if __name__=='__main__':
    test('完整突破与平价接力完整180例.json','先扫旧区间再实体反穿的强弱对照',proposals)
