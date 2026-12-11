"""Measure count-rule correctness and parent-selection error independently."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from .audit import read, save
from .contracts import Context,digest
from .dl import assess
from core import teacher_v3_runtime as runtime


def run(study, source, out):
    trial=study/'V5/连续性核验';data=read(source/'读图行情.json')
    meta={m['n']:m for m in read(study/'manifest.json')}
    refs=read(trial/'开发父窗监督.json')
    cells={c['n']:c for c in read(study/'full-visits-cells.json') if c['dim']=='dl'}
    final={r['n']:r['values'] for r in read(trial/'父结构独立退离与前置否决/单路及给定入口计分.json')['details']}
    known=[];machine=[];stats=defaultdict(Counter)
    for ref in refs:
        n=ref['n'];c=cells[n];assert (ref['at'],ref['side'],ref['sha'])==(c['at'],c['side'],c['input_sha'])
        context=Context.freeze(data[str(n)],c['at'],c['side'],(ref['start'],ref['end']))
        result=assess(context,independent=True)
        # The premise is provided by an existing explicit parent ledger here;
        # the score proves duration logic only, not autonomous independence.
        known.append(dict(n=n,grade=result.grade,reference=c['reference'],facts=result.facts,parent=list(context.parent)))
        stats['reference_parent'].update(total=1,correct=result.grade==c['reference'])
    for n,c in cells.items():
        ds=data[str(n)];context=Context.freeze(ds,c['at'],c['side'])
        assert digest(context.dataset)==c['input_sha']
        parent=runtime.select_structure(dict(dataset=context.dataset,sha256=c['input_sha']),c['side'])['main']
        if parent:
            bound=Context.freeze(ds,c['at'],c['side'],parent)
            conditional=assess(bound,independent=True)
            grade=conditional.grade;count=conditional.facts['count']
        else:grade='待定';count=None
        baseline=final[n][f"{c['at']}_{c['side']}"]['dl']
        row=dict(n=n,symbol=meta[n]['symbol'],split=meta[n]['split'],at=c['at'],side=c['side'],
                 parent=parent,count=count,conditional_grade=grade,baseline=baseline,reference=c['reference'])
        machine.append(row)
        for scope in ('all',meta[n]['split']):
            stats['machine_parent_assumption/'+scope].update(total=1,correct=grade==c['reference'],
                baseline_correct=baseline==c['reference'],gain=grade==c['reference']!=baseline,
                loss=baseline==c['reference']!=grade)
    assert stats['reference_parent']=={'total':115,'correct':115}
    save(out/'dl_module_benchmark.json',dict(stats=stats,reference_parent_rows=known,machine_parent_rows=machine,
       warning='115/115 verifies the duration rule conditional on independently supplied parent evidence. Machine-parent counts are a diagnostic assuming independence, not an accepted automatic DL module. No gate or production change.'))
    print(dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
