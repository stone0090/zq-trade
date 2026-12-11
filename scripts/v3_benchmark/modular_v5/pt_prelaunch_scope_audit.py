"""Queue one possible PT cutoff factor without fitting or changing inference."""
from pathlib import Path
import argparse
from collections import Counter
from .audit import read,save
from .contracts import Context,digest
from .lk_prelaunch import measure_entry


def run(study,source,out):
    ctl=read(out/'active_research_control.json');points=read(Path(ctl['context_receipts']))['records'];market=read(source/'读图行情.json');rows=[];stats=Counter()
    for key,p in points.items():
        n=key.split('/')[0];ctx=Context.freeze(market[n],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha'];launch=len(ctx.dataset['bars'])-int(measure_entry(ctx.dataset['bars'],ctx.side)['proposal_bars']);parent=p['parent'];old=None if parent is None else [parent[0],min(parent[1],ctx.at-1)];new=None if old is None else [old[0],min(old[1],launch-1)]
        changed=old!=new;stats.update(contexts=1,long_contexts=ctx.side=='long',changed=changed,long_changed=changed and ctx.side=='long',short_changed=changed and ctx.side=='short')
        if changed:rows.append(dict(key=key,input_sha=p['input_sha'],at=ctx.at,side=ctx.side,parent_hypothesis=parent,old_measurement=old,prelaunch_measurement=new,heuristic_launch=launch,removed_bars=old[1]-new[1],retains_minimum6=new[1]-new[0]>=5))
    save(out/'PT启动前测量范围预检.json',dict(stats=stats,changed_rows=rows,scope='Market-only scope availability preflight, no grade model, policy change or automatic score claim. Existing main PT61 drop5 direct fields but its object window may include first launch bars. Prior35-head prelaunch experiments remain historical controls; do not replay them.'))
    print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
