"""Use the verified second-release research results without replaying unchanged cases."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json

from 重启短窗候选 import BASE, HERE, LOCK, SAVE, read, spec, warm

CACHE=HERE/'重启短窗已验评分.json'


def receipt(role):
    return HERE/(role+'-重启短窗验收.json')


def fingerprint(file):
    return sha256(file.read_bytes()).hexdigest()


def audit(role,records,previous,result):
    reported=read(receipt(role))
    assert reported['accepted']
    revised=previous|result
    assert BASE.scope_score(records,previous,revised)['all']['after']==reported['score']['all']['after']
    return revised


def accepted(role):
    assert role in ('development','validation') and read(LOCK)==spec()
    data=read(CACHE)
    assert data['lock']==fingerprint(LOCK)
    assert data['hashes'][role]==fingerprint(receipt(role))
    old,data_before=BASE.accepted(role)
    outputs=audit(role,old,data_before,data['groups'][role])
    return old,outputs


def store():
    assert read(LOCK)==spec()
    groups={}
    hashes={}
    for role in ('development','validation'):
        path=receipt(role)
        data=read(path)
        assert data['accepted']
        hashes[role]=fingerprint(path)
        records,previous=BASE.accepted(role)
        changes={}
        if data['changes']:
            reviews={r['symbol']:r for r in data['review']}
            assert len(reviews)==data['changes']==data['cold_checks']
            changed=[r for r in records if r['dataset']['symbol'] in reviews and
                     previous[r['id']]['prediction']==reviews[r['dataset']['symbol']]['before']]
            assert len(changed)==data['changes']
            with ProcessPoolExecutor(len(changed)) as pool:
                jobs=pool.map(warm,(r['dataset'] for r in changed),(previous[r['id']] for r in changed))
                for r,done in zip(changed,jobs,strict=True):
                    expected=reviews[r['dataset']['symbol']]
                    output=done['output']
                    comparable=json.loads(json.dumps(done,allow_nan=False))
                    assert comparable['output']['prediction']==expected['after']
                    assert comparable['proof']==expected['proof']
                    changes[r['id']]=comparable['output']
        audit(role,records,previous,changes)
        groups[role]=changes
    SAVE(CACHE,dict(lock=fingerprint(LOCK),hashes=hashes,groups=groups))
    print({k:len(v) for k,v in groups.items()},flush=True)


if __name__=='__main__':
    store()
