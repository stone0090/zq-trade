"""Read the latest protected strict DL candidate and unchanged frozen inputs."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
LAST=HERE.parent/'20261201_DL往返归属'
SUPPLEMENT=HERE.parent/'20261201_DL起点配对'
sys.path.insert(0,str(LAST))
from 回访保留独立释放 import BASE,FOLLOW,LOCK,baseline,files,metrics,points,read
from 冻结评测 import expected


def previous(role):
    assert read(LOCK)==files()
    rows,old=baseline(role)
    report=read(LAST/(role+'-独立释放保留验收.json'))
    new=old|{k:v['output'] for k,v in report['actual'].items()}
    assert metrics(rows,new)[0]==report['after']
    return rows,new


def extra():
    added=read(SUPPLEMENT/'跨市场补证裸图输入.json')
    pairs=read(SUPPLEMENT/'未回补整根缺口全补证对照.json')['supplemental']
    charts={r['symbol']:r for r in added}
    replays=read(LAST/'候选行情冷算验收.json')['actual']
    cold={x['symbol']:x['receipt']['updated']['prediction'] for x in replays if x['phase']=='supplement'}
    for a in pairs:
        r=charts[a['symbol']]
        if a['same_entry']:
            grade=cold[a['symbol']]['grades']['dl'] if a['symbol'] in cold else a['before']
            yield dict(id=r['prefix']['sha256'], symbol=a['symbol'], role='auxiliary',
                       dataset=r['prefix']['dataset'], aligned=True, recorded=a['truth'],
                       grade=grade, p=tuple(a['coords']), end=r['end'])
