from collections import Counter,defaultdict
from 同一价位持续试探的历史实价与机选窗对照 import historical_evidence,measure_entry
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save
from v3_entry_benchmark import features


def quotes(bars,t,s,end):
    if t<97:return []
    closes=bars[:t+1]
    _,starts=features(closes,s,None)
    spans={'selected_structure':None}
    spans.update({f'balance_envelope_{length}':[int(a),t-1] for length,a in zip((32,64,96),starts)})
    record=historical_evidence(closes,s,spans,None,end)
    return sorted({p['band'][0] for z in record.values() for p in z['quote']})


def run():
    meta={str(m['n']):m for m in read(HERE/'正式180例清单.json')}
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    base=read(HERE/'历史实价持续试探后完整180例.json');prior=read(HERE/'四种父窗内历史报价的同价足长证据.json')
    out={}
    for k,m in meta.items():
        b=base[k];ds=src[k];t,s,sha=b['bar'],b['direction'],b['entry_sha'];old=[t,s,sha]
        ctx=Context.freeze(ds,t,s);assert digest(ctx.dataset)==sha and digest(ds)==m['sha']
        bars=ctx.dataset['bars'];a=t+1-int(measure_entry(bars,s)['proposal_bars'])
        p=prior[k]['auto'];assert p['clock']==old
        released=p['prior']=='C' and p['arms']['all/quote']=='S'
        levels={j:quotes(bars,j,s,a-1) for j in range(a,t+1)}
        earliest=next((j for j in range(a,t) if levels[j]),None);sgn=1 if s=='long' else -1
        ordered=bool(earliest is not None and levels[t] and max(sgn*v for v in levels[earliest])<min(sgn*v for v in levels[t]))
        picks={}
        for arm,flag in [('first',earliest is not None),('two',ordered),('released_two',released and ordered)]:
            at=earliest if flag else t
            picks[arm]=[at,s,digest(Context.freeze(ds,at,s).dataset)]
        out[k]=dict(old=old,start=a,levels=levels,released=released,picks=picks)
    save('同次启动逐根触及足长报价的市场选择.json',out)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    stats=defaultdict(Counter);changes=defaultdict(list)
    for k,m in meta.items():
        z=out[k];r=refs[k];truth=r['target'];ok=prior[k]['given']['arms']['all/quote']==r['expected'];before=ok and z['old']==truth
        for arm,cl in z['picks'].items():
            after=ok and cl==truth
            for group in ('all',m['split']):
                stats[arm+'/'+group].update(n=1,before=before,after=after,entry=cl==truth,gain=after and not before,loss=before and not after,changed=z['old']!=cl)
            if before!=after:changes[arm+'/'+m['split']+('/gain' if after else '/loss')].append(m['n'])
    save('首次足长报价与更外一道报价的严格DL得失.json',dict(counts=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')},dict(changes))

if __name__=='__main__':run()
