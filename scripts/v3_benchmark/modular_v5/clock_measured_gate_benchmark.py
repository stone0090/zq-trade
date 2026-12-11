"""One applicability gate on completed clock heads; reuse complete branches."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import joblib
import numpy as np
from .audit import read,save
from .contracts import score_case
from .clock_measured_gate import choose,predict
from .research_runtime_v9 import load,VERSION
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'入口新增价位实测资格';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[56,316,133]
    previous=out/'入口几何反应价距离_单位化并列';meta=read(study/'manifest.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');base=read(Path(ctl['predictions']));augmented=read(previous/'automatic_predictions.json');choices=read(previous/'market_clocks.json');names={r['profile'] for r in profiles.values()};bundles={n:load(study,n) for n in names};heads={n:joblib.load(previous/f'{n}.joblib')['model'] for n in names};gates={};probabilities={}
    for m in meta:
        key=str(m['n']);name=profiles[key]['profile'];raw=read(out/'入口启动前原父窗长度/market_facts'/f"{m['n']:03}.json");facts=read(previous/'market_facts'/f"{m['n']:03}.json");assert raw['coords']==facts['coords'];X=np.asarray(raw['original16']);extra=np.asarray([np.nan if o['facts']['value'] is None else o['facts']['value'] for o in facts['observations']]);Z=np.column_stack((X,extra));b4=bundles[name].previous.previous.previous.previous;assert m['cluster'] not in b4.original[0]['train_clusters']
        oldp=b4.original[0]['locator'].predict_proba(X);newp=heads[name].predict_proba(Z);g=choose(oldp,newp,extra);coords=raw['coords'];assert coords[g['legacy_index']][:2]==[base[key]['bar'],base[key]['direction']];assert coords[g['proposed_index']][:2]==[choices[key]['bar'],choices[key]['direction']]
        gates[key]={**g,'legacy_clock':coords[g['legacy_index']][:2],'proposed_clock':coords[g['proposed_index']][:2],'selected_clock':coords[g['index']][:2]}
    save(dest/'market_clocks.json',gates)
    # Every selected clock is now one of two previously completed recipe9
    # branches. Reuse all; one public fallback sentinel checks actual assembly.
    pred={};checks=Counter();sentinel=False
    for m in meta:
        key=str(m['n']);g=gates[key];source_name='completed_augmented' if g['apply_augmented'] else 'primary_recipe9';r=augmented[key] if g['apply_augmented'] else base[key];check=not g['apply_augmented'] and g['legacy_clock']!=g['proposed_clock'] and not sentinel
        if check:
            actual=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']],heads[profiles[key]['profile']]);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'],actual['research_horizon'])==(r['bar'],r['direction'],r['entry_sha'],r['grades'],r['group']);assert actual['clock_evidence_gate']==g;sentinel=True;checks['public_fallback_full_sentinel']+=1
        pred[key]={**r,'replayed':check,'reused_from':None if check else source_name,'clock_evidence_gate':g};checks['complete_predictions_reused']+=not check
    assert sentinel;save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);ledger=[];clockstats=defaultdict(Counter);shorts=[]
    for m in meta:
        key=str(m['n']);a=pred[key];b=base[key];cs=[c for c in cells if c['n']==m['n']];x=score_case(b,cs);y=score_case(a,cs);oldclock=[b['bar'],b['direction']];newclock=[a['bar'],a['direction']];changed=oldclock!=newclock;xo=all(oldclock==[c['at'],c['side']] for c in cs);yn=all(newclock==[c['at'],c['side']] for c in cs)
        for scope in ['all',m['split']]:clockstats[scope].update(cases=1,old_all_clocks=xo,new_all_clocks=yn,gain=yn and not xo,loss=xo and not yn,changed=changed)
        if changed or b['grades']!=a['grades'] or b['group']!=a['group']:ledger.append(dict(n=m['n'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits']))
        if any(c['side']=='short' for c in cs):shorts.append(dict(n=m['n'],split=m['split'],reference_clocks=sorted(set((c['at'],c['side']) for c in cs)),old_clock=oldclock,new_clock=newclock,old_hits=x['hits'],new_hits=y['hits']))
    scores['changes']=ledger;save(dest/'automatic_score.json',scores);save(dest/'clock_score.json',dict(stats=clockstats));save(dest/'short_reference_score.json',shorts);save(dest/'checks.json',checks);verify_sources(spec);print('automatic',scores['stats'],flush=True);print('clock',clockstats,flush=True);print('execution',checks,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
