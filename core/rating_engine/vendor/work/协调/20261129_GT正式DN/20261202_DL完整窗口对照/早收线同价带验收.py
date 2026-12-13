"""Freeze and test the earlier already-paid same-band launch on the registered groups."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys

from 已验DL研究基线 import HERE,BASE,accepted,receipt
from 同价带先破与重复确认 import marketplace
from 早收线同价带实际重算 import PRECHECK,cold,proposals
from 旧突破候选回归验收 import check_before, read, write
from 尾段形态初判候选 import result

LOCK=HERE/'早收线同价带冻结.json'
PROOF=HERE/'早收线同价带完整预检.json'


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def code():
    files=(Path(__file__),PRECHECK,PROOF,HERE/'同价带先破与重复确认.py',
           HERE/'早收线同价带实际重算.py', HERE/'成交日否决的同段稳定性.py',
           HERE/'成交日否决新图'/'真实否决消融.json',HERE/'已验DL研究基线.py',
           HERE/'缺口先破正式候选冻结.json')
    return {str(p):sha(p) for p in files}


def freeze():
    evidence=read(PROOF)
    train=evidence['stats']['all']
    assert train['after']['dl_hit']==188
    assert len(train['gains'])==1 and not train['losses']
    isolated=read(HERE/'成交日否决新图'/'真实否决消融.json')['stats']
    assert isolated['n']==isolated['guarded']==7 and isolated['loss']==0
    write(LOCK,code())


def evaluate(role):
    assert read(LOCK)==code()
    locked=sha(LOCK)
    if role=='validation':
        control=read(HERE/'development-早收线同价带验收.json')
        assert control['seal']==locked and control['accepted']
    rows,old=accepted(role)
    cases=[]
    for item in rows:
        key=item['id']
        card=old[key]['prediction']
        if card['grades']['dl']=='S':
            cases.append(dict(id=key,chart=item['dataset'],source=item['input_sha'],
                point=BASE.points(card), label=None, scope=role))
    nominated={r['id']:proposals(r) for r in marketplace(cases)}
    chosen=[(r,nominated[r['id']][0]) for r in cases if len(nominated.get(r['id'],()))==1]
    details=[]
    updates={}
    if chosen:
        with ProcessPoolExecutor(min(5,len(chosen)),max_tasks_per_child=1) as pool:
            for (r,proof),actual in zip(chosen,pool.map(cold,chosen),strict=True):
                key=r['id']
                assert actual['sha']==r['source']
                check_before(old[key],actual['before'])
                begin,end=(result(actual[m]) for m in ('before','after'))
                if begin!=end:
                    updates[key]={field:actual['after'][field] for field in BASE.PUBLIC if field in actual['after']}
                if role=='development':
                    details.append(dict(symbol=r['chart']['symbol'],before=begin,after=end,
                                        old_group=actual['before']['prediction']['group'],
                                        new_group=actual['after']['prediction']['group'],cause=actual['stage']))
    report=BASE.scope_score(rows,old,old|updates)
    held=all(not v['losses'] for v in report.values())
    for v in report.values():
        v['gain_count']=len(v['gains'])
        v['loss_count']=len(v['losses'])
        if role=='validation':
            del v['gains'],v['losses']
    write(HERE/(role+'-早收线同价带验收.json'),dict(seal=locked,baseline=sha(receipt(role)),
                accepted=held,scanned=len(rows),long_grade=len(cases),preselected=len(nominated),
                nominated=len(chosen),changed=len(updates),score=report,details=details))
    if held:
        write(HERE/(role+'-早收线同价带已验更新.json'),
              dict(sealed=locked,baseline=sha(receipt(role)),outputs=updates))
    s=report['all']
    print(role,held,len(cases),len(chosen),len(updates),s['before']['dl_hit'],s['after']['dl_hit'],
          s['gain_count'],s['loss_count'],flush=True)


if __name__=='__main__':
    which=sys.argv[1]
    if which=='lock':
        freeze()
    else:
        assert which in ('development','validation')
        evaluate(which)
