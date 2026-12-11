"""Learn eligibility conditional on reaching each stage, then compare admissible horizons."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS,read,save,fingerprint
from v5_joint_replay import case_features
from v5_observation_path import evidence
from v5_onset_rank import arrays
from v5_break_and_reclaim import choose
from v3_entry_events import measure_entry


def fit_binary(inputs,labels):
    y=np.asarray(labels,dtype=bool)
    if len(set(y))<2:
        return float((sum(y)+.5)/(len(y)+1))
    return make_pipeline(StandardScaler(),LogisticRegression(C=.045,max_iter=600)).fit(inputs,y)


def probability(head,x):
    if isinstance(head,float):return head
    return float(head.predict_proba([x])[0,1])


def inputs(ds,at,side,names):
    f=case_features(ds,at,side,names)
    pre=ds['bars'][:at+1];launch=len(pre)-int(measure_entry(pre,side)['proposal_bars'])
    local=choose(arrays(pre,side),launch)
    left=launch-local['end']-1;draw=local['damage']
    history=evidence(ds['bars'],at,side)
    physical=[left,(local['zone'][1]-local['zone'][0])/local['unit'],draw is not None,
              launch-draw if draw is not None else 0,local['touch'] is not None,local['settle'] is not None]
    vector=f['vector'];x={k:v for k,v in zip(names,vector)}
    # Same numeric information at training and inference. No true grades or durations enter as features.
    span=[v for k,v in x.items() if any(word in k for word in ('count','drift','width','range','overlap'))]
    levels=[v for k,v in x.items() if any(word in k for word in ('visit','test','cross','range','width','drift','overlap'))]
    stage=[*history[:-17],*physical]
    return {'length':span,'level':levels,'stage':stage,'pace':history,'sha':f['sha']}


def fit_heads(eligible):
    def head(cohort,feat,truth):
        return fit_binary([r['given'][feat] for r in cohort],[truth(r) for r in cohort])
    after_dl=[r for r in eligible if r['branch']!='dl_stop']
    after_level=[r for r in after_dl if r['branch']!='platform_stop']
    marginal=[r for r in after_level if r['branch'].startswith('marginal')]
    mature=[r for r in after_level if r['branch']=='established']
    head_dl=head(eligible,'length',lambda r:r['branch']!='dl_stop')
    head_pl=head(after_dl,'level',lambda r:r['branch']!='platform_stop')
    head_b=head(after_level,'level',lambda r:r['branch'].startswith('marginal'))
    head_go=head(marginal,'stage',lambda r:r['branch']=='marginal_open')
    head_watch=head(mature,'pace',lambda r:r['group']!=LABELS['other'])
    head_pace=head([r for r in mature if r['group'] in (LABELS['week'],LABELS['fortnight'])],
                   'pace',lambda r:r['group']==LABELS['fortnight'])
    return head_dl,head_pl,head_b,head_go,head_watch,head_pace


def decision(f,g,previous,heads,mode):
    head_dl,head_pl,head_b,head_go,head_watch,head_pace=heads
    dl=probability(head_dl,f['length']);pl=probability(head_pl,f['level'])
    b=probability(head_b,f['level']);go=probability(head_go,f['stage'])
    watch=probability(head_watch,f['pace']);pace=probability(head_pace,f['pace'])
    multiplier=1. if mode=='given_admission' else dl*pl
    pw=multiplier*(1-b)*watch*(1-pace)
    pt=multiplier*(b*go+(1-b)*watch*pace)
    no=1-pw-pt
    if 'B' in (g['pt'],g['lk']):
        pt+=pw
        pw=0.
    scores={LABELS['other']:no,LABELS['week']:pw,LABELS['fortnight']:pt}
    permitted=g['sf'] in ('1st','2nd') and g['dl']=='S' and all(g[k] in ('A','B','S') for k in ('pt','lk'))
    proposed=max(scores,key=scores.get) if permitted else previous
    if previous==LABELS['soon'] or (mode=='recover_only' and previous!=LABELS['other']):
        proposed=previous
    return proposed,scores


def run(study,source,trial):
    meta=read(study/'manifest.json');ds=read(source/'读图行情.json')
    names=read(study/'profiles-visits/development.json')['features']
    auto=read(trial/'DL九十根单路回放/predictions.json');clocks={c['n']:c for c in read(study/'full-visits-cells.json') if c['dim']=='dl'}
    branches={r['n']:r['actual_state'] for r in read(trial/'前置路径关注回放.json')['rows']}
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    dataset=[]
    for m in meta:
        n=m['n'];a=auto[str(n)];c=clocks[n];market=ds[str(n)]
        assert fingerprint(market)==m['sha']==a['source_sha']
        f=inputs(market,c['at'],c['side'],names);assert f['sha']==c['input_sha']
        obs=f if (c['at'],c['side'])==(a['bar'],a['direction']) else inputs(market,a['bar'],a['direction'],names)
        assert obs['sha']==a['entry_sha']
        dataset.append(dict(**m,given=f,auto=obs,branch=branches[n],receipt=a))
    stats=defaultdict(Counter);out=[]
    for profile in sorted({a['profile'] for a in auto.values()}):
        groups=set(read(study/f'profiles-visits/{profile}.json')['train_clusters'])
        eligible=[r for r in dataset if r['split']=='development' and r['cluster'] in groups and r['branch'] is not None]
        heads=fit_heads(eligible)
        folder=trial/'整理中断与承接/原始行情分档回放'
        folder.mkdir(exist_ok=True)
        joblib.dump(dict(heads=heads,names=names,train_clusters=sorted(groups)),folder/f'{profile}.joblib')
        for r in dataset:
            a=r['receipt'];g=a['grades']
            if a['profile']!=profile:continue
            assert r['cluster'] not in groups
            f=r['auto']
            for arm in ('free_path','given_admission','recover_only'):
                pred,scores=decision(f,g,a['horizon'],heads,arm)
                out.append(dict(n=r['n'],arm=arm,profile=profile,sha=f['sha'],weights=scores,
                                actual=r['group'],old=a['horizon'],pred=pred))
                for scope in ['all',r['split']]+(['hard'] if r['n'] in hard else []):
                    stats[arm+'/'+scope].update(cases=1,exact=int(pred==r['group']),
                       corrected=int(pred==r['group']!=a['horizon']),regressed=int(a['horizon']==r['group']!=pred),
                       missed=int(pred==LABELS['other']!=r['group']),false=int(r['group']==LABELS['other']!=pred))
    save(trial/'整理中断与承接/保留关注对照.json',dict(stats=stats,rows=out))
    print(dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
