from collections import Counter,defaultdict
import json
import numpy as np
from 研究范围 import H,OUT,STUDY,MARKET,scope,Context,digest
from 同区往返的源外技术验证 import read

def responses(bars,side,end,wide,narrow,band,radius):
    sign=1 if side=='long' else -1
    h,l,c=(sign*np.array([[b[k] for b in bars[:end+1]] for k in ('High','Low','Close')]))
    h,l=np.maximum(h,l),np.minimum(h,l)
    prev=np.r_[c[0],c[:-1]]
    unit=float(np.median(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))[-32:]))
    if unit<=0:return None
    lower,upper=sorted([sign*q for q in band]);lower-=radius*unit;upper+=radius*unit
    def count(first,last):
        ready=touch=None;events=[]
        for i in range(first,last+1):
            if touch is not None:
                if c[i]>upper+unit:ready=touch=None
                elif c[i]<lower-unit:
                    events.append([ready,touch,i]);ready=i;touch=None
            elif ready is not None and h[i]>=lower and l[i]<=upper:
                if c[i]<=upper+unit:touch=i
                else:ready=None
            elif c[i]<lower-unit:ready=i
            elif l[i]>upper:ready=None
        return events
    return dict(early=count(wide,narrow-1),late=count(narrow,end),band=list(band),unit=unit)

def main():
    meta=scope('development');markets=read(MARKET);base=read(H/'九十根边界反收后完整180例.json')
    menus=read(H.parent/'当前定位覆盖与排序复核/sealed_market_choices.json')
    prices=read(OUT/'突破对象在开发集的独立位置核验.json')['rows']
    manual=read(OUT/'同一现行原注双窗对的市场判别.json')['evidence'];machine=read(OUT/'一宽一窄两个市场起点的可达性与严格DL.json')['rows']
    refs={r['n']:r for r in read(STUDY/'full-visits-cells.json') if r['dim']=='dl'}
    counts=defaultdict(Counter);rows=defaultdict(dict)
    for m in meta:
        n=m['n'];k=str(n);ds=markets[k];p=base[k];r=refs[n];menu=menus[k];example=manual.get(k)
        assert digest(ds)==m['sha']==menu['market_sha']
        for view in ('given','auto'):
            if view=='given':
                if not example or example['kind']!='直接':continue
                t,s=r['at'],r['side'];lo,hi=sorted((example['chosen'],example['other']));end=example['end']
            else:
                t,s=p['bar'],p['direction'];z=machine[k]['both']['auto'];lo,hi=z['points'];end=z['end']
            ref=(r['at'],r['side'],r['input_sha']);aligned=(t,s,digest(Context.freeze(ds,t,s).dataset))==ref
            coord=next((a for a in menu['coords'] if a[:2]==[t,s]),None)
            bands=dict(market=[coord[2],coord[2]] if coord is not None and coord[2] is not None else None)
            if view=='given' and k in prices:bands['specified']=prices[k]['price']
            for which,band in bands.items():
                for rad in (.25,.5,.75):
                    ev=responses(ds['bars'],s,end,lo,hi,band,rad) if band is not None and lo is not None and hi is not None else None
                    yes=bool(ev and ev['early'] and ev['late']);name=f'{view}/{which}/{rad}';truth=r['reference']=='S'
                    rows[k][name]=ev
                    stats=counts[name+'/'+r['reference']]
                    stats.update(n=1,available=ev is not None,early=bool(ev and ev['early']),late=bool(ev and ev['late']),both=yes)
                    if view=='auto':
                        before=aligned and (p['grades']['dl']=='S')==truth;new='S' if yes else p['grades']['dl']
                        after=aligned and (new=='S')==truth
                        counts[name+'/strict'].update(n=1,strict=after,gain=after and not before,loss=before and not after)
    (OUT/'宽窗早段与窄窗共有段的实际价位往返.json').write_text(json.dumps(dict(counts=counts,rows=rows),ensure_ascii=False,indent=1))
    print({k:dict(v) for k,v in counts.items() if '/0.5/' in k or k.endswith('/strict')})
if __name__=='__main__':main()
