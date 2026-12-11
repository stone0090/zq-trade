"""No-fit qualification on all three completed clock cohort arms."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import joblib,numpy as np
from .audit import read,save
from .contracts import score_case,digest
from .clock_revision_advance import qualify,predict
from .research_runtime_v12 import load,VERSION
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'入口监督修订的末根推进资格';spec=read(dest/'spec.json');verify_sources(spec);previous=out/'入口遗漏开发监督覆盖2x2';ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[59,325,135]
    meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');base=read(Path(ctl['predictions']));original=read(previous/'original16_original17/market_clocks.json');bundles={n:load(study,n) for n in {p['profile'] for p in profiles.values()}};X={m['n']:np.asarray(read(out/'入口启动前原父窗长度/market_facts'/f"{m['n']:03}.json")['original16']) for m in meta};coords={m['n']:read(out/'入口启动前原父窗长度/market_facts'/f"{m['n']:03}.json")['coords'] for m in meta};summary={}
    for arm in ['expanded16_original17','original16_expanded17','expanded16_expanded17']:
        folder=dest/arm;prior=read(previous/arm/'automatic_predictions.json');revised=read(previous/arm/'market_clocks.json');decisions={}
        for m in meta:
            n=str(m['n']);r=qualify(original[n],revised[n],X[m['n']]);r.update(original_clock=original[n]['selected_clock'],revised_clock=revised[n]['selected_clock'],selected_clock=coords[m['n']][r['index']][:2]);decisions[n]=r
        save(folder/'market_decisions.json',decisions);pred={};checks=Counter()
        for m in meta:
            n=str(m['n']);r=decisions[n];chosen=prior[n] if r['apply_revision'] else base[n]
            # Full sentinels exercise rejected revision and an accepted revised event.
            sentinel=m['n']==16 or m['n']==(2 if arm=='original16_expanded17' else 78)
            if sentinel:
                name=profiles[n]['profile'];new16=joblib.load(previous/f'{name}_16.joblib')['model'] if arm.startswith('expanded16') else None;new17=joblib.load(previous/f'{name}_17.joblib')['model'] if arm.endswith('expanded17') else None;actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],new16,new17);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'],actual['research_horizon'])==(chosen['bar'],chosen['direction'],chosen['entry_sha'],chosen['grades'],chosen['group']);assert actual['clock_revision_qualification']==r;checks['full_semantic_sentinels']+=1;print('full',arm,n,flush=True)
            pred[n]={**chosen,'replayed':sentinel,'reused_from':None if sentinel else ('expanded_cohort_completed' if r['apply_revision'] else 'primary_recipe12')}
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);changes=[];clockscore=defaultdict(Counter)
        for m in meta:
            n=str(m['n']);a=base[n];b=pred[n];cs=[c for c in cells if c['n']==m['n']];u=score_case(a,cs);v=score_case(b,cs);oc=[a['bar'],a['direction']];nc=[b['bar'],b['direction']];x=all(oc==[c['at'],c['side']] for c in cs);y=all(nc==[c['at'],c['side']] for c in cs)
            for scope in ['all',m['split']]:clockscore[scope].update(cases=1,old_all_clocks=x,new_all_clocks=y,gain=y and not x,loss=x and not y,changed=oc!=nc)
            if (oc,a['grades'],a['group'])!=(nc,b['grades'],b['group']):changes.append(dict(n=m['n'],split=m['split'],old=a,new=b,old_exact=u['exact'],new_exact=v['exact'],old_hits=u['hits'],new_hits=v['hits']))
        scores['changes']=changes;save(folder/'automatic_score.json',scores);save(folder/'clock_score.json',dict(stats=clockscore));save(folder/'checks.json',checks);summary[arm]=dict(automatic=scores['stats'],clock=clockscore);print('score',arm,scores['stats'],flush=True)
    save(dest/'summary.json',dict(arms=summary,control=[59,325,135],scope='No fits. Existing .15 proposal criterion only qualifies expanded-cohort revisions; original final observation exception remains permitted.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
