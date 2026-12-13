"""Run exact paired shape-family counterfactuals on the sealed recorded classifiers."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
CAPTURE=HERE/'早期DL评分路径-all.json'
MODELS=HERE/'实际分类器树结构冻结.json'
CUTS=('old_run', 'tail_width', 'reaction')
ARMS=tuple((x,) for x in CUTS)+(('old_run','tail_width'), ('old_run','reaction'))


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def family(n):
    if n.startswith(('giveback_','prior_push_','since_peak_')):
        return 'old_run'
    if n.startswith('tail_') or n=='price_band_width' or n.endswith(('_width','_tail_drift','_tail')):
        return 'tail_width'
    if n.startswith('visits_') or n.endswith(('_contact_span','_visits')):
        return 'reaction'
    return 'preserved'


def leaf_total(forest, values, dropped):
    identities=[family(n) for n in forest['names']]
    vector=[values[n] for n in forest['names']]
    raw=[]
    for t in forest['trees']:
        def branch(i):
            field=t['feature'][i]
            if field<0:
                return t['probability'][i]
            a,b=t['left'][i],t['right'][i]
            if identities[field] in dropped:
                w=t['weight']
                return (branch(a)*w[a]+branch(b)*w[b])/w[i]
            return branch(a if vector[field]<=t['threshold'][i] else b)
        raw.append(branch(0))
    return sum(raw)/len(raw)


def main():
    raw=read(CAPTURE)
    spec=read(MODELS)
    assert spec['code_sha']==raw['code']
    totals=Counter()
    ledger=[]
    matching=[]
    for row in raw['rows']:
        v=dict(zip(row['feature_names'],row['feature_values'],strict=True))
        ordinary=[leaf_total(item,v,()) for item in spec['heads']]
        wanted=[row[k]['ordinary'] for k in ('old_head','new_head')]
        assert all(abs(a-b)<1e-12 for a,b in zip(ordinary,wanted,strict=True))
        use=lambda pair: pair[0] if row['bridge_protects'] else min(pair)
        prior='S' if use(ordinary)>.5 and row['enough'] else 'C'
        assert prior==row['before_text']
        scope='development' if row['role']=='development' else 'supplement'
        truth=row['truth']
        totals[f'{scope}/n']+=1
        totals[f'{scope}/original/head_hit']+=prior==truth
        results={}
        for cut in ARMS:
            arm='+'.join(cut)
            pair=[leaf_total(forest,v,cut) for forest in spec['heads']]
            score=use(pair)
            grade='S' if score>.5 and row['enough'] else 'C'
            totals[f'{scope}/{arm}/head_hit']+=grade==truth
            if grade!=prior:
                kind='gain' if grade==truth else 'loss'
                totals[f'{scope}/{arm}/{prior}→{grade}/{kind}']+=1
                if row['prior']==truth and grade!=truth:
                    totals[f'{scope}/{arm}/{prior}→{grade}/correct_auto_at_risk']+=1
            results[arm]=dict(heads=pair,selected=grade)
        origin={k:row[k] for k in ('id','symbol','market','role','truth','prior','before_text','enough','bridge_protects')}
        ledger.append(origin|dict(old=ordinary,tests=results))
        if scope=='supplement' and prior!=truth:
            matching.append((row['symbol'],truth,prior,[round(x,3) for x in ordinary],
                             [k for k,v in results.items() if v['selected']==truth]))
    with (HERE/'形态输入单因素.json').open('x') as f:
        json.dump(dict(counter=dict(totals),models_sha=digest(MODELS),input_sha=digest(CAPTURE),
                       rows=ledger),f,indent=2,allow_nan=False,ensure_ascii=False)
    print(dict(totals),flush=True)
    print(matching,flush=True)


if __name__=='__main__':
    main()
