from collections import Counter,defaultdict
from 独立核跨九十根同价试探到当前收线 import HERE,ROOT,STUDY,Context,digest,read,save,visits


def coverage(bars,s,f):
    if not f['pairs']:return []
    events=[v for v in visits(bars,f['band'],min(f['end'],f['span'][1]),s)
            if v['role']=='test' and v['start']>=f['span'][0]]
    traces=[]
    for left,right in f['pairs']:
        ordered=[v for v in events if v['last']>=left]
        assert ordered[0]['last']==left and any(v['start']==right for v in ordered)
        gaps=[(a['last']+1,b['start']-1) for a,b in zip(ordered,ordered[1:])]
        gaps.append((ordered[-1]['last']+1,f['end']))
        largest=max(gaps,key=lambda q:q[1]-q[0])
        traces.append(dict(left=left,right=right,max_gap=largest[1]-largest[0]+1,position=largest))
    return traces


def run():
    meta={str(x['n']):x for x in read(HERE/'正式180例清单.json')}
    data=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    facts=read(HERE/'独立跨九十根同价试探的全文行情证据.json')
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    out={};stats=defaultdict(Counter);changes=defaultdict(list)
    for k,m in meta.items():
        out[k]={}
        for mode,z in facts[k].items():
            t,s,sha=z['clock'];ctx=Context.freeze(data[k],t,s);assert digest(ctx.dataset)==sha
            f=z['fact'];traces=coverage(ctx.dataset['bars'],s,f);chain=any(v['max_gap']<90 for v in traces)
            out[k][mode]=dict(clock=z['clock'],prior=z['prior'],gaps=traces,arms={})
            for arm,flag in [('continuous',chain),('through_continuous',chain and f['through'])]:
                prior=z['prior'];g='S' if flag else prior;out[k][mode]['arms'][arm]=g
                r=refs[k];same=z['clock']==r['target'];before=same and prior==r['expected'];after=same and g==r['expected']
                for group in ('all',m['split'],*(['outside'] if m['n'] not in (63,114) else [])):
                    stats[mode+'/'+arm+'/'+group].update(n=1,before=before,after=after,changed=g!=prior,gain=after and not before,loss=before and not after,
                        long=r['expected']=='S',short=r['expected']=='C',pos=flag and r['expected']=='S',neg=flag and r['expected']=='C')
                if after!=before:changes[mode+'/'+arm+'/'+m['split']+('/gain' if after else '/loss')].append(m['n'])
    save('连续同价试探到当前截止的市场输出.json',out)
    save('同价试探完整间隔的正反结果与DL得失.json',dict(counts=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')},dict(changes))
if __name__=='__main__':run()
