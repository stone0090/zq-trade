"""Read-only input-consistency and fitted-head capacity diagnostics."""
import argparse
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import sys
import joblib
import numpy as np
from .audit import read,save
from .contracts import digest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v3_entry_events import DIMS,ORDER,STAGES
from v5_terminal_span import measure


def canonical(dataset,bars):
    return {**{k:dataset[k] for k in ('symbol','market','period','timezone')},
            'bars':[{k:r[k] for k in ('time','Open','High','Low','Close','Volume')} for r in bars]}


def run(study,source,out):
    meta={m['n']:m for m in read(study/'manifest.json')};data=read(source/'读图行情.json')
    cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json')
    raw={(r['n'],r['at'],r['side']):r for r in read(out/'raw_head_baseline.json')['records']}
    features={n:read(study/f'V5/features/{n:03}.json') for n in meta}
    grouped=defaultdict(list);market={};ty={}
    for c in cells:
        n=c['n'];ds=data[str(n)];bars=ds['bars'][:c['at']+1];key=n,c['at'],c['side']
        assert digest({**ds,'bars':bars,'cutoff':bars[-1]['time']})==c['input_sha']
        canonical_key=(c['dim'],c['side'],ds['symbol'],ds['market'],ds['period'],ds['timezone'],bars[-1]['time'])
        grouped[canonical_key].append(c)
        if key not in market:
            cached=features[n]['entries'][f"{c['at']}_{c['side']}"];assert cached['sha']==c['input_sha']
            market[key]=cached['x'];ty[key]=measure(bars,c['side'])['facts']
    overlaps=[]
    for group in grouped.values():
        for a,b in combinations(group,2):
            if a['reference']==b['reference']:continue
            x=data[str(a['n'])];y=data[str(b['n'])];aa=x['bars'][:a['at']+1];bb=y['bars'][:b['at']+1]
            ta={r['time']:r for r in aa};tb={r['time']:r for r in bb};common=sorted(set(ta)&set(tb))
            equal=all(all(ta[t][k]==tb[t][k] for k in ('Open','High','Low','Close','Volume')) for t in common)
            exact=canonical(x,aa)==canonical(y,bb)
            overlaps.append(dict(a=a,b=b,symbol=x['symbol'],common_bars=len(common),
                overlapping_OHLCV_equal=equal,canonical_full_prefix_equal=exact,
                available_bars=[len(aa),len(bb)],first_times=[aa[0]['time'],bb[0]['time']],
                note='Different older history remains a possible contextual distinction unless full prefixes are equal. GT unchanged.'))
    save(out/'input_consistency_diagnostic.json',dict(conflicting_same_close_groups=overlaps,
        exact_full_prefix_conflicts=sum(r['canonical_full_prefix_equal'] for r in overlaps),
        caveat='Timestamp overlap alone is not proof of identical full module context.'))
    reports=[]
    for path in sorted((study/'V5/连续性核验/前置修正组合回放').glob('*.joblib')):
        name=path.stem;bundle=joblib.load(path);keys=bundle['features'];groups=set(bundle['train_clusters'])
        for d in DIMS:
            records={}
            for c in [c for c in cells if c['dim']==d]:
                key=c['n'],c['at'],c['side'];x=market[key]
                vector=[x['shape_'+f] for f in keys]+[(STAGES if dim=='sf' else ORDER).get(x['v3_'+dim+'_grade'],-1) for dim in DIMS]
                records[key]=ty[key] if d=='ty' else vector
            head=bundle['ty'] if d=='ty' else bundle['grades'][d]
            row=dict(profile=name,dim=d,classes=list(map(str,head.classes_)),cohorts={})
            for cohort in ('train','heldout'):
                selected=[c for c in cells if c['dim']==d and
                    ((meta[c['n']]['cluster'] in groups and meta[c['n']]['split']=='development') if cohort=='train'
                     else profiles[str(c['n'])]['profile']==name)]
                if not selected:continue
                X=[records[c['n'],c['at'],c['side']] for c in selected]
                pred=head.predict(np.asarray(X,dtype=np.float32) if d!='ty' else X)
                confusion=Counter();correct=0
                for c,p in zip(selected,pred):
                    confusion[c['reference']+'→'+str(p)]+=1;correct+=p==c['reference']
                    if cohort=='heldout':assert str(p)==raw[c['n'],c['at'],c['side']]['grades'][d]
                row['cohorts'][cohort]=dict(total=len(selected),correct=int(correct),
                    truth=Counter(c['reference'] for c in selected),predicted=Counter(map(str,pred)),confusion=confusion)
            reports.append(row)
    save(out/'head_training_diagnostic.json',dict(records=reports,
        caveat='Training rows are repeated across source-disjoint profiles; do not aggregate them into a benchmark denominator. Frozen original raw heads only.'))
    print('same close conflicts',[(r['a']['n'],r['b']['n'],r['a']['dim'],r['canonical_full_prefix_equal'],r['common_bars']) for r in overlaps])
    print('training',[(r['profile'],r['dim'],r['cohorts']['train']['correct'],r['cohorts']['train']['total']) for r in reports])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
