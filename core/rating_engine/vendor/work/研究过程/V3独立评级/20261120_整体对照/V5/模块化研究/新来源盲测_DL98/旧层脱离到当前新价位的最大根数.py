from collections import Counter,defaultdict
from functools import lru_cache
import json
import numpy as np
from 研究范围 import H,STUDY,OUT,MARKET,scope,Context,digest
from 同区往返的源外技术验证 import measure_entry,read

def visits(h,l,c,a,b,edge,u,rad):
    lower=edge-rad*u;upper=edge+rad*u;ready=touched=None;events=[]
    for i in range(a,b+1):
        if touched is not None:
            if c[i]>upper+u:ready=touched=None
            elif c[i]<lower-u:
                events.append((ready,touched,i));ready=i;touched=None
        elif ready is not None and h[i]>=lower and l[i]<=upper:
            if c[i]<=upper+u:touched=i
            else:ready=None
        elif c[i]<lower-u:ready=i
        elif l[i]>upper:ready=None
    return events

def market_resets(bars,t,side,end):
    h,l,o,c=np.array([[b[k] for b in bars[:t+1]] for k in ('High','Low','Open','Close')])
    sg=1 if side=='long' else -1
    quote=float(np.quantile(h[t-90:t],.9) if sg==1 else np.quantile(l[t-90:t],.1))
    prev=np.r_[c[0],c[:-1]];tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))
    report=defaultdict(list)
    for j in range(max(90,end-88),end):
        u=max(np.median(tr[j-32:j]),1e-10);a=max(0,j-180)
        for s in (1,-1):
            hi,lo=(h,l) if s==1 else (-l,-h);op=s*o;cl=s*c
            edge=float(np.quantile(hi[j-90:j],.90))
            if s*quote-edge<2*u:continue
            if not (op[j]<=edge and cl[j]>edge and cl[j+1]>edge):continue
            back=cl[j:end+1]<edge-u
            if np.any(back[:-1]&back[1:]):continue
            for rad in (.25,.5,.75):
                ev=visits(hi,lo,cl,a,j-1,edge,u,rad)
                if len(ev)<2:continue
                wide=ev[-1][1]-ev[0][1]+1>=90
                # Check the current level in its own assessment direction, independent of the direction of migration.
                hi2,lo2=(h,l) if sg==1 else (-l,-h)
                conflicts=visits(hi2,lo2,sg*c,a,j-1,sg*quote,u,rad)
                report[str(rad)].append(dict(j=j,side=s,old=s*edge,new=quote,wide=wide,prior_current=bool(conflicts),elapsed=end-j+1))
    return dict(report)

def main():
    meta=scope('development');ds=read(MARKET);baseline=read(H/'九十根边界反收后完整180例.json')
    refs={r['n']:r for r in read(STUDY/'full-visits-cells.json') if r['dim']=='dl'}
    given_old=read(H/'九十根边界继续下落后反收市场输出.json')
    support=read(OUT/'真实同价反应覆盖九十根的诊断与自动分数.json')['rows']
    stats=defaultdict(Counter);output=defaultdict(dict)
    for m in meta:
        n=m['n'];k=str(n);d=ds[k];r=refs[n];p=baseline[k];assert digest(d)==m['sha']
        @lru_cache(None)
        def run(t,s):
            ctx=Context.freeze(d,t,s);end=t-int(measure_entry(ctx.dataset['bars'],s)['proposal_bars'])
            return market_resets(ctx.dataset['bars'],t,s,end)
        same=(r['at'],r['side'],r['input_sha'])==(p['bar'],p['direction'],p['entry_sha'])
        for name,t,s,old in [('given',r['at'],r['side'],given_old[k]['given']['arms']['retest']),('auto',p['bar'],p['direction'],p['grades']['dl'])]:
            record=run(t,s);output[k][name]=record;truth=r['reference'];aligned=same or name=='given'
            was=aligned and old==truth
            for rad in ('0.25','0.5','0.75'):
                ev=record.get(rad,[])
                for arm,eligible in [('two',ev),('span',[e for e in ev if e['wide']]),('distinct',[e for e in ev if e['wide'] and not e['prior_current']])]:
                    key=f'{name}/{rad}/{arm}';active=bool(eligible)
                    stats[key+'/'+truth].update(n=1,trigger=active)
                    now=aligned and ('C' if active else old)==truth
                    stats[key+'/score'].update(n=1,after=now,gain=now and not was,loss=was and not now)
                    if name=='auto':
                        yes=support[k]['auto/market/'+rad]['between']
                        grade=old if active==yes else ('C' if active else 'S')
                        now=aligned and grade==truth
                        stats[key+'/combined'].update(n=1,after=now,gain=now and not was,loss=was and not now,conflicts=yes and active)
    (OUT/'不同旧层已脱离的短窗证据与独立得失.json').write_text(json.dumps(dict(stats=stats,rows=output),ensure_ascii=False,indent=1))
    print({k:dict(v) for k,v in stats.items() if k.startswith('auto/0.5/')})
if __name__=='__main__':main()
