"""Replay the improved band locator with nested cross-fitting and fixed upstream gates."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from evaluate_v3_frozen import LABELS,fingerprint,read,save
from v5_band_rank import candidates,model
from v5_pressure_pairs import contains_price,pair_model,point_model,visit_features


def run(study,source,trial):
    manifest=read(study/'manifest.json')
    market=read(source/'读图行情.json')
    cells=read(study/'full-visits-cells.json')
    refs={r['n']:r for r in read(trial/'价带错因诊断/output.json')['rows']}
    pt={r['n']:r for r in cells if r['dim']=='pt'}
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    charts={};joints={};train_band={}
    for m in manifest:
        n=m['n'];ds=market[str(n)]
        j=read(trial/f'前置修正组合回放/predictions/{n:03}.json')
        case=read(trial/f'修正后配对/predictions/{n:03}.json')
        assert fingerprint(ds)==case['input_sha']==j['source']==m['sha']
        joints[n]=j
        for key,rec in case['scores'].items():
            w=rec['a']['window'];at=rec['at']
            if not w or rec['side']!='long':continue
            rows=ds['bars'][w['start']:min(at,w['end']+1)]
            if len(rows)<9:continue
            info=candidates(rows,ds['bars'][at])
            extra=[visit_features(rows,b)[0] for b in info['pool']]
            chart=dict(original=info['x'],enriched=np.column_stack((info['x'],extra)),
                       fact=info['facts'],expanded=np.column_stack((info['facts'],extra)),bands=info['pool'])
            charts[n,key]=chart
            if n in refs and n in pt and key==f"{pt[n]['at']}_{pt[n]['side']}":
                assert rec['sha']==pt[n]['input_sha']==refs[n]['prefix_sha']
                highs={bar['High'] for bar in rows}
                truth=np.array([contains_price(np.mean(b),refs[n]['explicit_price'],highs) for b in info['pool']])
                train_band[n]=dict(**chart,truth=truth)
    arms=('original','paired','paired_facts')
    def fit_selectors(train):
        data=[train_band[n] for n in train if n in train_band]
        return point_model(data),pair_model(data,'enriched')
    def selections(chart,selectors):
        point,pair=selectors
        original=int(np.argmax(point.predict_proba(chart['original'])[:,1]))
        paired=int(np.argmax(pair.decision_function(chart['enriched'])))
        return {'original':original,'paired':paired,'paired_facts':paired}
    stats=defaultdict(Counter);result=[]
    for profile in sorted({j['profile'] for j in joints.values()}):
        groups=set(read(study/f'profiles-visits/{profile}.json')['train_clusters'])
        development=[m for m in manifest if m['cluster'] in groups and m['split']=='development']
        selectors=fit_selectors([m['n'] for m in development])
        inner={g:fit_selectors([m['n'] for m in development if m['cluster']!=g]) for g in groups}
        x=defaultdict(list);y=[]
        for m in development:
            n=m['n'];c=pt.get(n)
            if not c or c['reference'] not in ('A','B'):continue
            chart=charts.get((n,f"{c['at']}_{c['side']}"))
            if chart is None:continue
            chosen=selections(chart,inner[m['cluster']])
            for arm in arms:
                x[arm].append(chart['expanded' if arm=='paired_facts' else 'fact'][chosen[arm]])
            y.append(c['reference'])
        heads={a:model(x[a],y) for a in arms}
        for m in manifest:
            n=m['n'];j=joints[n]
            if j['profile']!=profile:continue
            assert m['cluster'] not in groups
            auto=f"{j['at']}_{j['side']}";original={**j['given'],auto:j['grades']}
            for arm in ('frozen',*arms):
                grades={};bands={}
                for key,g in original.items():
                    grade=g['pt'];chart=charts.get((n,key))
                    if arm!='frozen' and grade in ('A','B') and chart:
                        idx=selections(chart,selectors)[arm]
                        facts=chart['expanded' if arm=='paired_facts' else 'fact'][idx]
                        grade=str(heads[arm].predict([facts])[0]);bands[key]=chart['bands'][idx]
                    grades[key]={**g,'pt':grade}
                pred=j['v3']
                if j['gate'] and j['confidence']>=j['threshold']:
                    pred=j['hypothesis']
                    if pred==LABELS['week'] and 'B' in (grades[auto]['pt'], grades[auto]['lk']):
                        pred=LABELS['fortnight']
                if arm=='frozen':assert pred==j['capped']
                scopes=['all',m['split']]
                if n in hard:scopes.append('hard')
                for scope in scopes:
                    stats[arm+'/'+scope].update(cases=1,horizon=int(pred==m['group']),
                        false=int(m['group']==LABELS['other']!=pred),missed=int(pred==LABELS['other']!=m['group']))
                for c in (v for v in cells if v['n']==n):
                    key=f"{c['at']}_{c['side']}";dim=c['dim'];hit=grades[key][dim]==c['reference']
                    oldhit=original[key][dim]==c['reference']
                    for scope in (*scopes,dim):
                        stats[arm+'/'+scope].update(cells=1,correct=int(hit),strict=int(hit and key==auto),
                            rescued=int(hit and not oldhit),lost=int(oldhit and not hit))
                result.append(dict(n=n,profile=profile,arm=arm,bands=bands,pt={k:g['pt'] for k,g in grades.items()},horizon=pred))
    assert len(result)==182*4
    assert (stats['frozen/all']['horizon'],stats['frozen/all']['correct'],stats['frozen/all']['strict'])==(122,412,302)
    save(trial/'PT排序全库联合回放.json',dict(stats=stats,rows=result))
    for a in ('frozen',*arms): print(a,stats[a+'/all'],stats[a+'/validation'])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','trial'):p.add_argument(name,type=Path)
    a=p.parse_args();run(a.study,a.source,a.trial)
