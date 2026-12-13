from collections import Counter,defaultdict
from types import SimpleNamespace
from 核末根未过九十根外沿的真实下游 import HERE,ROOT,STUDY,Context,digest,read,save
from 逐次确认 import visits
import 同侧退回研究入口 as trips
from scripts.v3_benchmark.v3_entry_events import measure_entry


def measure(bars,at,side,span,band,end):
    if span is None or band is None:return dict(pairs=[],through=False)
    last=min(span[1],end);sgn=1 if side=='long' else -1
    far=max(sgn*x for x in band)
    tests=[v for v in visits(bars,band,last,side) if v['role']=='test' and v['start']>=span[0]]
    pairs=[]
    for i,a in enumerate(tests):
        left=a['last']
        if max(sgn*b['Close'] for b in bars[left:end+1])>far:continue
        for b in tests[i+1:]:
            if b['start']-left+1>=90:pairs.append([left,b['start']])
    z=bars[at]
    return dict(pairs=pairs,through=sgn*z['Open']<=far<sgn*z['Close'],band=band,span=span,end=end,tests=[v['start'] for v in tests])


def run():
    meta={str(m['n']):m for m in read(HERE/'正式180例清单.json')}
    source=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    base=read(HERE/'合并早次突破核短回试后完整180例.json')
    given=read(HERE/'给定入口扩展到各自短窗市场输出.json')
    reg=read(HERE/'早试价证据在154个登记窗口的独立检查.json')['rows']
    bands=read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    windows=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    out={};stats=defaultdict(Counter);changes=defaultdict(list)
    for k,m in meta.items():
        ds=source[k];assert digest(ds)==m['sha'];out[k]={}
        for mode in ('auto','given','registered'):
            if mode=='registered' and k not in reg:continue
            v=base[k];cl=[v['bar'],v['direction'],v['entry_sha']] if mode=='auto' else given[k]['clock']
            prior=v['grades']['dl'] if mode=='auto' else given[k]['arms']['four_exact']
            at,s,sha=cl;ctx=Context.freeze(ds,at,s);bars=ctx.dataset['bars'];key=f'{k}/{at}_{s}';assert digest(ctx.dataset)==sha
            end=reg[k]['end'] if mode=='registered' else at-int(measure_entry(bars,s)['proposal_bars'])
            if key in bands and key in windows:
                d=bands[key];w=windows[key];assert w['input_sha']==d['input_sha']==sha
                fact=measure(bars,at,s,w['roles']['spans']['selected_structure'],d['facts'].get('selected_band'),end)
                if fact['pairs']:fact['old_veto']=trips.assess(ctx,SimpleNamespace(**d))['veto']
            else:
                assert prior=='S' and mode=='auto'
                fact=dict(pairs=[],through=False,missing=True)
            arms={arm:'S' if fact['pairs'] and (arm=='interval' or fact['through']) else prior for arm in ('interval','trigger')}
            out[k][mode]=dict(clock=cl,prior=prior,fact=fact,arms=arms)
            r=refs[k];same=cl==r['target'];before=same and prior==r['expected']
            for arm,g in arms.items():
                hit=same and g==r['expected'];flag=bool(fact['pairs']) and (arm=='interval' or fact['through'])
                for split in ('all',m['split'],*(['outside'] if m['n']!=63 else [])):
                    stats[mode+'/'+arm+'/'+split].update(n=1,before=before,after=hit,changed=prior!=g,gain=hit and not before,loss=before and not hit,
                                                          long=r['expected']=='S',pos=flag and r['expected']=='S',neg=flag and r['expected']=='C')
                if hit!=before:changes[mode+'/'+arm+'/'+m['split']+('/gain' if hit else '/loss')].append(m['n'])
    save('独立跨九十根同价试探的全文行情证据.json',out)
    save('独立同价试探的实际DL及登记窗正反结果.json',dict(counts=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')},dict(changes))

if __name__=='__main__':run()
