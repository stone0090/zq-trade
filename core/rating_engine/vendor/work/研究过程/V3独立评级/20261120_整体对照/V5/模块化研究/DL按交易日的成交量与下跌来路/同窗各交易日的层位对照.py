from collections import defaultdict,Counter
from pathlib import Path
from functools import lru_cache
from statistics import median
import json
import sys

import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
STUDY=ROOT.parents[1]
SOURCE=STUDY.parents[1]/'GT独立判图/20261120_全库复判'
sys.path.insert(0,str(Path.cwd()/'scripts/v3_benchmark'))
from modular_v5.contracts import Context,digest
from v3_entry_events import measure_entry

def read(path):return json.loads(path.read_text())

def save(name,rows):
    path=HERE/name
    if path.exists():assert read(path)==rows
    else:path.write_text(json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def quantile_half(x,weights):
    ordered=np.argsort(x,kind='stable')
    return float(x[ordered[np.searchsorted(np.cumsum(weights[ordered]),weights.sum()/2,side='left')]])

def compute(bars,q,end):
    days=defaultdict(list)
    for i,bar in enumerate(bars[:end+1]):days[bar['time'][:10]].append(i)
    dates=list(days)
    j=dates.index(bars[q]['time'][:10])
    if not 1<=j<len(dates)-2:return None
    today=days[dates[j]]
    spans=[days[dates[j-1]],[i for i in today if i<=q],[q],[i for i in today if i>=q],days[dates[j+1]],
           [i for day in dates[j+2:] for i in days[day]]]
    scale=median(r['High']-r['Low'] for r in bars[q:end+1])
    if scale<=0:return None
    arms={}
    for arm in ('等权','成交量','日内量反序'):
        intervals=[]
        for indices in spans:
            weights=np.array([bars[i].get('Volume',np.nan) for i in indices],dtype=float)
            if not np.all(np.isfinite(weights)) or min(weights)<0 or sum(weights)<=0:return None
            if arm=='等权':weights=np.ones_like(weights)
            if arm=='日内量反序':
                groups=defaultdict(list)
                for pos,i in enumerate(indices):groups[bars[i]['time'][:10]].append(pos)
                for pos in groups.values():weights[pos]=weights[pos[::-1]]
            bounds=[quantile_half(np.array([bars[i][field] for i in indices]),weights) for field in ('Low','High')]
            assert bounds[0]<=bounds[1]
            intervals.append(bounds)
        x=[]
        for a,b in [(i,i+1) for i in range(5)]+[(i,5) for i in range(4)]:
            lo,hi=intervals[a];u,v=intervals[b]
            x.extend([(u-hi)/scale,(v-lo)/scale])
        arms[arm]=dict(bounds=intervals,x=x)
    return dict(spans=[[v[0],v[-1]] for v in spans],scale=scale,arms=arms)

def main():
    market=read(SOURCE/'读图行情.json')
    manifest={m['n']:m for m in read(STUDY/'manifest.json')}
    cells=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']][c['dim']]=c
    baseline=read(ROOT/'公共入口_反向候选能否收复前一次启动/实体逆侧复核自动182例.json')
    folds=read(STUDY/'learned-events.json')
    validation={m['cluster'] for m in manifest.values() if m['split']=='validation'}
    query_records=read(ROOT/'DL同一争议根的三项判别复核/同根三项读数与可达范围.json')['rows']
    @lru_cache(None)
    def context(n,at,side,sha):
        ds=market[str(n)]
        assert digest(ds)==manifest[n]['sha']
        prefix=Context.freeze(ds,at,side)
        assert digest(prefix.dataset)==sha
        bars=prefix.dataset['bars']
        return bars,at-int(measure_entry(bars,side)['proposal_bars'])
    features={}
    def record(n,at,side,sha,q):
        bars,end=context(n,at,side,sha)
        key=f'{n}/{at}_{side}/{q}'
        if key not in features:features[key]=dict(n=n,sha=sha,q=q,end=end,value=compute(bars,q,end))
        return key
    pairs=[];auto=[]
    for r in query_records:
        n=r['n'];c=cells[n]['dl'];assert r['sha']==c['input_sha']
        k=record(n,c['at'],c['side'],r['sha'],r['early'])
        pairs.append(dict(n=n,key=k,early=r['early'],late=r['late'],truth=r['truth'],split=r['split']))
    for k,v in baseline.items():
        n=int(k);args=(n,v['bar'],v['direction'],v['entry_sha']);bars,end=context(*args)
        key=record(*args,end-89)
        auto.append(dict(n=n,key=key,split=manifest[n]['split']))
    save('成交报价区间与三种权重.json',features)
    models={};training={}
    for fold in {f['profile'] for f in folds.values()}:
        allowed=set(read(STUDY/f'profiles/{fold}.json')['train_clusters'])
        assert not allowed.intersection(validation)
        use=[r for r in pairs if r['split']=='development' and manifest[r['n']]['cluster'] in allowed and features[r['key']]['value']]
        pop=Counter((r['truth'],manifest[r['n']]['cluster']) for r in use)
        groups=Counter(y for y,s in pop)
        training[fold]=[r['key'] for r in use]
        assert set(groups)=={True,False}
        weights=np.array([len(use)/(2*groups[r['truth']]*pop[(r['truth'],manifest[r['n']]['cluster'])]) for r in use])
        for arm in ('等权','成交量','日内量反序'):
            x=[features[r['key']]['value']['arms'][arm]['x'] for r in use]
            scaler=StandardScaler().fit(x,sample_weight=weights)
            model=LogisticRegression(max_iter=2000,C=1,tol=1e-9).fit(scaler.transform(x),[r['truth'] for r in use],sample_weight=weights)
            models[fold,arm]=(scaler,model)
    scores=defaultdict(Counter);changes=defaultdict(lambda:defaultdict(list))
    archive={r['n']:r for r in read(ROOT/'DL实际九十根查询与冻结归属的交集/自动查询与已认可连续区间.json')['rows']}
    direct={r['n']:r['truth'] for r in read(ROOT/'DL实际九十根查询与冻结归属的交集/原注补查与实际查询分项.json')['evaluated']}
    for records,is_auto in [(pairs,False),(auto,True)]:
        for r in records:
            n=r['n'];f=folds[str(n)]['profile'];m=manifest[n];v=features[r['key']];p=baseline[str(n)]
            assert all(manifest[features[k]['n']]['cluster']!=m['cluster'] for k in training[f])
            r['opinions']={};r['direct']=None
            if is_auto and n in direct:
                prior=archive[n]
                if v['sha']==prior['sha'] and v['q']==prior['query'] and p['grades']['dl']=='S' and p['direction']==cells[n]['dl']['side']:
                    r['direct']=direct[n]
            for arm in ('等权','成交量','日内量反序'):
                judgement=None
                if v['value']:
                    s,model=models[f,arm]
                    judgement=bool(model.predict(s.transform([v['value']['arms'][arm]['x']]))[0])
                r['opinions'][arm]=judgement
                if not is_auto:
                    scores[f"技术/{arm}/{m['split']}/{r['truth']}"].update(n=1,ok=int(judgement==r['truth']),missing=int(judgement is None))
                    continue
                if r['direct'] is not None:
                    scores[f"实际查询/{arm}/{m['split']}/{r['direct']}"].update(n=1,ok=int(judgement==r['direct']),missing=int(judgement is None))
                new=p['grades']
                if new['dl']=='S' and judgement is False:new={**dict.fromkeys(new,'不适用'),'dl':'C'}
                def hit(g):
                    return [p['bar']==c['at'] and p['direction']==c['side'] and p['entry_sha']==c['input_sha'] and g[d]==c['reference'] for d,c in cells[n].items()]
                a,b=hit(p['grades']),hit(new)
                for split in (m['split'],'all'):
                    scores[f'整例/{arm}/{split}'].update(n=1,base=int(all(a)),exact=int(all(b)),flat=sum(b),changed=int(p['grades']!=new))
                    if all(a)!=all(b):changes[f'{arm}/{split}']['gain' if all(b) else 'loss'].append(n)
    eq=read(ROOT/'DL两窗判据的无行情对照/等长异源反例.json')
    idx={(r['n'],r['early'],r['late']):r for r in pairs}
    for r in eq:
        for arm in ('等权','成交量','日内量反序'):
            ok=all(idx[(s['n'],s['early'],s['late'])]['opinions'][arm]==wanted for s,wanted in [(r['keep'],True),(r['drop'],False)])
            scores[f"等长/{arm}/{r['split']}"].update(n=1,ok=int(ok))
    assert len(auto)==182 and len(pairs)==66 and scores['整例/成交量/all']['base']==82
    save('原注四格与全库门控预检.json',dict(training=training,pairs=pairs,auto=auto,scores=scores,changes=changes))
    for k,v in scores.items():
        if k.startswith('技术/') or '成交量' in k or k.endswith('/all'):print(k,dict(v))
    print('gains/losses',dict(changes['成交量/all']))
    for r in auto:
        if r['n'] in (37,59,101,164,181):print(r)
if __name__=='__main__':main()
