"""Learn same-adjustment membership from before/after anchor pairs.

Only development quotes and independently reviewed supplemental quotes enter
fitting. Every probe uses market prices through its own pre-launch endpoint.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'20261201_DL同段根数'
FOLLOW = HERE.parent/'20261201_DL多空证据'
ADDED = HERE.parent/'20261130_DL反例补样'
sys.path.insert(0, str(BASE))
from 冻结评测 import V5, points, expected
LEFT = V5/'模块化研究/DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json'


def read(path):
    return json.loads(path.read_bytes())


def arithmetic(bars, side):
    digits = np.asarray([[b[k] for k in ('Open','High','Low','Close')] for b in bars])
    o,h,l,c = digits.T
    if side=='short':
        o,h,l,c = -o,-l,-h,-c
    return np.column_stack((o,h,l,c))


def episodes(prices):
    """Consecutive touches become one event until there is actual separation."""
    result=[]
    pending=None
    for i,flag in enumerate(prices):
        if flag is not None and (pending is None or flag!=pending):
            result.append((i,flag))
            pending=flag
    return result


def geometry(matrix,q,end):
    if q<32 or end-q<15:
        return None
    raw=matrix[max(0,end-210):end+1]
    base=max(0,end-210)
    q=q-base
    if q<32:
        return None
    o,h,l,c=raw.T
    u=float(np.median((h-l)[-64:]))
    if u<=0:
        return None
    center=c[-1]
    o,h,l,c=(v-center for v in (o,h,l,c))
    o,h,l,c=(v/u for v in (o,h,l,c))
    body=(o+c)/2
    n=len(body)
    bf=[float(n-1-q)]  # Control and calibration only.
    for width in (12,24,48):
        a=max(0,q-width);b=min(n,q+width)
        pre=body[a:q]
        post=body[q:b]
        if min(len(pre),len(post))<8:
            return None
        z=np.array([abs(c[i]-o[i]) for i in range(a,b)])
        before=np.quantile(pre,[.1,.5,.9]);after=np.quantile(post,[.1,.5,.9])
        common=min(before[2],after[2])-max(before[0],after[0])
        union=max(before[2],after[2])-min(before[0],after[0])
        previous_travel=np.abs(np.diff(pre)).sum()
        future_travel=np.abs(np.diff(post)).sum()
        bf.extend([
            before[1]-after[1],common/max(1,union),
            float((pre[-1]-pre[0])/max(1,previous_travel)),
            float((post[-1]-post[0])/max(1,future_travel)),
            float(post[-1]-post[0]),float((z[q-a:]>1).mean()-(z[:q-a]>1).mean()),
            float(o[q]-c[q-1]),float(h[q]-l[q]),
        ])

    # The early body must have a relationship to the same future paid zone.
    # Use every sealed pre-launch bar for the comparison, including cycles
    # that make a local early or late sub-window unrepresentative.
    ref=body[q:]
    zlo,zhi=np.quantile(ref,[.15,.85])
    width=max(1,zhi-zlo)
    first=body[q:min(q+12,n)]
    recent=body[-20:]
    tails=np.array_split(ref,3)
    global_q25,global_q75=np.quantile(ref,[.25,.75])
    bf.extend([float((body[q]-global_q25)/width),float((body[q]-global_q75)/width),
               float(((first>=zlo)&(first<=zhi)).mean()),
               float((np.median(first)-np.median(recent))/width)])
    for off in (4,12,24):
        rest=body[q+off:] if n-q>off+5 else ref
        for extreme in (zlo,zhi):
            band=np.abs(rest-extreme)<=1
            visited=int(np.sum(band & np.r_[True,~band[:-1]]))
            bf.extend([float(band.mean()),visited/max(1,len(rest)/10)])
    # A briefly similar touch can occur inside a trend. Require separate
    # episodes and record the times on both rails.
    coded=[-1 if b<zlo else 1 if b>zhi else None for b in ref]
    e=episodes(coded)
    both=[i for i,s in e]
    bf.extend([len(e)/max(1,len(ref)/10),
               min(both,default=len(ref))/len(ref),
               max(both,default=0)/len(ref)])
    # Pivot-to-pivot shifts around the opening of the putative price zone.
    for extreme,sign in ((h,1),(l,-1)):
        x=sign*extreme
        pts=[i for i in range(max(2,q-24),min(n-2,q+35)) if
             x[i]>max(x[i-2],x[i-1]) and x[i]>=max(x[i+1],x[i+2])]
        older=[i for i in pts if i<q]
        newer=[i for i in pts if i>=q]
        a=older[-1] if older else max(0,q-12)
        b=newer[0] if newer else min(n-1,q+12)
        bf.extend([len(older)/10,len(newer)/10,float(x[b]-x[a]),float(x[b]-x[q])])
    return np.array(bf,dtype=float)


def case(ds, side):
    return ds['market']+'/'+ds['symbol'], arithmetic(ds['bars'],side)


def examples():
    data=read(BASE/'development-冻结输入.json')
    prior=read(BASE/'development-单因素门禁.json')['recomputed']
    newer=read(FOLLOW/'development-换层门禁验收.json')['actual']
    archive={x['given']['sha']:x for x in read(LEFT)['rows'] if x['split']=='development'}
    official={r['prefix']['sha256']:r for r in read(ADDED/'新增参考.json')['members'] if r['split']=='训练集'}
    aux={r['input_sha256']:r for r in read(FOLLOW/'开发辅助图证.json') if r['grade']}
    aux_ds={r['prefix']['sha256']:r['prefix']['dataset'] for r in read(FOLLOW/'开发补充裸图输入.json')}
    plus={r['input']:r for r in read(BASE/'足长候选冻结.json')['independent_positive_evidence']}
    scanned={r['prefix']['sha256']:r['prefix']['dataset'] for r in read(BASE/'平台补证候选.json')}
    examples=[]
    probes=[]
    for item in data:
        k=item['id']
        ds=item['dataset']
        obs=read(BASE/'development-实际结构'/f'{k}.json')
        target=obs['truth']
        p=(newer[k]['outcome'] if k in newer else prior.get(k,item['live']))['prediction']
        group,matrix=case(ds,p['direction'])
        end=obs['auto']['end']
        assert 0<=end<p['bar']
        vector=geometry(matrix,end-89,end) if end>=89 else None
        aligned=points(p)==expected(target)[:3]
        if vector is not None:
            probes.append(dict(id=k,group=group,market=ds['market'],
                               sample=item['sample'],vector=vector,role='registered',prior=p['grades']['dl'],
                               aligned=aligned,truth=target['reference'],end=end,
                               coords=list(points(p))))
        ref_sha=target['input_sha']
        group,matrix=case(ds,target['side'])
        if ref_sha in archive:
            old=archive[ref_sha]
            if (old['given']['at'],old['given']['side'])!=(target['at'],target['side']):
                continue
            end=min(target['at']-1,old['end'])
            possible=[r['start'] for r in old.get('refs',[]) if r['start']<=end]
            low=min([old['left'],*possible]);high=max([old['left'],*possible])
            if (end-low+1>=90)!=(end-high+1>=90):
                continue
            if (end-low+1>=90)!=(target['reference']=='S'):
                continue
            examples.append(dict(matrix=matrix,group=group,market=ds['market'],end=end,low=low,high=high,source='historical'))
        elif ref_sha in official:
            src=official[ref_sha]
            low,end=src['window']
            examples.append(dict(matrix=matrix,group=group,market=ds['market'],end=end,low=low,high=None,source='confirmed_short'))
    for key,r in aux.items():
        ds=aux_ds[key]
        group,matrix=case(ds,r['side'])
        a,end=(i-1 for i in r['conservative_window'])
        examples.append(dict(matrix=matrix,group=group,market=ds['market'],end=end,
                             low=a if r['grade']=='C' else None,high=a if r['grade']=='S' else None,
                             source='supplemental_pair'))
    for key,r in plus.items():
        ds=scanned[key]
        group,matrix=case(ds,r['side'])
        end=r['proof']['end']
        # These manual S witnesses only establish the last 90 belong.
        examples.append(dict(matrix=matrix,group=group,market=ds['market'],end=end,
                             low=None,high=end-89,source='supplemental_positive'))
    return examples,probes


def interpolate(examples):
    output=[]
    for row in examples:
        matrix,end=row['matrix'],row['end']
        left,right=row['low'],row['high']
        # Leave multiple bars around the reference boundary unlabeled. A
        # negative only means still in the earlier move; an S bound only
        # certifies membership after its independently justified start.
        neg=[left-k for k in (24,16,10,6)] if left is not None else []
        pos=[right+k for k in (5,10,16,24)] if right is not None else []
        for kind,qs in (('pre-run',neg),('in-balance',pos)):
            coords=[q for q in qs if 32<=q<=end-15]
            for q in coords:
                f=geometry(matrix,q,end)
                if f is not None:
                    output.append({**{k:row[k] for k in ('group','market','source')},
                                   'q':q,'X':f,'y':kind=='in-balance'})
    return output


def method(name):
    if name=='extra-trees':
        return ExtraTreesClassifier(random_state=611, n_estimators=150, min_samples_leaf=7,
                                    max_features=.7,class_weight='balanced',n_jobs=1)
    return HistGradientBoostingClassifier(random_state=611,max_iter=90,max_leaf_nodes=7,min_samples_leaf=17,
                                         l2_regularization=3,learning_rate=.075,class_weight='balanced',early_stopping=False)


def run():
    e,p=examples()
    cases=interpolate(e)
    scope=Counter((x['source'],'S' if x['y'] else 'C') for x in cases)
    print('boundary sources',len(e),'candidate points',len(cases),dict(scope),flush=True)
    holdouts=[]
    tables=[]
    for held in ('market','group'):
        entities=sorted({x[held] for x in cases+p})
        def partitions():
            if held=='market':
                for ent in entities:
                    yield ent,{ent}
            else:
                samples=GroupKFold(n_splits=6).split(entities,groups=entities)
                for f,(_,test) in enumerate(samples,1):
                    yield str(f),{entities[i] for i in test}
        for arm,columns in [('age-only',slice(0,1)),('market-only',slice(1,None)),('combined',slice(None))]:
            for estimator in ('extra-trees','hist'):
                measured=[]
                dated=[]
                for fold,groups in partitions():
                    fit=[x for x in cases if x[held] not in groups]
                    test=[x for x in cases if x[held] in groups]
                    probes=[x for x in p if x[held] in groups]
                    x=np.stack([x['X'][columns] for x in fit])
                    y=[x['y'] for x in fit]
                    weights=Counter(row['group'] for row in fit)
                    head=method(estimator).fit(x,y,sample_weight=[1/weights[row['group']] for row in fit])
                    for part,out,col in ((test,measured,'X'),(probes,dated,'vector')):
                        if part:
                            probabilities=head.predict_proba(np.stack([r[col][columns] for r in part]))[:,1]
                            for r,v in zip(part,probabilities,strict=True):
                                out.append(({k:i for k,i in r.items() if k not in ('X','vector')},float(v)))
                pos=sum(r['y'] for r,_ in measured)
                neg=len(measured)-pos
                gotpos=sum(v>=.5 for r,v in measured if r['y'])
                gotneg=sum(v<.5 for r,v in measured if not r['y'])
                table={'held':held,'arm':arm,'head':estimator,'before_negative':[gotneg,neg],
                       'within_positive':[gotpos,pos],'screens':{}}
                for bound in (.85,.9,.95):
                    trial=Counter()
                    for r,v in dated:
                        if not r['aligned']:
                            continue
                        claim='S' if v>=bound else 'C' if v<=1-bound else r['prior']
                        if claim!=r['prior']:
                            trial[('gain' if claim==r['truth'] else 'loss')+'_'+claim]+=1
                    table['screens'][str(bound)]=dict(trial)
                tables.append(table)
                holdouts.append({**{k:table[k] for k in ('held','arm','head')},'points':measured,'probes':dated})
                print(table,flush=True)
    sources=[LEFT,ADDED/'新增参考.json',FOLLOW/'开发辅助图证.json',FOLLOW/'候选冻结.json',
             BASE/'足长候选冻结.json']
    report=dict(boundaries=len(e),training_points={f'{k[0]}/{k[1]}':v for k,v in scope.items()},
                source_sha={f.name:sha256(f.read_bytes()).hexdigest() for f in sources},
                tables=tables,probes=holdouts)
    with (HERE/'起点配对留出对照.json').open('x') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=2)

if __name__=='__main__':
    run()
