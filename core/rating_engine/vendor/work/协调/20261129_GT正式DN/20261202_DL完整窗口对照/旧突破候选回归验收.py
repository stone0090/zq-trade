"""Score the unchanged locked clock candidate against historical and full public receipts."""
from pathlib import Path
import sys

from 旧突破首次失守候选 import (
    BASE, HERE, LOCK, accepted, candidates, checksum, one_each, read, receipt, result, stamp, write,
)

REQUIRED = ('prediction', 'sf_observation', 'ty_observation')


def check_before(frozen, replay):
    available = [name for name in BASE.PUBLIC if name in frozen]
    assert set(REQUIRED) <= set(available) <= replay.keys()
    for name in available:
        if frozen[name] != replay[name]:
            raise ValueError('Baseline cold run differs in public field ' + name)
    return sorted(set(BASE.PUBLIC) - set(available))


def evaluate(role):
    assert read(LOCK) == stamp()
    sealed = checksum(LOCK)
    scorer = checksum(Path(__file__))
    if role == 'validation':
        dev = read(HERE/'development-旧突破首次失守验收.json')
        aux = read(HERE/'旧突破首次失守补证.json')
        assert sealed == dev['lock'] == aux['lock'] and dev['scorer'] == scorer
        assert dev['accepted'] and aux['report']['strict_gain']>0 and not aux['report']['strict_loss']
    batch, baseline = accepted(role)
    work = [dict(id=r['id'], chart=r['dataset'], source=r['input_sha']) for r in batch]
    nominations = candidates(work)
    verified = one_each([r for r,_ in nominations])
    changes = {}
    details = [] if role=='development' else None
    for row, details_nomination in nominations:
        ident = row['id']
        replay = verified[ident]
        assert replay['sha'] == row['source']
        first, second = (replay[mode] for mode in ('before', 'after'))
        excluded = check_before(baseline[ident], first)
        assert set(REQUIRED) <= second.keys()
        compared = {k:second[k] for k in BASE.PUBLIC if k in second}
        if any(first.get(name) != second.get(name) for name in BASE.PUBLIC):
            changes[ident] = compared
        if details is not None:
            details.append(dict(id=ident, symbol=row['chart']['symbol'],
                                nomination=details_nomination, first=result(first),
                                second=result(second), absent_old_display_fields=excluded,
                                baseline=first, candidate=second))
    report = BASE.scope_score(batch,baseline,baseline|changes)
    good = all(not a['losses'] for a in report.values())
    for scope in report.values():
        scope['gain_count']=len(scope['gains'])
        scope['loss_count']=len(scope['losses'])
        if role=='validation':
            del scope['gains'],scope['losses']
    snapshot = dict(lock=sealed,scorer=scorer,base=checksum(receipt(role)),
                    scanned=len(batch),nominated=len(nominations),actual_changes=len(changes),
                    accepted=good,score=report,design_details=details)
    write(HERE/(role+'-旧突破首次失守验收.json'), snapshot)
    summary = report['all']
    if role=='validation' and good and summary['gain_count']>0:
        write(HERE/'旧突破首次失守已验更新.json',dict(lock=sealed,scorer=scorer,updated=changes))
    print(role,good,len(nominations),len(changes),summary['before']['dl_hit'],
          summary['after']['dl_hit'],summary['gain_count'],summary['loss_count'],flush=True)


if __name__=='__main__':
    role = sys.argv[1]
    assert role in ('development','validation')
    evaluate(role)
