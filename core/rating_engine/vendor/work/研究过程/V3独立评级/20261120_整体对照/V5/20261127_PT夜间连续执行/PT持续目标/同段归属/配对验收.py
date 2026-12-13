"""Compare event and price-only representations on the same registered window pairs."""
from core.rating_engine.paths import REPO_ROOT
from collections import Counter
from pathlib import Path
import runpy
import sys

ROOT=Path(__file__).resolve().parent
NIGHT=ROOT.parents[1]
LOCAL=REPO_ROOT
sys.path[:0]=[str(LOCAL)]
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from 往返事实 import facts,vector
ref=runpy.run_path(str(NIGHT/'55_旧库固定分母与DL逐例锁.py'))
scope=ref['scope']
SOURCE=NIGHT.parent/'模块化研究/DL左段起点离开与重返/原价区重返逐例.json'
FAMILIES=('price_only','with_returns')


def prepare(role):
    valid={item['old_index']:item for item in scope.load_split(role) if 'old_index' in item}
    pairs=[p for p in scope.read(SOURCE)['rows'] if p['split']==role]
    records=[]
    for pair in pairs:
        x=valid[pair['n']]
        assert x['label_origin']==pair['annotation_sha']
        ds=x['dataset']
        context=Context.freeze(ds,pair['at'],pair['side'])
        assert digest(context.dataset)==pair['input_sha']
        evidence=facts(context.dataset['bars'],pair['early'],pair['late'],pair['measured_end'])
        marks=pair['keep']
        records.append(dict(n=pair['n'],symbol=ds['symbol'].upper(),market=ds['market'],source=pair['cluster'],
                    keep=marks,identity=pair['input_sha'],evidence=evidence))
    assert len(records)==(43 if role=='development' else 23)
    return records


def fit(rows,family):
    usable=[r for r in rows if r['evidence']]
    data=[vector(r['evidence'],family) for r in usable]
    y=[int(r['keep']) for r in usable]
    scale=StandardScaler().fit(data)
    estimator=LogisticRegression(C=.30,solver='lbfgs',class_weight='balanced',max_iter=500)
    estimator.fit(scale.transform(data),y)
    return dict(family=family,coef=list(map(float,estimator.coef_[0])),
                mean=list(map(float,scale.mean_)),scale=list(map(float,scale.scale_)),
                intercept=float(estimator.intercept_[0]))


def compare(model,row):
    if not row['evidence']:
        return None
    x=vector(row['evidence'],model['family'])
    margin=model['intercept']+sum(b*(q-u)/s for b,q,u,s in
                    zip(model['coef'],x,model['mean'],model['scale'],strict=True))
    return None if abs(margin)<1e-10 else margin>0


def outcome(rows,fit_all=None):
    per={}
    for family in FAMILIES:
        tally={'keep':Counter(),'drop':Counter()}
        result=[]
        for row in rows:
            model=fit_all[family] if fit_all else fit([p for p in rows if
                p['source']!=row['source'] and (p['market'],p['symbol'])!=(row['market'],row['symbol'])],family)
            answer=compare(model,row)
            group=tally['keep' if row['keep'] else 'drop']
            group.update(n=1,correct=answer==row['keep'],unknown=answer is None)
            result.append(dict(n=row['n'],identity=row['identity'],should_keep=row['keep'],keep=answer))
        per[family]=dict(tallies=tally,rows=result)
    return per


def study(role):
    policy=dict(code=scope.sha(Path(__file__)),facts=scope.sha(ROOT/'往返事实.py'),source=scope.sha(SOURCE),
                membership=scope.sha(scope.ACTIVE),threshold=.5,not_test67=True)
    frozen=ROOT/'分界模型冻结.json'
    if role=='validation':
        lock=scope.read(frozen)
        assert lock['policy']==policy
        stats=outcome(prepare(role),lock['models'])
    else:
        records=prepare(role)
        stats=outcome(records)
        scope.save_once(frozen,dict(policy=policy,models={c:fit(records,c) for c in FAMILIES},
                                    developed=len(records)))
    scope.save_once(ROOT/(role+'实际两窗验收.json'),dict(policy=policy,res=stats))
    print(role,{name:v['tallies'] for name,v in stats.items()},flush=True)


if __name__=='__main__':
    study(sys.argv[1])
