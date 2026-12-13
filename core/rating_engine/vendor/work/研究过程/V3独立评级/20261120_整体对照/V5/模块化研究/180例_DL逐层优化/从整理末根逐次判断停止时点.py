from collections import Counter,defaultdict
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from 核验自动DL import Context,HERE,ROOT,STUDY,digest,read,save


def facts(bars,end,side):
    s=1 if side=='long' else -1
    o,c=s*np.array([b['Open'] for b in bars]),s*np.array([b['Close'] for b in bars])
    upper,lower=[s*np.array([b[k] for b in bars]) for k in (('High','Low') if s==1 else ('Low','High'))]
    hist=slice(end-90,end)
    assert end>=90
    scale=float((upper[hist]-lower[hist]).mean())
    scale=max(scale,np.finfo(float).eps*max(1.,abs(c[end])))
    edge=float(upper[hist].max());inner=float(np.quantile(upper[hist],.9))
    i=np.arange(end,len(c));close=c[i]
    readings=[(close-o[i])/scale,(o[i]-c[i-1])/scale,(upper[i]-lower[i])/scale,
              (o[i]-edge)/scale,(close-edge)/scale,(close-inner)/scale,
              (np.maximum.accumulate(close)-edge)/scale,(close-c[end])/scale]
    return np.column_stack([np.log1p(i-end),np.log1p(len(c)-1-i),i==end,i==len(c)-1,
                            *(np.sign(x)*np.log1p(np.abs(x)) for x in readings)])


def fit(ids,matrices,offsets,arm):
    xs=[];ys=[];ws=[]
    for j in ids:
        m=matrices[j];pos=offsets[j]
        if arm=='首次停止':
            m=m[:pos+1]
            # Terminal stopping is forced at prediction. Its likelihood has no fitted hazard.
            if pos==len(matrices[j])-1:m=m[:-1]
        elif len(m)==1:
            continue
        if not len(m):continue
        y=np.arange(len(m))==pos
        if arm=='首次停止':w=np.ones(len(m))
        else:w=np.where(y,1.,1./(len(m)-1))
        xs.append(m);ys.append(y);ws.append(w)
    x=np.vstack(xs);y=np.concatenate(ys);w=np.concatenate(ws)
    w*=2*len(ids)/w.sum()
    scaler=StandardScaler().fit(x,sample_weight=w)
    head=LogisticRegression(max_iter=2000).fit(scaler.transform(x),y,sample_weight=w)
    return scaler,head


def select(x,model,arm):
    sc,head=model;logits=head.decision_function(sc.transform(x))
    if arm=='直接排序':return int(np.argmax(logits))
    log_survival=-np.logaddexp(0,logits[:-1])
    log_hazard=-np.logaddexp(0,-logits[:-1])
    scores=np.r_[0,np.cumsum(log_survival)]+np.r_[log_hazard,0]
    assert np.isclose(np.exp(scores).sum(),1)
    return int(np.argmax(scores))


def main():
    meta={r['n']:r for r in read(HERE/'正式180例清单.json')}
    ref={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    old=read(ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows']
    ends={r['n']:r['end'] for r in old if r['n'] in meta}
    ends.update({int(k):v['end'] for k,v in read(HERE/'表外二十六例整理计数右端.json').items() if v['end'] is not None})
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    earlier=read(HERE/'整理末根两步定位的市场选择.json')
    folds=read(HERE/'全收线仅行情选择与训练来源.json')['evidence']
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    start=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    base=read(HERE/'跨日无实体候选完整180例.json')
    x={};offsets={};cases={};heads={};out={};given={}
    for n,m in meta.items():
        k=str(n);ds=src[k];d=docs[k];o=start[k];b=base[k];t,s=b['bar'],b['direction']
        assert digest(ds)==m['sha']==d['market_sha']==o['sha'] and digest(d['coords'])==o['coords_sha']
        assert digest(Context.freeze(ds,t,s).dataset)==b['entry_sha']
        i=next(i for i,pt in enumerate(d['coords']) if pt[:2]==[t,s])
        cases[n]=dict(old=(t,s),local=(o['start'][i]-1,s),free=tuple(earlier[k]['learned_end']))
        if n in ends:
            at,side,sha=ref[n]['target'];assert digest(Context.freeze(ds,at,side).dataset)==sha
            offsets[n]=at-ends[n];x[n]=facts(ds['bars'],ends[n],side)
            assert 0<=offsets[n]<len(x[n])
    for n,m in meta.items():
        k=str(n);c=cases[n];train=tuple(j for j in folds[k]['training'] if j in ends)
        assert all(meta[j]['split']=='development' and meta[j]['symbol']!=m['symbol'] and meta[j]['cluster']!=m['cluster'] for j in train)
        out[k]={}
        for arm in ('直接排序','首次停止'):
            key=train,arm
            if key not in heads:heads[key]=fit(train,x,offsets,arm)
            model=heads[key];picks={}
            for mode in ('local','free'):
                e,s=c[mode]
                picks[mode]=(e+select(facts(src[k]['bars'],e,s),model,arm),s)
            picks['consensus']=picks['free'] if c['local']==c['free'] else c['old']
            out[k][arm]=dict(training=train,picks=picks)
    save('首次停止的独立市场选择.json',out)
    stats=defaultdict(Counter);changes=defaultdict(list)
    for n,m in meta.items():
        k=str(n);r=ref[n];t,s,sha=r['target'];target=t,s
        old=cases[n]['old']==target and r['grade_hit']
        if n in ends:given[k]={}
        for arm,z in out[k].items():
            picks=dict(z['picks'])
            if n in ends:
                offset=select(x[n],heads[tuple(z['training']),arm],arm)
                picks['given']=given[k][arm]=(ends[n]+offset,s)
            for mode,p in picks.items():
                aligned=p==target;hit=aligned and r['grade_hit']
                for split in ('all',m['split']):
                    stats[arm+'/'+mode+'/'+split].update(n=1,entry=aligned,dl=hit,old=old,
                        gain=hit and not old,loss=old and not hit)
                if mode!='given' and hit!=old:changes[arm+'/'+mode+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    save('首次停止的条件及自动DL得失.json',dict(counts=stats,changes=changes,given=given))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')})


if __name__=='__main__':
    with threadpool_limits(limits=2):
        main()
