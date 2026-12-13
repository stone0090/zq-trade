from collections import Counter,defaultdict
import numpy as np
from scipy.special import softmax
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def frame(bars,side,end):
    s=1 if side=='long' else -1
    h,l,c,o=[s*np.asarray([b[k] for b in bars[:end+1]]) for k in ('High' if s==1 else 'Low','Low' if s==1 else 'High','Close','Open')]
    i=np.arange(len(c));prev=np.maximum(i-1,0)
    mid=(o+c)*.5;spread=h-l
    unit=max(float(np.mean(spread[-64:])),np.finfo(float).eps*max(1.,abs(c[-1])))
    cols=[(c-o)/unit,(o-c[prev])/unit,(mid-mid[-1])/unit,(mid-np.median(mid[-16:]))/unit]
    for w in (4,16,64):
        # Repeat boundary quotes only for summaries clipped by available history.
        def summary(v,op,before):
            pad=np.pad(v,(w-1,0) if before else (0,w-1),mode='edge')
            return op(np.lib.stride_tricks.sliding_window_view(pad,w),axis=1)
        old=np.maximum(i-w+1,0);last=np.minimum(i+w-1,end)
        left_high=summary(h,np.max,True);left_low=summary(l,np.min,True)
        right_high=summary(h,np.max,False);right_low=summary(l,np.min,False)
        cols.extend([(mid-mid[old])/unit,(mid[last]-mid)/unit,(l-left_low)/unit,(h-left_high)/unit,
                     (right_high-h)/unit,(right_low-l)/unit,
                     (np.minimum(right_high,np.max(h[-w:]))-np.maximum(right_low,np.min(l[-w:])))/unit])
    x=np.column_stack(cols)
    return np.sign(x)*np.log1p(np.abs(x))


def cutoffs(a,b,multiple):
    if not multiple:return [b]
    return sorted({a+int(round(p*(b-a))) for p in (.25,.5,.75,1.)})


def fit(ids,matrices,windows,multiple):
    x=[];y=[];weights=[]
    for j in ids:
        a,b,_=windows[j];stops=cutoffs(a,b,multiple)
        for t in stops:
            z=matrices[j,t];label=np.arange(len(z))==a
            assert label.sum()==1
            x.append(z);y.append(label)
            weights.append(np.where(label,1.,1./(len(z)-1))/len(stops))
    head=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=7,min_samples_leaf=15,l2_regularization=1,
                                       learning_rate=.1,early_stopping=False,random_state=0)
    return head.fit(np.vstack(x),np.concatenate(y),sample_weight=np.concatenate(weights))


def estimate(head,x):
    p=softmax(head.decision_function(x));end=len(x)-1
    med=int(np.searchsorted(p.cumsum(),.5));prob=float(p[:max(0,end-88)].sum())
    assert (end-med+1>=90)==(prob>=.5)
    return dict(median=med,mode=int(np.argmax(p)),prob_long=prob,letter='S' if prob>=.5 else 'C')


def main():
    meta={r['n']:r for r in read(HERE/'正式180例清单.json')}
    base=read(HERE/'同一启动三票换选的完整180例.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    reg={r['n']:r for r in read(ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows'] if r['n'] in meta}
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json');orig=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    folds=read(HERE/'全收线仅行情选择与训练来源.json')['evidence'];windows={};matrices={};heads={};out={};given={}
    for n,m in meta.items():
        k=str(n);ds=src[k];assert digest(ds)==m['sha']
        if n not in reg:continue
        r=reg[n];a,b=r['left'],r['end'];t,s,sha=refs[n]['target'];assert digest(Context.freeze(ds,t,s).dataset)==sha==r['given']['sha']
        assert {(v['start'],v['end']) for v in r['refs']}=={(a,b)} and (b-a+1>=90)==(refs[n]['expected']=='S')
        windows[n]=a,b,s
        for stop in cutoffs(a,b,True):matrices[n,stop]=frame(ds['bars'],s,stop)
    for n,m in meta.items():
        k=str(n);p=base[k];ds=src[k];at,s=p['bar'],p['direction'];ctx=Context.freeze(ds,at,s);sha=digest(ctx.dataset)
        assert sha==p['entry_sha'];d=docs[k];o=orig[k];assert digest(d['coords'])==o['coords_sha'] and d['market_sha']==o['sha']==m['sha']
        i=next(i for i,c in enumerate(d['coords']) if c[:2]==[at,s]);end=o['start'][i]-1
        assert end<at
        x=frame(ctx.dataset['bars'],s,end);np.testing.assert_allclose(x,frame(ds['bars'][:end+1],s,end))
        ids=tuple(j for j in folds[k]['training'] if j in reg)
        assert all(meta[j]['split']=='development' and meta[j]['cluster']!=m['cluster'] and meta[j]['symbol']!=m['symbol'] for j in ids)
        out[k]=dict(clock=[at,s,sha],end=end,base=p['grades']['dl'],training=ids,arms={})
        for arm,multi in [('endpoint',False),('multiple',True)]:
            if (ids,arm) not in heads:heads[ids,arm]=fit(ids,matrices,windows,multi)
            head=heads[ids,arm];pred=estimate(head,x);prob=pred['prob_long']
            pred['guard']=pred['letter'] if prob>=.9 or prob<=.1 else p['grades']['dl']
            out[k]['arms'][arm]=pred
            if n in reg:
                a,b,side=windows[n];row=estimate(head,matrices[n,b]);row['left_error']=abs(row['median']-a);row['pairs']={}
                for short,long in ((75,105),(89,90)):
                    if b-a+1>=long:
                        row['pairs'][str(short)]=[estimate(head,frame(ds['bars'],side,a+x-1))['letter'] for x in (short,long)]
                given.setdefault(k,{})[arm]=row
    save('多个截止学习同一起点的市场输出.json',out)
    stats=defaultdict(Counter);changes=defaultdict(list);err=defaultdict(list)
    for n,m in meta.items():
        k=str(n);r=refs[n];z=out[k];aligned=z['clock']==r['target'];old=aligned and z['base']==r['expected']
        for arm,v in z['arms'].items():
            for method in ('letter','guard'):
                hit=aligned and v[method]==r['expected']
                for split in ('all',m['split']):
                    stats[arm+'/'+method+'/'+split].update(n=1,dl=hit,old=old,changed=v[method]!=z['base'])
                if hit!=old:changes[arm+'/'+method+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
        for arm,v in given.get(k,{}).items():
            for split in ('all',m['split']):
                key=arm+'/given/'+split;err[key].append(v['left_error']);a=windows[n][0]
                stats[key].update(n=1,letter=v['letter']==r['expected'],median_exact=v['median']==a,mode_exact=v['mode']==a,
                                  short=r['expected']=='C',short_correct=v['letter']==r['expected']=='C')
                for age,pair in v['pairs'].items():stats[key].update({age:1,age+'_both':pair==['C','S']})
    save('多截止共同起点的独立评分与严格DL得失.json',dict(counts=stats,changes=changes,given=given,median_error={k:float(np.median(v)) for k,v in err.items()}))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print({k:v for k,v in changes.items() if '/guard/' in k})


if __name__=='__main__':
    with threadpool_limits(limits=2):main()
