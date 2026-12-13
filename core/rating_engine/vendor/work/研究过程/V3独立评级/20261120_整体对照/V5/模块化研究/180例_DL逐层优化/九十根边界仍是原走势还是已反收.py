from collections import Counter,defaultdict
from 独立核跨九十根同价试探到当前收线 import measure_entry
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save
from 核验162例阶段目标与逐层实绩 import clock


def observe(bars,s):
    sign=1 if s=='long' else -1;lo='Low' if sign==1 else 'High'
    l=[sign*z[lo] for z in bars];c=[sign*z['Close'] for z in bars]
    o=[sign*z['Open'] for z in bars]
    end=len(bars)-1-int(measure_entry(bars,s)['proposal_bars']);i=end-89
    if i<90:return {}
    prev=min(l[i-90:i])
    return dict(start=i,end=end,fresh=l[i]<prev,body=c[i]<prev,advance=c[i]<c[i-1] and c[i]<o[i],
                again=c[i+1]>c[i] and c[i+1]>o[i+1],same=l[i+1]==l[i],retest=l[i+1]<=l[i])


def main():
    meta=read(HERE/'正式180例清单.json');base=read(HERE/'双次突破间回测原低点完整180例.json')
    ds_all=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json');given=read(HERE/'四种父窗内历史报价的同价足长证据.json');out={}
    for m in meta:
        k=str(m['n']);ds=ds_all[k];assert digest(ds)==m['sha'];out[k]={}
        for mode in ('auto','given'):
            cl=clock(base[k]) if mode=='auto' else given[k]['given']['clock'];old=base[k]['grades']['dl'] if mode=='auto' else given[k]['given']['arms']['all/quote']
            t,s,sha=cl;ctx=Context.freeze(ds,t,s);assert digest(ctx.dataset)==sha
            ev=observe(ctx.dataset['bars'],s)
            arms={}
            for arm in ('fresh','body','retest','same'):
                flag=bool(ev) and ev['advance'] and ev['again'] and ev['fresh'] and (arm=='fresh' or ev['body']) and (arm not in ('same','retest') or ev[arm])
                arms[arm]='C' if flag else old
            out[k][mode]=dict(clock=cl,prior=old,evidence=ev,arms=arms)
    save('九十根边界继续下落后反收市场输出.json',out)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    stats=defaultdict(Counter);diff=defaultdict(lambda:defaultdict(list))
    for m in meta:
        k=str(m['n']);r=refs[k]
        for mode,z in out[k].items():
            for arm,v in z['arms'].items():
                same=list(z['clock'])==r['target'];before=same and z['prior']==r['expected'];after=same and v==r['expected']
                for group in ('all',m['split']):stats[mode+'/'+arm+'/'+group].update(n=1,correct=after,changed=v!=z['prior'],gain=after and not before,loss=before and not after)
                if before!=after:diff[mode+'/'+arm]['gain' if after else 'loss'].append(m['n'])
    save('九十根边界继续下落后反收分项得失.json',dict(counts=stats,changes=diff))
    for a,v in stats.items():
        if a.endswith('/all'):print(a,dict(v),dict(diff[a[:-4]]))
if __name__=='__main__':main()
