"""Research membership v2 protects both independent test cohorts.

Loading development/validation examines only sealed exclusions and market
identities. A separate audit checks reference/forecast files and all release
dependencies without running or changing the public release.
"""
from core.rating_engine.paths import REPO_ROOT
from collections import Counter
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent

def local_module(name,filename):
    spec=spec_from_file_location(name,ROOT/filename)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

scope=local_module('phase1_membership','07_启用研究范围.py')
read,sha,save_once=scope.read,scope.sha,scope.save_once
MAIN=scope.OUT/'启用研究范围封存.json'
BROAD=scope.OUT/'新独立测试排除摘要.json'
SHAPES=ROOT/'补充PT盲测/补充测试仅排除信息.json'
ACTIVE=scope.OUT/'两批新测试隔离与研究范围封存.json'
SPLITS={'development':182,'validation':48}
PROTECT=scope.MATCH_FIELDS+('provider_response_sha','raw_sha')


def receipt_identity():
    original,broad,shape = map(read,(MAIN,BROAD,SHAPES))
    assert original['release']==scope.RELEASE
    assert sha(BROAD)==original['files'][BROAD.name]
    assert shape['authorization_sha']==sha(MAIN)
    assert len(broad['rows'])==broad['n']==48
    assert len(shape['members'])==shape['n']==19
    scope.deny_overlap(broad['rows'],shape['members'],tuple(k for k in PROTECT if k!='market_day'))
    return original, broad, shape


def audit_batch(root, expected, protected_rows):
    reference=root/'人工GT封存.json'
    refs=read(reference)
    assert refs['n']==expected
    for name,wanted in refs['files'].items():
        assert sha(root/name)==wanted
    prediction=root/'基线/正式基线预测封存.json'
    predicted=read(prediction)
    assert predicted['release']==scope.RELEASE and predicted['n']==expected
    assert predicted['reference_seal_sha']==sha(reference)
    assert len(predicted['prediction_files'])==expected
    assert set(predicted['prediction_files'])=={r['id'] for r in protected_rows}
    for row_id,wanted in predicted['prediction_files'].items():
        assert sha(root/'基线'/(row_id+'.json'))==wanted
    result=root/'正式基线计分.json'
    report=read(result)
    assert report['prediction_seal_sha']==sha(prediction)
    assert report['breakdown']['all']['whole']['total']==expected
    row_map={r['id']:r for r in protected_rows}
    for r in read(root/'inputs.json')['cases']:
        assert scope.digest(r['dataset'])==row_map[r['id']]['raw_sha']
    return dict(size=expected,ref=sha(reference),prediction=sha(prediction),score=sha(result))


def build():
    original,broad,shape = receipt_identity()
    official=local_module('formal_cli',
        str(REPO_ROOT / 'scripts/legacy/gt_rating_173.py'))
    assert official.RELEASE_SHA==scope.RELEASE
    assert sha(official.WORKER)==official.WORKER_SHA
    production=official.WORKER.parent/'发布封存.json'
    assert sha(production)==official.RELEASE_SHA
    release=read(production)
    for source,wanted in release['files'].items():
        path=Path(source)
        assert sha(path)==wanted,path.name
    partitions={role:scope.load_split(role) for role in SPLITS}
    protected={'broad_test':broad['rows'],'platform_test':shape['members']}
    membership=list(map(scope.identity,partitions['development']+partitions['validation']))
    for rows in protected.values():
        scope.deny_overlap(membership,rows,PROTECT)
    checks={
        'broad_test':audit_batch(ROOT/'封存-48',48,protected['broad_test']),
        'platform_test':audit_batch(ROOT/'补充PT盲测/封存-19',19,protected['platform_test'])
    }
    assert broad['reference_seal_sha']==checks['broad_test']['ref']
    assert shape['sealed_reference_sha']==checks['platform_test']['ref']
    release_cache=scope.FORMAL/'all-核验.json'
    old=read(release_cache)
    assert old['release']==official.RELEASE_SHA
    cache_50=scope.FORMAL/'固定50例核验.json'
    old50=read(cache_50)
    assert old50['release']==official.RELEASE_SHA and sha(cache_50)==original['old50_replay_sha']
    for r in partitions['development']+partitions['validation']:
        assert sha(Path(r['source_receipt']['path']))==r['source_receipt']['sha']
    checksums={str(p.relative_to(ROOT)):sha(p) for p in (MAIN,BROAD,SHAPES,Path(__file__))}
    active=dict(release=official.RELEASE_SHA,worker=official.WORKER_SHA,release_file_count=len(release['files']),
           groups={**SPLITS,'broad_test':48,'platform_test':19},
           prior=sha(MAIN),historical_180=sha(release_cache),historical_50=sha(cache_50),
           tests=checks,guard_fields=list(PROTECT),checksums=checksums)
    save_once(ACTIVE,active)
    print(dict(active_groups=active['groups'],release=active['release'],release_original_files=len(release['files'])),flush=True)


def load_split(role):
    if role not in SPLITS:
        raise ValueError('Only sealed development and validation are research inputs')
    active=read(ACTIVE)
    for name,wanted in active['checksums'].items():
        assert sha(ROOT/name)==wanted
    original,broad,shape=receipt_identity()
    rows=scope.load_split(role)
    assert len(rows)==active['groups'][role]==SPLITS[role]
    prepared=list(map(scope.identity,rows))
    for test_group in (broad['rows'],shape['members']):
        scope.deny_overlap(prepared,test_group,PROTECT)
    return rows


def check():
    for role in ('test','blind-04','blind-05','broad_test','platform_test'):
        try:
            load_split(role)
        except ValueError:
            pass
        else:
            raise AssertionError('A sealed test role is loadable for research')
    for role,count in SPLITS.items():
        rows=load_split(role)
        assert len(rows)==count
        print(role,len(rows),dict(Counter(r['origin'] for r in rows)),flush=True)
    original,broad,shape=receipt_identity()
    mimic=[{**shape['members'][0],'id':'ADVERSARIAL-RENAMED-ID'}]
    try:
        scope.deny_overlap(mimic,shape['members'],PROTECT)
    except ValueError:
        print('protected identity also rejected under altered row id',flush=True)
    else:
        raise AssertionError('Holdout admission must reject alias identifiers')


if __name__=='__main__':
    {'build':build,'check':check}[sys.argv[1]]()
