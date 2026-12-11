"""Test same-prefix supervision from explicit SF stops against scored and censored items."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS,fingerprint,read,save
from v3_entry_events import RATED
from v5_shoulder_waveform import contours
from v5_release_eligibility import facts


def observations(bars,side):
    # Waveform uses only the history preceding the proposed launch. Facts include its close.
    physical=facts(bars,side)
    return {'facts':physical,'with_contour':[*physical,*contours(bars,side)]}


def run(study,source,trial):
    dest=trial/'释放可评与止步'
    ds=read(source/'读图行情.json')
    cases=read(study/'manifest.json')
    keeper=trial/'动能实体与回吐'
    current={int(n):r for n,r in read(keeper/'纯行情单路结果.json').items()}
    old={(r['n'],r['key']):r['grades']['previous'] for r in read(trial/'按实段学习末端质量/全库级联回放.json')['rows']}
    veto=read(trial/'按实段学习末端质量/前置否决的同窗审计.json')['rows']
    cells=read(study/'full-visits-cells.json')
    bound={(c['n'],c['dim']):c for c in cells}
    profiles={r['n']:r['profile'] for r in read(keeper/'同输入逐项回放.json')['rows']}
    features={};labels=[]
    for m in cases:
        n=m['n'];doc=read(source/f'{n:03}_逐维精读.json')
        assert fingerprint(doc)==m['annotation_sha'] and fingerprint(ds[str(n)])==m['sha']
        anchor=bound[n,'dl']
        k=f"{anchor['at']}_{anchor['side']}"
        same=lambda dim:(n,dim) in bound and bound[n,dim]['input_sha']==anchor['input_sha'] and bound[n,dim]['side']==anchor['side']
        ok=(doc['dl_grade']=='S' and all(doc[d+'_grade'] in ('S','A','B') and same(d) for d in ('pt','lk')))
        sf=doc['sf_grade']
        if ok and doc['sf_note'].strip() and ((sf in ('1st','2nd') and same('sf')) or sf=='不适用'):
            labels.append(dict(n=n,key=k,eligible=sf!='不适用',cluster=m['cluster'],split=m['split'],
                               identity=(m['symbol'],ds[str(n)]['bars'][anchor['at']]['time'],anchor['side'])))
        keys=[key for idx,key in old if idx==n]
        for key in keys:
            at,side=key.split('_')
            features[n,key]=observations(ds[str(n)]['bars'][:int(at)+1],side)
    stats=defaultdict(Counter);output=[]
    for file in (study/'profiles-visits').glob('*.json'):
        groups=set(read(file)['train_clusters'])
        test=[m for m in cases if profiles[m['n']]==file.stem]
        testids={v['identity'] for v in labels if profiles[v['n']]==file.stem}
        training={v['identity']:v for v in labels if v['split']=='development' and v['cluster'] in groups
                  and v['identity'] not in testids}
        for arm in ('facts','with_contour'):
            head=make_pipeline(StandardScaler(),LogisticRegression(C=.05,max_iter=600))
            head.fit([features[v['n'],v['key']][arm] for v in training.values()],
                     [v['eligible'] for v in training.values()])
            head_path=dest/f'{file.stem}-{arm}.joblib'
            if not head_path.exists():
                joblib.dump(head,head_path)
            for m in test:
                n=m['n'];assert m['cluster'] not in groups
                auto=current[n];ak=f"{auto['bar']}_{auto['direction']}"
                result={}
                for idx,k in old:
                    if idx!=n:continue
                    g=old[n,k];pr=float(head.predict_proba([features[n,k][arm]])[0,1])
                    changed=(g['sf'] in ('1st','2nd') and 'B' in (g['pt'],g['lk']) and pr<.5)
                    result[k]=dict(score=pr,grades={**g,**dict.fromkeys(('sf','ty','dn'),'不适用')} if changed else g,
                                   changed=changed)
                pred=auto['research_horizon']
                if result[ak]['changed'] and (auto['recovered'] or auto['horizon_source']=='located_event_to_close'):
                    pred=read(study/f'baseline/{n:03}.json')['horizon']
                output.append(dict(n=n,arm=arm,auto=ak,pred=pred,grades=result))
                for scope in ('all',m['split']):
                    stats[arm+'/'+scope].update(charts=1,horizon=int(pred==m['group']),
                        missed=int(pred==LABELS['other']!=m['group']),false=int(m['group']==LABELS['other']!=pred))
    by_arm={(r['n'],r['arm']):r for r in output}
    for m in cases:
        n=m['n'];a=by_arm[n,'facts'];b=by_arm[n,'with_contour'];auto=current[n];ak=a['auto']
        result={}
        for k,x in a['grades'].items():
            y=b['grades'][k]
            changed=x['changed'] and y['changed'] and max(x['score'],y['score'])<.2
            result[k]=dict(changed=changed,grades=x['grades'] if changed else old[n,k])
        pred=a['pred'] if result[ak]['changed'] else auto['research_horizon']
        output.append(dict(n=n,arm='concordant',auto=ak,pred=pred,grades=result))
        for scope in ('all',m['split']):
            stats['concordant/'+scope].update(charts=1,horizon=int(pred==m['group']),
                            missed=int(pred==LABELS['other']!=m['group']),false=int(m['group']==LABELS['other']!=pred))
    for arm in ('facts','with_contour','concordant'):
        rows={v['n']:v for v in output if v['arm']==arm}
        for c in cells:
            k=f"{c['at']}_{c['side']}";row=rows[c['n']]
            hit=row['grades'][k]['grades'][c['dim']]==c['reference']
            for scope in ('all',next(m['split'] for m in cases if m['n']==c['n'])):
                stats[arm+'/'+scope].update(cells=1,hit=int(hit),strict=int(hit and k==row['auto']))
        for example in veto:
            row=rows[example['n']]
            grades=row['grades'][example['key']]['grades']
            stats[arm+'/all'].update(stopped_slots=len(example['blocked']),
                         over=sum(grades[d] in RATED for d in example['blocked']))
    assert all(stats[arm+'/all']['cells']==601 and stats[arm+'/all']['stopped_slots']==406 for arm in ('facts','with_contour'))
    save(dest/'止步代价配对.json',dict(stats=stats,rows=output,supervision=labels))
    print(dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
