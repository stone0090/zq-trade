"""Cold-score the separately protected S/C reclassification arms."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys

import joblib
import numpy as np

from 成交分段对照 import HERE, PREVIOUS, partition, rows, read, arithmetic, feature, method
from 真实九十根初判候选 import BASE, SAVE, upstream, promote
from 同价配对的九十根初判 import external, sources_with_fixed_reference

FIT=HERE/'成交分段两头模型.joblib'
FIT_CHECK=HERE/'成交分段拟合预检.json'
LOCK=HERE/'成交分段候选冻结.json'
LEAVE=HERE/'成交分段留出对照.json'


def decide(prior,old_score,segmented_score):
    if prior=='S' and max(old_score)<=.20 and max(segmented_score)<=.10:
        return 'C'
    if prior=='C' and min(old_score)>=.90 and min(segmented_score)>=.90:
        return 'S'
    return None


def heads(fits,x):
    return [float(model.predict_proba([x])[0,1]) for model in fits]


def fit():
    receipt=read(LEAVE)
    pairs=defaultdict(dict)
    for r in receipt['rows']:
        key=tuple(r[k] for k in ('scheme','id','role','symbol','prior','truth'))
        pairs[key][r['arm']]=r['score']
    development=[]
    for (scheme,_,role,symbol,prior,truth),pair in pairs.items():
        if role=='development' and decide(prior,pair['a'],pair['b']):
            development.append((scheme,symbol,prior,truth))
    assert not development,development

    cases=list(rows())
    dev=[r for r in cases if r['role']=='development']
    assert len(dev)==185
    xb=np.stack([r['b'] for r in dev])
    count=Counter(r['group'] for r in dev)
    w=[1/count[r['group']] for r in dev]
    y=[r['y'] for r in dev]
    fitted=[method(kind).fit(xb,y,sample_weight=w) for kind in ('extra-trees','hist')]
    old=joblib.load(PREVIOUS/'真实九十根两头模型.joblib')
    moved=[]
    for r in cases:
        a,b=heads(old,r['a']),heads(fitted,r['b'])
        g=decide(r['prior'],a,b)
        if not g:
            continue
        assert r['role']!='development' and g==r['truth'],(r['symbol'],g,r['truth'])
        moved.append({k:r[k] for k in ('id','symbol','prior','truth','role')} |
                     dict(grade=g,base_model=a,segmented_model=b))
    assert moved and not FIT.exists()
    joblib.dump(fitted,FIT)
    SAVE(FIT_CHECK,dict(train=len(dev),holdout_wrong=len(development),moved=moved))
    print([(x['symbol'],x['prior'],x['grade']) for x in moved],flush=True)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def spec():
    assert read(upstream.LOCK)==upstream.definitions()
    files=[Path(__file__).resolve(),HERE/'成交分段对照.py',LEAVE,FIT,FIT_CHECK,upstream.LOCK,
           PREVIOUS/'真实九十根初判冻结.json',PREVIOUS/'真实九十根两头模型.joblib',
           PREVIOUS/'同价配对的九十根初判.py',HERE/'同价持续新图人工冻结.json',
           HERE/'同价持续新图裸图输入.json',PREVIOUS/'新分歧人工冻结.json',
           PREVIOUS/'新分歧裸图输入.json']
    return {str(p):digest(p) for p in files}


@lru_cache(maxsize=1)
def models():
    return joblib.load(PREVIOUS/'真实九十根两头模型.joblib'),joblib.load(FIT)


def warm(chart,state):
    from v3_entry_events import measure_entry
    old,combined=models()
    p=state['prediction']
    prior=p['grades']['dl']
    at,side,sha=BASE.points(p)
    if prior not in ('C','S') or side not in ('long','short'):
        return None
    raw=chart['bars'][:at+1]
    end=at-int(measure_entry(raw,side)['proposal_bars'])
    matrix=arithmetic(raw,side)
    f=feature(matrix,end)
    g=partition(matrix,end)
    if f is None or g is None:
        return None
    a,b=heads(old,f),heads(combined,np.r_[f,g])
    grade=decide(prior,a,b)
    if grade is None:
        return None
    proof=dict(q=end-89,end=end,side=side,grade=grade,base_model=a,segmented_model=b)
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        res=BASE.apply(w,chart,state,proof) if grade=='C' else promote(w,chart,state,proof)
    res=res['output']
    assert BASE.points(res['prediction'])==(at,side,sha) and res['prediction']['grades']['dl']==grade
    return dict(proof=proof,output=res)


def cold(chart):
    models()
    orig=upstream.check(chart,False)
    baseline=orig['after']
    new=warm(chart,baseline)
    return dict(before=baseline,after=new['output'] if new else baseline,change=new,sha=orig['sha'])


def official(role):
    if role=='validation':
        assert read(HERE/'development-成交分段验收.json')['accepted']
        scores=read(HERE/'成交分段补证验收.json')['tally']
        assert scores.get('gain',0)>0 and not scores.get('loss',0),scores
    records,state=BASE.accepted(role)
    assert not read(upstream.HERE/(role+'-同段支撑已起验收.json'))['changes']
    with ProcessPoolExecutor(6) as pool:
        outputs=pool.map(warm,(r['dataset'] for r in records),(state[r['id']] for r in records),chunksize=4)
        changed={r['id']:v for r,v in zip(records,outputs,strict=True) if v}
    reviewed=BASE.scope_score(records,state,state|{k:v['output'] for k,v in changed.items()})
    accepted=not any(value['losses'] for value in reviewed.values())
    if changed:
        affected=[r for r in records if r['id'] in changed]
        with ProcessPoolExecutor(min(6,len(affected))) as pool:
            outputs=pool.map(cold,(r['dataset'] for r in affected))
            for r,result in zip(affected,outputs,strict=True):
                new=result['change']
                v=changed[r['id']]
                assert result['sha']==r['input_sha'] and new['proof']==v['proof']
                assert all(new['output'][key]==v['output'][key] for key in BASE.PUBLIC)
    for row in reviewed.values():
        if role=='validation':
            row['gain_count']=len(row.pop('gains'))
            row['loss_count']=len(row.pop('losses'))
    SAVE(HERE/(role+'-成交分段验收.json'),dict(accepted=accepted,changes=len(changed),score=reviewed))
    print(role,accepted,len(changed),reviewed['all']['before']['dl_hit'],
          reviewed['all']['after']['dl_hit'],flush=True)


def supplement():
    precheck=read(FIT_CHECK)
    targets={r['id'] for r in precheck['moved']}
    samples=[dict(symbol=r['chart']['symbol'],ref=tuple(r['entry']),chart=r['chart'],
                  scope='prior_supplement',truth=r['truth'])
             for r in [*sources_with_fixed_reference(),*external()] if r['id'] in targets]
    for folder,stem in ((PREVIOUS,'新分歧'),(HERE,'同价持续新图')):
        frozen=read(folder/(stem+'人工冻结.json'))
        raw=folder/(stem+'裸图输入.json')
        assert digest(raw)==frozen['input_sha']
        labels=frozen['ref']
        for r in read(raw):
            sha=r['prefix']['sha256']
            if labels[sha] is not None:
                samples.append(dict(symbol=r['symbol'],ref=(r['at'],r['side'],sha),chart=r['full'],
                                    truth=labels[sha],scope=stem))
    tally=Counter()
    results=[]
    with ProcessPoolExecutor(6) as pool:
        scores=pool.map(cold,(r['chart'] for r in samples))
        for r,out in zip(samples,scores,strict=True):
            p,q=(out[name]['prediction'] for name in ('before','after'))
            coord=BASE.points(p)
            assert BASE.points(q)==coord
            same=coord==r['ref']
            a,b=(v['grades']['dl'] for v in (p,q))
            scope=r['scope']
            tally['n']+=1
            tally[scope+'/n']+=1
            for flag,value in (('aligned',same),('before',same and a==r['truth']),
                               ('after',same and b==r['truth'])):
                tally[flag]+=value
                tally[scope+'/'+flag]+=value
            if same and b!=a:
                label='gain' if b==r['truth'] else 'loss'
                tally[label]+=1
                tally[scope+'/'+label]+=1
            row={k:v for k,v in r.items() if k!='chart'}|dict(aligned=same,before=a,after=b,
                        proof=out['change']['proof'] if out['change'] else None,input_sha=out['sha'])
            results.append(row)
            print(row['symbol'],scope,same,a,b,r['truth'],flush=True)
    SAVE(HERE/'成交分段补证验收.json',dict(tally=dict(tally),rows=results))
    print(dict(tally),flush=True)


if __name__=='__main__':
    role=sys.argv[1]
    if role=='fit':
        fit()
    elif role=='lock':
        SAVE(LOCK,spec())
    else:
        assert read(LOCK)==spec()
        if role=='supplement':
            supplement()
        else:
            assert role in ('development','validation')
            official(role)
