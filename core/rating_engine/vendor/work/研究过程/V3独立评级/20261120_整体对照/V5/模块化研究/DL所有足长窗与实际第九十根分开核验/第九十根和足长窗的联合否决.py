from collections import defaultdict,Counter
from pathlib import Path
import sys
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
V=ROOT/'DL按交易日的成交量与下跌来路'
sys.path.insert(0,str(V))
from 同窗各交易日的层位对照 import read,compute,Context,digest,STUDY,SOURCE
sys.path.insert(0,str(ROOT/'DL核对实际撑过九十根的区间'))
from 实际计数窗归属 import compare,select,research_runtime,teacher_v3_runtime,measure,produce,measure_entry
import json

def save(name,data):
    p=HERE/name
    if p.exists():assert read(p)==data
    else:p.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def prior_windows(ctx,roles,facts,end):
    spans=roles['spans'];counts=roles['facts']['counts'];band=facts.get('selected_band')
    supports={k:compare(ctx,spans,end,band,spans[k][0]) for k,c in counts.items() if c>=90}
    return dict(counts=counts,spans=spans,end=end,band=band,supports=supports,
                veto=bool(supports) and all(v['order'] is False for v in supports.values()))

def fit_models(traces,vectors,meta,folds):
    result={}
    for fold,keys in traces['training'].items():
        use=[r for r in traces['pairs'] if r['key'] in keys]
        assert keys==[r['key'] for r in use]
        allowed=read(STUDY/f'profiles/{fold}.json')['train_clusters']
        assert all(r['split']=='development' and meta[r['n']]['cluster'] in allowed for r in use)
        counts=Counter((r['truth'],meta[r['n']]['cluster']) for r in use);groups=Counter(y for y,s in counts)
        w=[len(use)/(2*groups[r['truth']]*counts[r['truth'],meta[r['n']]['cluster']]) for r in use]
        result[fold]={}
        for arm in ('等权','成交量'):
            x=[vectors[r['key']]['value']['arms'][arm]['x'] for r in use]
            scaler=StandardScaler().fit(x,sample_weight=w)
            head=LogisticRegression(max_iter=2000,C=1,tol=1e-9).fit(scaler.transform(x),[r['truth'] for r in use],sample_weight=w)
            result[fold][arm]=dict(mean=scaler.mean_.tolist(),scale=scaler.scale_.tolist(),
                                  coef=head.coef_[0].tolist(),bias=float(head.intercept_[0]))
    return result

def decide(window,reading,model):
    if reading is None:return None,False
    coef=np.array(model['coef']);x=(np.array(reading['x'])-model['mean'])/model['scale']
    keep=float(x@coef+model['bias'])>0
    return keep,bool(not keep and window['veto'])

def main():
    cohort=read(ROOT/'公共入口_反向候选能否收复前一次启动/实体逆侧复核自动182例.json')
    market=read(SOURCE/'读图行情.json');meta={r['n']:r for r in read(STUDY/'manifest.json')};folds=read(STUDY/'learned-events.json')
    traces=read(V/'原注四格与全库门控预检.json');v=read(V/'成交报价区间与三种权重.json')
    models=fit_models(traces,v,meta,folds);save('按冻结来源的交易日判读系数.json',models)
    old=read(ROOT/'DL核对实际撑过九十根的区间/实际窗口与整例配对.json')
    previous=read(ROOT/'77例支线的LK价位对齐与SF父窗独立组装/含中间调用核查的自动182例.json')
    windows={r['n']:r for r in old['rows']}
    counts=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    bands=read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    oldopinions={r['n']:r['opinions'] for r in traces['auto']}
    selectors={};sealed=[]
    for k,p in cohort.items():
        n=int(k);ds=market[k];m=meta[n];f=folds[k]['profile']
        assert digest(ds)==m['sha'] and m['cluster'] not in read(STUDY/f'profiles/{f}.json')['train_clusters']
        at,side,sha=p['bar'],p['direction'],p['entry_sha'];ctx=Context.freeze(ds,at,side);bars=ctx.dataset['bars']
        assert digest(ctx.dataset)==sha
        end=at-int(measure_entry(bars,side)['proposal_bars']);q=end-89
        w=windows[n]
        oldclock=previous[k]['bar'],previous[k]['direction'],previous[k]['entry_sha']
        if (at,side,sha)==oldclock:
            assert w['sha']==sha and w['end']==end
            w={key:w[key] for key in ('counts','spans','end','band','supports','veto')}
            how='已有同钟窗口归属'
        else:
            key=f'{n}/{at}_{side}';how='不同钟，补独立窗口归属'
            if key not in counts or key not in bands:
                if f not in selectors:selectors[f]=research_runtime.load(STUDY,f).pt
                assert m['cluster'] not in selectors[f]['train_sources']
                sel=selectors[f]['selector']
            if key in counts:
                assert counts[key]['input_sha']==sha
                roles=counts[key]['roles']
            else:
                snap=dict(dataset=ctx.dataset,sha256=sha)
                parent=select(snap,side,teacher_v3_runtime.select_structure(snap,side),sel)[0]['main']
                z=measure(Context.freeze(ds,at,side,parent));roles=dict(facts=z.facts,spans=z.spans)
            if key in bands:
                assert bands[key]['input_sha']==sha
                facts=bands[key]['facts']
            else:facts=produce(ctx,sel).facts
            w=prior_windows(ctx,roles,facts,end)
        daily=v[f'{n}/{at}_{side}/{q}'];assert daily['sha']==sha and daily['end']==end
        decisions={'只核长窗':w['veto']}
        for arm in ('等权','成交量'):
            reading=daily['value']['arms'][arm] if daily['value'] else None
            keep,veto=decide(w,reading,models[f][arm])
            assert keep==oldopinions[n][arm]
            decisions['只核当日'+arm]=keep is False;decisions['两项'+arm]=veto
        sealed.append(dict(n=n,clock=[at,side,sha],source_sha=m['sha'],window=w,how=how,decisions=decisions))
    save('182份同钟判读.json',sealed)
    cs=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cs[c['n']].append(c)
    stats=defaultdict(Counter);changes=defaultdict(lambda:defaultdict(list))
    for r in sealed:
        n=r['n'];p=cohort[str(n)];cl=r['clock']
        def hits(g):return [cl==[c['at'],c['side'],c['input_sha']] and g[c['dim']]==c['reference'] for c in cs[n]]
        orig=hits(p['grades'])
        for arm,flag in r['decisions'].items():
            on=flag and p['grades']['dl']=='S'
            g={**dict.fromkeys(p['grades'],'不适用'),'dl':'C'} if on else p['grades']
            h=hits(g)
            for s in (meta[n]['split'],'all'):
                name=arm+'/'+s;stats[name].update(n=1,changed=int(on),base=int(all(orig)),exact=int(all(h)),flat=sum(h))
                if all(h)!=all(orig):changes[name]['gain' if all(h) else 'loss'].append(n)
    save('五个对照的静态资格.json',dict(stats=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print(dict(changes['两项等权/all']))
    print('主臂实际需变更',[r['n'] for r in sealed if r['decisions']['两项等权'] and cohort[str(r['n'])]['grades']['dl']=='S'])
if __name__=='__main__':main()
