"""Prepare eligible paired controls without consulting validation or test cases."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT/('20261201_DL'+name)) for name in ('模块独立评测','早期分类输入')]
from DL模块评测 import EARLY, WINDOW, development, read
from 早期DL入力取证 import inputs

DOCUMENTED = WINDOW/'同入口窗口覆盖.json'
CLASSIFICATION = ROOT/'20261201_DL模块独立评测'/'判级首错回归.json'


def source_rows():
    charts = {r['id']:r for r in inputs() if r['role']!='development'}
    train = {r['id']:r for r in development()}
    reason = {r['id']:r for r in read(CLASSIFICATION)['rows']}
    for listed in read(DOCUMENTED)['rows']:
        key=listed['id']
        entry=(listed['at'],listed['side'])
        left,right=listed['human'],listed['human_end']
        role='development' if listed['role']=='development' else 'independent'
        if role=='development':
            row = train[key]
            target = row['reference'][:3]
            full = row['chart']
            trained = row['automatic_grade']
            aligned = row['point']==target
        else:
            row=charts[key]
            target = tuple(row['point'])
            full=row['chart']
            trained = reason.get(key,{}).get('auto')
            aligned = True  # target coordinate for the diagnostic; full automatic check is separate
        assert target[:2]==entry
        a,b=left,right
        qualified=bool(aligned and 0<=a<=b==listed['e']<entry[0])
        yield dict(id=key,role=role,symbol=full['symbol'],chart=full,target=target,
                   reference_window=(a,b),observed_end=listed['e'],expected=listed['truth'],
                   baseline_grade=trained,active_before=bool(reason.get(key)),qualified=qualified)
