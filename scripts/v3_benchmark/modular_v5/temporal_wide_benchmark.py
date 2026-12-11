"""Relative-time grouping only in the new fallback, with full-library scoring."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v4 import load
from .parent_pt_reactions import select as accepted_select
from .parent_wide_seed import select
from .temporal_wide_runtime import episode_scope,context_scope,predict
from .entry_assessment import before_pt
from .pt_retained_witness import review
from .parent_pairwise import hit
from core import teacher_v3_runtime as runtime


def run(study,source,out):
    dest=out/'宽种子相对时间分组';spec=read(dest/'spec.json');ctl=read(out/'active_research_control.json')
    assert ctl['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    models={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})};points=read(out/'当前逐维上下文/receipts.json');base=read(Path(ctl['predictions']))
    previous=out/'父窗外沿价位种子回退';wide=read(previous/'automatic_predictions.json');wide_points=read(previous/'given_contexts.json');wide_traces=read(previous/'selection_receipts.json')
    assert points['recipe']==ctl['variant'];original=runtime.select_structure;cache={};traces={};checks=Counter()
    def proposed(n,at,side):
        name=profiles[str(n)]['profile'];ctx=Context.freeze(market[str(n)],at,side);key='/'.join((name,digest(ctx.dataset),side))
        if key not in cache:
            snapshot=dict(dataset=ctx.dataset,sha256=digest(ctx.dataset));raw=original(snapshot,side);old,old_trace=accepted_select(snapshot,side,raw,models[name].pt['selector'])
            if key in wide_traces:
                wt=wide_traces[key];assert wt['base']==old['main'];w={**old,'main':wt['chosen']};checks['cached_wide_selections']+=1
            else:
                w,wt=select(snapshot,side,old,old_trace,models[name].pt['selector']);checks['new_context_old_selections']+=1
            with episode_scope():new,trace=select(snapshot,side,old,old_trace,models[name].pt['selector'])
            cache[key]=(old,w,new);traces[key]=dict(base=old['main'],wide=w['main'],new=new['main'],old_trace=wt,new_trace=trace)
        return cache[key]
    coordinates=Counter();coord_rows=[]
    for r in read(study/'V5/连续性核验/开发父窗监督.json'):
        old,w,new=proposed(r['n'],r['at'],r['side']);x=bool(old['main'] and hit(old['main'],r));z=bool(w['main'] and hit(w['main'],r));y=bool(new['main'] and hit(new['main'],r))
        coordinates.update(total=1,old=x,wide=z,new=y,gain=y and not x,loss=x and not y,changed=old['main']!=new['main'])
        coord_rows.append(dict(n=r['n'],old=old['main'],wide=w['main'],new=new['main'],reference=[r['start'],r['end']],old_hit=x,wide_hit=z,new_hit=y))
    save(dest/'coordinate_score.json',dict(stats=coordinates,rows=coord_rows));print('coordinates',coordinates,flush=True)
    given={};given_stats=defaultdict(Counter);given_hits=defaultdict(list)
    def assess(n,at,side):
        key=f'{n}/{at}_{side}'
        if key not in given:
            point=points['records'][key];old,w,new=proposed(n,at,side);assert old['main']==point['parent']
            if new==old:given[key]=dict(grades=point['grades'],parent=new['main'],reused='accepted')
            elif new==w and key in wide_points:given[key]={**wide_points[key],'reused':'wide_seed'}
            else:
                b=models[profiles[str(n)]['profile']];ctx=Context.freeze(market[str(n)],at,side)
                with context_scope(b):before=before_pt(ctx,b);g,t=review(ctx.dataset,at,side,before['pre_pt'],b.pt,b.stop,enabled=True,band_mode='candidate',close_tolerance=0)
                given[key]=dict(grades=g,parent=new['main'],pre_pt=before['pre_pt'],pt_review=plain(t),reused=False)
        return given[key]
    for c in cells:
        n=c['n'];key=f"{n}/{c['at']}_{c['side']}";old=points['records'][key]['grades'];g=assess(n,c['at'],c['side'])['grades'];wg=wide_points[key]['grades'];x=old[c['dim']]==c['reference'];y=g[c['dim']]==c['reference'];z=wg[c['dim']]==c['reference'];given_hits[n].append((x,z,y))
        for scope in ('all',by[n]['split'],c['dim']):given_stats[scope].update(cells=1,old_correct=x,wide_correct=z,new_correct=y,gain=y and not x,loss=x and not y,vs_wide_gain=y and not z,vs_wide_loss=z and not y)
    given_case_stats=defaultdict(Counter)
    for n,rr in given_hits.items():
        x=all(r[0] for r in rr);z=all(r[1] for r in rr);y=all(r[2] for r in rr)
        for scope in ('all',by[n]['split']):given_case_stats[scope].update(cases=1,old_exact=x,wide_exact=z,new_exact=y,gain=y and not x,loss=x and not y)
    save(dest/'given_score.json',dict(cells=given_stats,cases=given_case_stats));print('given',dict(given_case_stats),given_stats['all'],flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};retained_sentinel=bool(pred);filtered_sentinel=bool(pred);decisions=[];calls=[]
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];ds=market[key];requests={(b['bar'],b['direction']),(len(ds['bars'])-1,'long'),(len(ds['bars'])-1,'short')};states=[]
        for at,side in sorted(requests):
            old,w,new=proposed(n,at,side);states.append(dict(at=at,side=side,old=old['main'],wide=w['main'],new=new['main'],same_old=new==old,same_wide=new==w))
        same_old=all(s['same_old'] for s in states);same_wide=all(s['same_wide'] for s in states)
        active=any(s['old']!=s['new'] for s in states);filtered=any(s['wide']!=s['new'] for s in states)
        check=(active and same_wide and not retained_sentinel) or (filtered and same_old and not filtered_sentinel)
        if check or not (same_old or same_wide):
            def observe(fr,side,old,new,trace):
                at=len(fr['dataset']['bars'])-1;assert (at,side) in requests,'Unexpected context request invalidates cache equivalence'
                calls.append(dict(n=n,at=at,side=side,input_sha=fr['sha256'],old=old['main'],new=new['main'],status=trace['status']))
            result=predict(dict(dataset=ds,sha256=m['sha']),models[profiles[key]['profile']],observe)
            assert (result['bar'],result['direction'],result['grades'])==(b['bar'],b['direction'],assess(n,b['bar'],b['direction'])['grades'])
            if same_old:assert (result['grades'],result['research_horizon'])==(b['grades'],b['group'])
            if same_wide:assert (result['grades'],result['research_horizon'])==(wide[key]['grades'],wide[key]['group'])
            pred[key]=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],replayed=True)
            if active:retained_sentinel=True
            if filtered:filtered_sentinel=True
        elif same_old:pred[key]={**b,'replayed':False,'reused_from':'accepted'}
        else:pred[key]={**wide[key],'replayed':False,'reused_from':'wide_seed'}
        decisions.append(dict(n=n,states=states,same_accepted=same_old,same_wide=same_wide,replayed=pred[key]['replayed']));save(path,pred)
    save(dest/'automatic_predictions.json',pred);save(dest/'reuse_checks.json',decisions);save(dest/'runtime_context_calls.json',calls);save(dest/'given_contexts.json',given);save(dest/'selection_receipts.json',traces);save(dest/'selection_cache_checks.json',checks)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];w=wide[str(n)];a=pred[str(n)];x=score_case(b,cs);z=score_case(w,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],wide_exact=z['exact'],new_exact=y['exact'],old_flat=x['correct'],wide_flat=z['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],wide_group=w['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],vs_wide_gain=y['exact'] and not z['exact'],vs_wide_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,wide=w,new=a,old_exact=x['exact'],wide_exact=z['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
