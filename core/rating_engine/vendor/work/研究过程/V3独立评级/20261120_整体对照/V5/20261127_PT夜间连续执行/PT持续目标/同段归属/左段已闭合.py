"""Require closure before the original window when bringing in earlier PT evidence."""
from collections import Counter
from pathlib import Path
import sys

from 配对验收 import prepare, scope, ref

HERE = Path(__file__).resolve().parent
NIGHT = HERE.parents[1]
BASE = NIGHT/'PT整库验收/合并候选'
RULE = HERE/'已闭合追加规则.json'


def closed_before_boundary(evidence):
    if evidence is None:
        return False
    left, boundary = evidence['start'], evidence['late']
    return any(left<=origin<departure<back<boundary
               for _,departure,back,origin in evidence['completed_roundtrips'])


def pair_checks(role):
    rows=prepare(role)
    detail=scope.read(HERE/(role+'实际两窗验收.json'))['res']['with_returns']
    counts=Counter()
    for row,old in zip(rows,detail['rows'],strict=True):
        assert row['identity']==old['identity'] and row['keep']==old['should_keep']
        after=old['keep'] is True and closed_before_boundary(row['evidence'])
        tag='same' if row['keep'] else 'prior_run'
        counts.update({tag:1,tag+'/old_correct':old['keep']==row['keep'],
                       tag+'/new_correct':after==row['keep']})
    return dict(counts)


def real(role):
    row_receipt=HERE/(role+'归属接回PT.json')
    cached=scope.read(row_receipt)
    assert cached['scope']==scope.sha(scope.ACTIVE)
    report=dict(rule=scope.sha(Path(__file__)), source=scope.sha(row_receipt),
                scope=scope.sha(scope.ACTIVE), role=role)
    if role=='development':
        scope.save_once(RULE,dict(rule=report['rule'],scope=report['scope'],
             predecessor=cached['decision']))
    else:
        pinned=scope.read(RULE)
        assert pinned==dict(rule=report['rule'],scope=report['scope'],predecessor=cached['decision'])
        assert scope.read(HERE/'development左段已闭合.json')['gates']['development_advance']
    before={}
    result={}
    gt={}
    decisions={}
    for row in scope.load_split(role):
        ident=row['id']
        old=scope.read(BASE/role/(ident+'.json'))['prediction']
        before[ident]=old
        result[ident]=old
        gt[ident]=row['reference']
        proof=cached['assessed'].get(ident)
        if not proof or not proof['changed']:
            continue
        next_=cached['pred'][ident]
        assert ref['point'](old)==ref['point'](next_)
        assert all(old['grades'][d]==next_['grades'][d] for d in ('dl','lk'))
        accepted=closed_before_boundary(proof['same_range_facts'])
        if accepted:
            result[ident]=next_
        decisions[ident]=dict(accepted=accepted, proposed=next_)
    old=ref['score'](before,gt)
    new=ref['score'](result,gt)
    passed=(new['prefix']['pt']['correct']>old['prefix']['pt']['correct'] and
            new['whole']['correct']>=old['whole']['correct'])
    merged=dict(**report, gates=dict(development_advance=passed),
                pairs=pair_checks(role), baseline=old,candidate=new,decisions=decisions)
    scope.save_once(HERE/(role+'左段已闭合.json'),merged)
    print(role,merged['pairs'],flush=True)
    print(role,[(v['prefix']['pt']['correct'],v['whole']['correct']) for v in (old,new)],flush=True)


if __name__=='__main__':
    real(sys.argv[1])
