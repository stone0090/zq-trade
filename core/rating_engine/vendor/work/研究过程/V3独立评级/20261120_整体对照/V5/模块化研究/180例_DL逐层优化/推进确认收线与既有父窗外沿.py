from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def crossed(bars,side,start,stop,level):
    s=1 if side=='long' else -1
    return (all(s*bars[j]['Close']<=s*level for j in range(start,stop))
            and s*bars[stop]['Open']<=s*level<s*bars[stop]['Close'])


def main():
    meta=read(HERE/'正式180例清单.json');base=read(HERE/'同一启动三票换选的完整180例.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json');archive=read(HERE/'持续位移的事件与源外选择.json')
    windows=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    out={}
    for m in meta:
        n=m['n'];k=str(n);p=base[k];ds=src[k];bars=ds['bars'];t=p['bar'];s=p['direction'];sha=p['entry_sha']
        assert digest(ds)==m['sha'] and digest(Context.freeze(ds,t,s).dataset)==sha
        events=[v for v in archive[k]['arms']['sum']['events'] if v[3]==s and v[2]==t and v[1]>t]
        assert len(events)<=1
        times={a:t for a in ('alarm','fixed90','parent')};v={}
        if events:
            start,stop,peak,side,*_=events[0]
            times['alarm']=stop;levels={};span=None
            win=windows.get(f'{n}/{t}_{s}')
            if win:
                assert win['input_sha']==sha
                span=win['roles']['spans']['selected_structure']
            for arm,lo,hi in [('fixed90',start-90,start-1),('parent',span[0] if span else None,min(start-1,span[1]) if span else None)]:
                if lo is None or hi is None or not 0<=lo<=hi<t:continue
                key='High' if s=='long' else 'Low'
                level=(max if s=='long' else min)(b[key] for b in bars[lo:hi+1]);levels[arm]=dict(lo=lo,hi=hi,price=level)
                if crossed(bars,s,t,stop,level):times[arm]=stop
            v=dict(start=start,alarm=stop,peak=peak,levels=levels)
        out[k]=dict(base=[t,s,sha],event=v,picks={arm:[j,s,digest(Context.freeze(ds,j,s).dataset)] for arm,j in times.items()})
    save('累计推进确认和父结构外沿的市场选择.json',out)
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']};stats=defaultdict(Counter);changes=defaultdict(list)
    for m in meta:
        n=m['n'];k=str(n);z=out[k];r=refs[n];old=z['base']==r['target'] and r['grade_hit']
        for arm,pt in z['picks'].items():
            aligned=pt==r['target'];hit=aligned and r['grade_hit']
            for g in ('all',m['split'],*(['非设计/'+m['split']] if n not in (127,99,18,174,58) else [])):
                stats[arm+'/'+g].update(n=1,old=old,dl=hit,entry=aligned,eligible=bool(z['event']),changed=pt!=z['base'],
                                         parent_missing=bool(z['event']) and 'parent' not in z['event']['levels'])
            if hit!=old:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    save('累计推进核外沿的严格DL得失.json',dict(counts=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print(dict(changes))


if __name__=='__main__':main()
