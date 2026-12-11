"""Sequential single-factor arms: close episode grouping, then B->A policy."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v4 import load
from .research_runtime_v3 import context_scope
from .lk_price_binding import selected_band
from .pt_retained_witness import measured_tests
from .pt_episodes import tests
from .pt_episode_trial import review,predict
from v3_entry_events import measure_entry


def run(study,source,out):
    dest=out/'PT收线退离与评级分离';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    market=read(source/'读图行情.json');meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json')
    profiles=read(study/'learned-events.json');models={name:load(study,name) for name in sorted({r['profile'] for r in profiles.values()})}
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant']
    parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')};objects=read(out/'PT分层/candidate_audit_v2.json')['rows'];observed={}
    def observations(n,at,side):
        key=f'{n}/{at}_{side}'
        if key in observed:return observed[key]
        b=models[profiles[str(n)]['profile']];point=points['records'][key];ctx=Context.freeze(market[str(n)],at,side,point['parent'])
        assert digest(ctx.dataset)==point['input_sha']
        price=selected_band(ctx.dataset,at,side,ctx.parent,b.pt['selector'])
        if price is None:observed[key]=None;return None
        launch=len(ctx.dataset['bars'])-int(measure_entry(ctx.dataset['bars'],side)['proposal_bars'])
        start=ctx.parent[0];end=min(ctx.parent[1],launch-1);rows=ctx.dataset['bars'][start:end+1];unit=max(float(np.median([r['High']-r['Low'] for r in rows[-64:]])),1e-8);band=price['band']
        beyond=[i+start for i,r in enumerate(rows) if r['Close']>band[1]];begin=beyond[-1]+1 if beyond else start
        segment=ctx.dataset['bars'][begin:end+1]
        old=measured_tests(segment,band,unit,0) if segment else [];new=tests(segment,band,unit,0) if segment else []
        for values in (old,new):
            for r in values:
                r.update(peak=r['peak']+begin,away=r['away']+begin)
                if 'contacts' in r:r['contacts']=[i+begin for i in r['contacts']]
        observed[key]=dict(input_sha=point['input_sha'],parent=list(ctx.parent),launch=launch,band=band,center=price['center'],unit=unit,
            after_last_close_above=begin,event_end=end,old=old,new=new,old_count=sum(r['accepted'] for r in old),new_count=sum(r['accepted'] for r in new))
        return observed[key]
    object_rows=[];counts=Counter()
    for r in objects:
        n=r['n'];p=parents[n];obs=observations(n,p['at'],p['side']);object_rows.append(dict(n=n,observation=obs,reference_band=r['reference_band']))
        if obs:counts.update(contexts=1,old_three=obs['old_count']>=3,new_three=obs['new_count']>=3,lower_count=obs['new_count']<obs['old_count'],higher_count=obs['new_count']>obs['old_count'])
    auxiliary=[]
    for n,target in [(68,3),(158,3),(130,2),(175,2)]:
        c=next(c for c in cells if c['n']==n and c['dim']=='pt');obs=observations(n,c['at'],c['side']);annotation=read(source/f'{n:03}_逐维精读.json')
        auxiliary.append(dict(n=n,noted_rounds=target,observation=obs,annotation_sha=digest(annotation),pt_note=annotation['pt_note'],
            scope='Frozen exposed study-note auxiliary, not teacher count truth or new independent validation. Not used by inference.'))
    local33=read(out/'PT分层/event_audit.json');assert len(local33['rows'])==33
    save(dest/'event_audit.json',dict(object_context_counts=counts,object_rows=object_rows,auxiliary=auxiliary,
        reused_local_event_audit=str(out/'PT分层/event_audit.json'),local33=local33['stats'],
        limitation='Local33 touch/rejection labels are reused, not replayed and not interpreted as independent-round GT. Quoted-band65 diagnostics do not supply full independent-event annotations.'))
    print('episodes',counts,'aux',[(r['n'],r['observation']['old_count'],r['observation']['new_count'],r['noted_rounds']) for r in auxiliary],flush=True)
    base=read(Path(control['predictions']));reviews={};all_predictions={}
    for arm,promote in [('grouping_only',False),('independent_proposal',True)]:
        folder=dest/arm;folder.mkdir(exist_ok=True);given=defaultdict(Counter);given_rows=[]
        def get(n,at,side):
            key=f'{n}/{at}_{side}';cache_key=arm+'/'+key
            if cache_key not in reviews:
                point=points['records'][key];name=profiles[str(n)]['profile'];b=models[name];ctx=Context.freeze(market[str(n)],at,side)
                assert digest(ctx.dataset)==point['input_sha'] and by[n]['cluster'] not in b.pt['train_sources']
                with context_scope(b):g,trace=review(ctx.dataset,at,side,point['pre_pt'],b.pt,b.stop,promote)
                reviews[cache_key]=dict(grades=g,trace=plain(trace))
            return reviews[cache_key]
        for c in cells:
            if c['dim']!='pt':continue
            n=c['n'];old=points['records'][f"{n}/{c['at']}_{c['side']}"]['grades']['pt'];new=get(n,c['at'],c['side'])['grades']['pt'];truth=c['reference']
            for scope in ('all',by[n]['split']):given[scope].update(total=1,old_correct=old==truth,new_correct=new==truth,gain=new==truth!=old,loss=old==truth!=new)
            given_rows.append(dict(n=n,old=old,new=new,reference=truth))
        save(folder/'given_pt_score.json',dict(stats=given,rows=given_rows));print(arm,'given',dict(given),flush=True)
        path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred)
        for m in meta:
            n=m['n'];key=str(n)
            if key in pred:continue
            b=base[key];name=profiles[key]['profile'];g=get(n,b['bar'],b['direction'])['grades'];same_previous=arm=='independent_proposal' and g==all_predictions['grouping_only'][key]['grades']
            changed=g!=b['grades'];check=not changed and not sentinel
            if same_previous:
                pred[key]={**all_predictions['grouping_only'][key],'replayed':False,'reused_arm':'grouping_only'}
            elif changed or check:
                r=predict(dict(dataset=market[key],sha256=m['sha']),models[name],promote)
                assert (r['bar'],r['direction'],r['grades'])==(b['bar'],b['direction'],g)
                if check:assert r['research_horizon']==b['group'];sentinel=True
                pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=g,group=r['research_horizon'],replayed=True)
            else:pred[key]={**b,'replayed':False}
            save(path,pred)
            if len(pred)%40==0:print(arm,'processed',len(pred),flush=True)
        save(folder/'automatic_predictions.json',pred);all_predictions[arm]=pred
        stats=defaultdict(Counter);changes=[]
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
            prior=all_predictions['grouping_only'][str(n)];z=score_case(prior,cs)
            for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],grouping_exact=z['exact'],grouping_flat=z['correct'],grouping_group=prior['group']==m['group'],vs_grouping_gain=y['exact'] and not z['exact'],vs_grouping_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
            if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
        save(folder/'automatic_score.json',dict(stats=stats,changes=changes));print(arm,'automatic',dict(stats),flush=True)
    save(dest/'reviews.json',reviews);save(dest/'observed_contexts.json',observed)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
