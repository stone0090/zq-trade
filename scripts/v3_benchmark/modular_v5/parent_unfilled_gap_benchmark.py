"""Cached current-parent proposal and fixed-choice diagnostic, no model fit."""
import argparse,hashlib
from pathlib import Path
from collections import Counter
from .audit import read,save
from .contracts import Context,digest
from .parent_unfilled_gap import measure,choose
from .parent_pairwise import hit


def run(study,source,out):
    dest=out/'父窗未回补反向跳空';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    points=read(Path(ctl['context_receipts']))['records'];market=read(source/'读图行情.json');observations={};choices={};checks=Counter()
    for key,p in points.items():
        n=key.split('/')[0];ctx=Context.freeze(market[n],p['at'],p['side'],p['parent']);obs=p['lk_AB15_observation'];assert digest(ctx.dataset)==p['input_sha']
        if obs is None:
            assert p['parent'] is None;end=p['at']
        else:
            assert obs['span'][0]==p['parent'][0];end=obs['span'][1]
        r=measure(ctx,end);chosen,reason=choose(r,p['rear']);observations[key]=r.__dict__;choices[key]=dict(input_sha=p['input_sha'],old=p['parent'],new=chosen,reason=reason,prelaunch_measurement_end=end,rear=p['rear'])
        checks.update(contexts=1,measured=r.status=='measured',missing=r.status!='measured',changed=chosen!=p['parent'],rear_blocked=reason=='rear_not_contained')
        if r.status!='measured':continue
        for scale,offset,side in ((2.,17.,p['side']),(-2.,1000.,'short' if p['side']=='long' else 'long')):
            ds={**ctx.dataset,'bars':[]}
            for b in ctx.dataset['bars']:
                z={**b};hi,lo=b['High'],b['Low']
                z['Open']=offset+scale*b['Open'];z['Close']=offset+scale*b['Close'];z['High']=max(offset+scale*hi,offset+scale*lo);z['Low']=min(offset+scale*hi,offset+scale*lo);ds['bars'].append(z)
            c=Context.freeze(ds,p['at'],side,p['parent']);q=measure(c,end);assert q.facts['candidates']==r.facts['candidates'];assert choose(q,p['rear'])==(chosen,reason);checks['affine_mirror_choice_exact']+=1
    save(dest/'observations.json',observations);save(dest/'sealed_choices.json',choices)
    refs=read(study/'V5/连续性核验/开发父窗监督.json');stats=Counter();rows=[]
    for ref in refs:
        key=f"{ref['n']}/{ref['at']}_{ref['side']}";c=choices[key];r=observations[key];assert c['input_sha']==ref['sha'];old=c['old'] is not None and hit(c['old'],ref);new=c['new'] is not None and hit(c['new'],ref);pool=r['facts'].get('candidates',[]);covered=any(hit(p,ref) for p in pool)
        stats.update(cases=1,old_hit=old,new_hit=new,gain=new and not old,loss=old and not new,pool_hit=covered,pool_new=covered and not old,changed=c['old']!=c['new'])
        rows.append(dict(n=ref['n'],input_sha=ref['sha'],old=c['old'],new=c['new'],reference=[ref['start'],ref['end']],old_hit=bool(old),new_hit=bool(new),pool_hit=covered,reason=c['reason'],gaps=r['facts'].get('unfilled_gaps',[])))
    go=stats['new_hit']>stats['old_hit'] and stats['loss']==0
    save(dest/'coordinate_score.json',dict(stats=stats,rows=rows,checks=checks,automatic_insertion_gate=go,scope='115 existing development parent coordinates at supplied reference clocks; end/90-bar parity and both endpoints within3 use existing hit(). Not semantic certification or automatic six-grade/group acceptance. No new model, no full replay.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('gap current contexts',dict(checks),'coordinates',dict(stats),'full gate',go,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
