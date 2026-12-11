"""Evaluate only the signed-short transfer of the existing PT policy."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,score_case,digest
from .facts import plain
from .research_runtime_v8 import load
from .pt_signed_input import SignedPTInputProducer
from .pt_signed_runtime import review,predict
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'PT空头有向输入/固定政策接入';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');oldpoints=read(Path(ctl['context_receipts']))['records'];base=read(Path(ctl['predictions']));bundles={name:load(study,name) for name in sorted({p['profile'] for p in profiles.values()})};producer=SignedPTInputProducer();module=read(out/'PT空头有向输入/module_receipts.json')['records'];path=dest/'partial_context_reviews.json';reviews=read(path) if path.exists() else {}
    for key,p in oldpoints.items():
        if key in reviews:continue
        n=int(key.split('/')[0]);name=profiles[str(n)]['profile'];b4=bundles[name].previous.previous.previous;assert by[n]['cluster'] not in b4.pt['train_sources']
        if p['side']=='long':r=dict(grades=p['grades'],trace=p['pt_review'],reused=True)
        else:
            assert digest(Context.freeze(market[str(n)],p['at'],'short').dataset)==p['input_sha'];g,trace=review(market[str(n)],p['at'],'short',p['pre_pt'],b4.pt,b4.stop,producer,True,'candidate',0)
            r=plain(dict(grades=g,trace=trace,reused=False))
            if 'prob' in trace:assert abs(trace['prob']-module[key]['facts']['probabilities']['B'])<1e-10
        reviews[key]=r;save(path,reviews)
    save(dest/'context_reviews.json',reviews);cells=read(study/'full-visits-cells.json');given=defaultdict(Counter);shortrows=[]
    for c in cells:
        if c['dim']!='pt':continue
        key=f"{c['n']}/{c['at']}_{c['side']}";old=oldpoints[key]['grades']['pt'];new=reviews[key]['grades']['pt'];hit=new==c['reference']
        for scope in ('all',by[c['n']]['split']):given[scope].update(total=1,old_correct=old==c['reference'],new_correct=hit,gain=hit and old!=c['reference'],loss=not hit and old==c['reference'])
        if c['side']=='short':shortrows.append(dict(n=c['n'],reference=c['reference'],old_assembled=old,new_assembled=new,standalone_AB=module[key]['grade'],standalone_probability_B=module[key]['facts']['probabilities']['B']))
    save(dest/'given_PT_score.json',dict(stats=given,short_rows=shortrows,scope='Supplied-clock actual PT assembly; standalone short A/B is separate, neither substitutes for182 automatic cases.'))
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinels={side:any(p.get('unchanged_sentinel') and p['direction']==side for p in pred.values()) for side in ['long','short']}
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        old=base[key];point_key=f"{key}/{old['bar']}_{old['direction']}";newgrades=reviews[point_key]['grades'];changed=newgrades!=old['grades'];check=not changed and not sentinels[old['direction']]
        if not changed and not check:r={**old,'replayed':False,'reused_from':'recipe8_same_actual_PT_assembly'}
        else:
            result=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']]);assert (result['bar'],result['direction'],result['entry_sha'])==(old['bar'],old['direction'],old['entry_sha']);assert result['grades']==newgrades
            if check:assert result['research_horizon']==old['group'];sentinels[old['direction']]=True
            r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=result['pt_review']);print('full inference',m['n'],'short input',old['direction']=='short','changed',changed,flush=True)
        pred[key]=r;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);assert [scores['stats']['all'][k] for k in ['old_exact','old_flat','old_group']]==ctl['scores'];save(dest/'automatic_score.json',scores)
    checks=dict(contexts=len(reviews),short_policy_reviews=sum(not r['reused'] for r in reviews.values()),long_point_receipts_reused=sum(r['reused'] for r in reviews.values()),new_full_inferences=sum(p['replayed'] for p in pred.values()),complete_automatic_receipts_reused=sum(not p['replayed'] for p in pred.values()),unchanged_sentinels=sentinels)
    save(dest/'checks.json',checks);verify_sources(spec);print('given',dict(given),shortrows,flush=True);print('automatic',dict(scores['stats']),'checks',checks,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
