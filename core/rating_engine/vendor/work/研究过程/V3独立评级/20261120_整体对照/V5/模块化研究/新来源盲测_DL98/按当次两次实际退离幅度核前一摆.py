from collections import Counter,defaultdict
from functools import lru_cache
import json
import numpy as np
from 研究范围 import H,OUT,MARKET,scope,Context,digest
from 同区往返的源外技术验证 import read,measure_entry
from 已完成摆动归属 import path
from 旧层脱离到当前新价位的最大根数 import visits

def proposal(bars,side):
    t=len(bars)-1;sign=1 if side=='long' else -1;end=t-int(measure_entry(bars,side)['proposal_bars'])
    if end<90:return {}
    h,l,c=np.array([[b[q]*sign for b in bars] for q in ('High','Low','Close')])
    h,l=np.maximum(h,l),np.minimum(h,l);edge=float(np.quantile(h[t-90:t],.9))
    prev=np.r_[c[0],c[:-1]];tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))
    unit=float(np.median(tr[end-31:end+1]));start=max(0,end-239)
    if unit<=0:return {}
    v=visits(h,l,c,start,end,edge,unit,.5)
    if len(v)<2:return {}
    earlier,later=v[-2:];x,y=earlier[1],later[1];floor=float(min(l[x:y+1]))
    if edge-floor<2*unit:return {}
    opposing=visits(-l,-h,-c,start,end,np.quantile(-l[t-90:t],.9),unit,.5)
    sizes=[(max(c[a:b+1])-c[b])/unit for _,a,b in (earlier,later)]
    result={}
    for name,size in zip(('first','second','center','fixed'),[*sizes,np.mean(sizes),2.]):
        if size<=0:
            result[name]=[]
            continue
        _,turn=path(bars,side,end,size);props=[]
        for a,b in zip(turn,turn[1:]):
            if not end-88<=b[0]<x or b[1]>=x:continue
            high,low=(a[0],b[0]) if a[2]>0 else (b[0],a[0])
            dh=(h[high]-edge)/unit;dl=(l[low]-floor)/unit
            if not ((dh>=2 and dl>=2) or (dh<=-2 and dl<=-2)):continue
            if any(ret<=b[1] for _,_,ret in v):continue
            if any(i[2]<=b[0]<j[0] and j[1]-i[1]+1>=90 for i in opposing for j in opposing):continue
            props.append([high,low])
        result[name]=props
    result['common']=[p for p in result['first'] if p in result['second']]
    return dict(sizes=sizes,options=result)

def main():
    meta=scope('development');market=read(MARKET);refs=read(OUT/'132图新旧不同入口的辅助参考登记.json')['rows']
    old=read(H/'九十根边界反收后完整180例.json');given=read(H/'九十根边界继续下落后反收市场输出.json')
    obs=read(OUT/'跨九十根的独立构件/开发留来源回执.json')['observations'];sgn=read(OUT/'给定入口固定两种价层证据的跨版本核验.json')['signals']
    aux=read(OUT/'同图另一实际时点的辅助核验.json')['rows']
    prev_fixed=read(OUT/'同一底部是否推翻短窗证据的实测.json')['stats']['auto/2.0/opposite/90']
    stats=defaultdict(Counter);rows=defaultdict(dict);changes=defaultdict(list)
    for m in meta:
        n=m['n'];k=str(n);ds=market[k];r=refs[k];inc=old[k];true=r['primary'];auto=[inc['bar'],inc['direction'],inc['entry_sha']]
        @lru_cache(None)
        def view(t,s,sha):
            ctx=Context.freeze(ds,t,s);assert digest(ctx.dataset)==sha
            return proposal(ctx.dataset['bars'],s)
        items=[('auto',auto,true['grade'],inc['grades']['dl'],obs[k]['supported'],auto==true['clock']),
               ('given',true['clock'],true['grade'],given[k]['given']['arms']['retest'],sgn[k]['s'],True)]
        for name in ('alternative','previous'):
            if f'{k}/{name}' in aux:
                z=aux[f'{k}/{name}']['pred'];items.append((name,r[name]['clock'],r[name]['grade'],z['prior'],z['s'],True))
        for name,pt,truth,base,long,align in items:
            res=view(*pt);rows[k][name]=res
            before=align and ('S' if long else base)==truth
            for arm in ('common','first','second','center','fixed'):
                short=bool(res.get('options',{}).get(arm,[]))
                b=base if long==short else 'S' if long else 'C';ok=align and b==truth
                key=f'{name}/{arm}';stats[key].update(n=1,before=before,after=ok,gain=ok and not before,loss=before and not ok,trigger=short)
                if before!=ok:changes[key].append(dict(n=n,source=m['cluster'],gain=ok))
    assert stats['auto/fixed']['after']==prev_fixed['after'] and stats['auto/fixed']['trigger']==prev_fixed['trigger']
    (OUT/'两次实际位移作尺度的开发和第二时点核验.json').write_text(json.dumps(dict(stats=stats,changes=changes,rows=rows),ensure_ascii=False,indent=1))
    print({k:dict(v) for k,v in stats.items() if 'common' in k or k.startswith('auto/')})
if __name__=='__main__':main()
