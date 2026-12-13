from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def observed(bars,t,s,coords):
    sign=1 if s=='long' else -1
    field='High' if sign==1 else 'Low';inverse='Low' if sign==1 else 'High'
    o,h,l,c=([sign*b[key] for b in bars] for key in ('Open',field,inverse,'Close'))
    n=len(c)
    if t<90:return {},[]
    edge=max(h[t-90:t]);future={};past=[]
    if c[t]>o[t] and h[t]<edge:
        failed=[];inside=False
        for j in range(t+1,min(t+90,n)):
            if c[j]<o[t]:break
            if c[j]>edge:
                if o[j]<=edge and failed:
                    future=dict(j=j,edge=sign*edge,failed=failed,held=min(c[j:])>edge)
                break
            if h[j]>edge:
                if not failed or inside:failed.append(j)
                inside=False
            elif h[j]<edge:inside=True
    for i,d in coords:
        if d!=s or i<max(90,t-89) or i>=t:continue
        old=max(h[i-90:i])
        if not o[i]<=old<c[i]:continue
        j=i+1
        while j<=t and c[j]>old:j+=1
        if j>t or j==i+1 or not (l[j-1]>old>h[j]) or max(c[j:t+1])>old:continue
        past.append(dict(i=i,returned=j,edge=sign*old,touch=h[t]>=old,stalled=c[t]<=o[t],flat=c[t]==o[t]))
    return future,past


def run():
    meta={str(m['n']):m for m in read(HERE/'正式180例清单.json')}
    ds_all=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    base=read(HERE/'影试外沿保持后完整180例.json');docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    out={}
    for k,m in meta.items():
        b=base[k];ds=ds_all[k];t,s,sha=b['bar'],b['direction'],b['entry_sha'];old=[t,s,sha]
        assert digest(ds)==m['sha']==docs[k]['market_sha'] and digest(Context.freeze(ds,t,s).dataset)==sha
        coords=[v[:2] for v in docs[k]['coords']];late,early=observed(ds['bars'],t,s,coords);picks={}
        for arm in ('one','two','two_held'):
            ok=bool(late) and (arm=='one' or len(late['failed'])>=2) and (arm!='two_held' or late['held'])
            j=late['j'] if ok else t
            picks[arm]=[j,s,digest(Context.freeze(ds,j,s).dataset)]
        for arm in ('gap','touch','touch_stalled','touch_flat'):
            options=[v['i'] for v in early if arm=='gap' or all(v[name] for name in arm.split('_'))]
            j=max(options,default=t)
            picks[arm]=[j,s,digest(Context.freeze(ds,j,s).dataset)]
        valid={tuple(picks[arm]) for arm in ('two_held','touch_stalled') if picks[arm]!=old}
        picks['combined']=list(next(iter(valid))) if len(valid)==1 else old
        out[k]=dict(old=old,picks=picks,future=late,past=early)
    save('双次影试与跳回外沿内的全库行情选点.json',out)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    g=read(HERE/'四种父窗内历史报价的同价足长证据.json');stats=defaultdict(Counter);delta=defaultdict(list)
    for k,m in meta.items():
        z=out[k];r=refs[k];truth=r['target'];ok=g[k]['given']['arms']['all/quote']==r['expected'];before=z['old']==truth and ok
        for arm,cl in z['picks'].items():
            after=cl==truth and ok
            for scope in ('all',m['split'],*(['outside'] if m['n'] not in (49,61) else [])):
                stats[arm+'/'+scope].update(n=1,before=before,after=after,changed=cl!=z['old'],entry=cl==truth,gain=after and not before,loss=before and not after)
            if after!=before:delta[arm+'/'+m['split']+('/gain' if after else '/loss')].append(m['n'])
    save('双次影试与跳回外沿内实际严格DL得失.json',dict(counts=stats,changes=delta))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')},dict(delta))
if __name__=='__main__':run()
