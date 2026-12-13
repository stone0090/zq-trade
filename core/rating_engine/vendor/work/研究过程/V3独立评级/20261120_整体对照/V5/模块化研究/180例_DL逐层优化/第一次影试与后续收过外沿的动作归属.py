from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save
from scripts.v3_benchmark.v3_entry_events import measure_entry


def pair(bars,a,s):
    if a<90:return None
    sign=1 if s=='long' else -1;hi='High' if sign==1 else 'Low'
    edge=max(sign*b[hi] for b in bars[a-90:a])
    op=sign*bars[a]['Open'];first=sign*bars[a]['Close']
    if not (op<first<=edge<sign*bars[a][hi]):return None
    retreated=False
    for j in range(a+1,min(len(bars),a+90)):
        b=bars[j];close=sign*b['Close']
        if close<op:break
        if close>edge:
            if sign*b['Open']>edge:return None
            return dict(first=a,cross=j,edge=sign*edge,adjacent=j==a+1,retreated=retreated,
                        held=all(sign*z['Close']>edge for z in bars[j:]),side=s)
        if sign*b[hi]<edge:retreated=True
    return None


def run():
    meta={str(x['n']):x for x in read(HERE/'正式180例清单.json')}
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    b=read(HERE/'同次启动首道足长报价完整180例.json');docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    starts=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    out={}
    for k,m in meta.items():
        ds=src[k];bars=ds['bars'];v=b[k];at,s,sha=v['bar'],v['direction'],v['entry_sha'];old=[at,s,sha]
        assert digest(ds)==m['sha']==docs[k]['market_sha']==starts[k]['sha'] and digest(Context.freeze(ds,at,s).dataset)==sha
        coords=docs[k]['coords'];assert digest(coords)==starts[k]['coords_sha']
        a=at-int(measure_entry(bars[:at+1],s)['proposal_bars'])+1
        seeds={(start,c[1]) for start,c in zip(starts[k]['start'],coords,strict=True)}|{(a,s)}
        menu=[p for j,side in sorted(seeds) if (p:=pair(bars,j,side)) is not None]
        associated=[p for p in menu if p['side']==s and p['first']==a]
        arms={}
        for arm in ('first','cross','stage','held_stage','held_adjacent','held_retreated'):
            preds=set()
            for p in associated:
                if arm.startswith('held') and not p['held']:continue
                if arm=='first':preds.add(a)
                elif arm=='cross':preds.add(p['cross'])
                elif p['adjacent'] and arm!='held_retreated':preds.add(a)
                elif p['retreated'] and arm!='held_adjacent':preds.add(p['cross'])
            t=next(iter(preds)) if len(preds)==1 else at
            arms[arm]=[t,s,digest(Context.freeze(ds,t,s).dataset)]
        out[k]=dict(old=old,start=a,menu=menu,picks=arms,matched=associated)
    save('首次影试与后来实体穿价的纯行情提案.json',out)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    g=read(HERE/'四种父窗内历史报价的同价足长证据.json');stats=defaultdict(Counter);delta=defaultdict(list);roles=defaultdict(Counter)
    for k,m in meta.items():
        z=out[k];r=refs[k];truth=r['target'];ok=g[k]['given']['arms']['all/quote']==r['expected']
        before=z['old']==truth and ok
        for group in ('all',m['split'],*(['outside'] if m['n'] not in (132,154) else [])):
            for p in z['menu']:
                if not p['held'] or not(p['adjacent'] or p['retreated']):continue
                role='first' if [p['first'],p['side']]==truth[:2] else 'cross' if [p['cross'],p['side']]==truth[:2] else 'other'
                roles[group+('/adjacent' if p['adjacent'] else '/retreated')].update([role])
            for arm,cl in z['picks'].items():
                after=ok and cl==truth;stats[arm+'/'+group].update(n=1,before=before,after=after,entry=cl==truth,changed=cl!=z['old'],gain=after and not before,loss=before and not after)
                if group==m['split'] and after!=before:delta[arm+'/'+group+('/gain' if after else '/loss')].append(m['n'])
    save('首次影试与后续收过外沿的全库得失.json',dict(counts=stats,changes=delta,roles=roles))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')},dict(delta),{k:dict(v) for k,v in roles.items() if k.startswith('outside')})
if __name__=='__main__':run()
