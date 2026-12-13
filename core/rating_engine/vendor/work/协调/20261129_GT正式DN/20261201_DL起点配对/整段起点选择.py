"""Decode a single monotone boundary from the entire sequence of price evidence."""
from collections import Counter
import importlib
import json
from pathlib import Path

import numpy as np
from scipy.special import logsumexp
from sklearn.model_selection import GroupKFold

source=importlib.import_module('起点前后配对')
HERE=Path(__file__).resolve().parent
BASE,FOLLOW,read=source.BASE,source.FOLLOW,source.read


def pools():
    examples,original=source.examples()
    actual={r['id']:r['dataset'] for r in read(BASE/'development-冻结输入.json')}
    aux_items=read(FOLLOW/'开发辅助图证冷算.json')['rows']
    after_b={r['symbol']:r for r in read(FOLLOW/'换层冷算验收.json')['rows'] if r['type']=='aux-develop'}
    aux_ds={r['prefix']['sha256']:r['prefix']['dataset'] for r in read(FOLLOW/'开发补充裸图输入.json')}
    from v3_entry_events import measure_entry
    for a in aux_items:
        ds=aux_ds[a['input_sha256']]
        auto=after_b.get(a['symbol'],{}).get('after',a['receipt']['candidate']['prediction'])
        t,s,e=source.points(auto)
        end=t-int(measure_entry(ds['bars'][:t+1],s)['proposal_bars'])
        ident=a['input_sha256']
        actual[ident]=ds
        original.append(dict(id=ident,group=ds['market']+'/'+ds['symbol'],market=ds['market'],
                       sample='aux',role='aux',prior=auto['grades']['dl'],aligned=(t+1,s,e)==
                       (a['bar'],a['side'],ident),truth=a['grade'],end=end,coords=[t,s,e]))
    new=read(HERE/'足长补证冷算.json')['rows']
    ds_of={r['prefix']['sha256']:r['prefix']['dataset'] for r in read(BASE/'平台补证候选.json')}
    for a in new:
        ds=ds_of[a['id']]
        actual[a['id']]=ds
        t,s,e=source.points(a['prediction'])
        original.append(dict(id=a['id'],group=ds['market']+'/'+ds['symbol'],market=ds['market'],
                        sample='aux',role='aux',prior=a['prediction']['grades']['dl'],
                        aligned=[t,s]==a['target'][:2] and e==a['id'],
                        truth=a['target'][2],end=a['end'],coords=[t,s,e]))
    probes=[]
    for x in original:
        m=source.arithmetic(actual[x['id']]['bars'],x['coords'][1])
        end=x['end']
        encoded=[]
        q0=end-89
        if q0<32:
            continue
        for q in sorted({*range(max(32,end-170),end-14,4),q0}):
            v=source.geometry(m,q,end)
            if v is not None:
                encoded.append((q,v))
        points={k:f for k,f in encoded}
        if q0 not in points:
            continue
        del_x={k:v for k,v in x.items() if k!='vector'}
        probes.append({**del_x,'grid':np.array(list(points)),
                       'inputs':np.stack(list(points.values()))})
    return source.interpolate(examples),probes


def decoder(p,points,bound):
    p=np.clip(p,.01,.99)
    # For a proposed start, the older part must be outside the adjustment;
    # the part leading to the launch must belong to it. Keep both open ends.
    before=np.r_[0,np.cumsum(np.log1p(-p))]
    after=np.r_[np.cumsum(np.log(p)[::-1])[::-1],0]
    scored=(before+after)/3  # Adjacent overlapping probes contribute correlated evidence.
    posterior=np.exp(scored-logsumexp(scored))
    split=np.r_[points,points[-1]+1]
    return int(split[np.argmax(posterior)]),float(posterior[split<=bound].sum())


def run():
    known,probes=pools()
    arms=[]
    for mode in ('market','group','aux-only'):
        if mode=='aux-only':
            groups=[{'aux'}]
        else:
            cohorts=sorted({p[mode] for p in known+probes})
            groups=[{x} for x in cohorts] if mode=='market' else [
                {cohorts[i] for i in idx} for _,idx in GroupKFold(6).split(cohorts,groups=cohorts)]
        for cols,axis in ((slice(0,1),'age'),(slice(1,None),'market-geometry')):
            predicted=[]
            for entities in groups:
                tests=[x for x in probes if (x['role'] in entities if mode=='aux-only' else x[mode] in entities)]
                fits=[x for x in known if (x['source']=='historical' if mode=='aux-only' else x[mode] not in entities)]
                x=np.stack([p['X'][cols] for p in fits])
                y=[p['y'] for p in fits]
                w=Counter(p['group'] for p in fits)
                weight=[1/w[p['group']] for p in fits]
                heads=[source.method(h).fit(x,y,sample_weight=weight) for h in ('extra-trees','hist')]
                for t in tests:
                    variants=[]
                    for head in heads:
                        m=t['inputs'][:,cols]
                        p=head.predict_proba(m)[:,1]
                        k=list(t['grid']).index(t['end']-89)
                        best,long=decoder(p,t['grid'],t['end']-89)
                        variants.append({'point':float(p[k]),'start':best,'sequence':long})
                    predicted.append(({k:v for k,v in t.items() if k not in ('grid','inputs')},variants))
            tab={'axis':axis,'mode':mode,'cases':len(predicted),'outcomes':{}}
            for view in ('point','sequence'):
                for cutoff in (.8,.9,.95):
                    count=Counter()
                    for p,heads in predicted:
                        if not p['aligned']:
                            continue
                        a,b=(k[view] for k in heads)
                        initial=p['prior']
                        grade='S' if min(a,b)>=cutoff else 'C' if max(a,b)<=1-cutoff else initial
                        role=p['role']
                        count[role+'/n']+=1
                        count[role+'/prior']+=initial==p['truth']
                        count[role+'/after']+=grade==p['truth']
                        if initial!=grade:
                            count[role+('/gain/' if grade==p['truth'] else '/loss/')+grade]+=1
                    tab['outcomes'][f'{view}/{cutoff}']=dict(count)
            print(tab,flush=True)
            arms.append({'summary':tab,'probes':predicted})
    with (HERE/'整段起点留出证据.json').open('x') as f:
        json.dump(arms,f,ensure_ascii=False,allow_nan=False,indent=2)


if __name__=='__main__':
    run()
