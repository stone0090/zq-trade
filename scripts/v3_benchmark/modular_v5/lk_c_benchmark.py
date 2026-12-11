"""Source-held independent LK C evidence, fixed partial15 LR and policy."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime_v5 import load,VERSION
from .research_runtime_v3 import context_scope
from .lk_partial import partial,legacy_cutoff,observe,FEATURES
from .lk_c_evidence import evaluate,should_veto,THRESHOLD
from .lk_c_runtime import predict


def run(study,source,out):
    dest=out/'LK独立C否决固定验证';spec=read(dest/'spec.json');assert spec['threshold']==THRESHOLD
    for path,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
    ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[51,312,128]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');bundles={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})}
    design=read(out/'LK独立C否决输入盘点/training_designs.json');assert design['features']==list(FEATURES);cache=read(out/'LK独立C否决输入盘点/current_context_inputs.json');points=read(Path(ctl['context_receipts']));assert points['recipe']==cache['recipe']==VERSION
    checks=Counter()
    for r in design['samples']:
        n=r['n'];assert by[n]['split']=='development' and r['cluster']==by[n]['cluster'];ctx=Context.freeze(market[str(n)],r['at'],r['side'],r['reference_parent']);assert digest(ctx.dataset)==r['input_sha'];obs=partial(legacy_cutoff(ctx));assert obs is not None
        np.testing.assert_allclose(list(obs['facts'].values()),list(r['observation']['facts'].values()),rtol=1e-12,atol=1e-12);checks['reference_training15_reproduced']+=1
    for key,p in points['records'].items():
        n=int(key.split('/')[0]);b=bundles[profiles[str(n)]['profile']];ctx=Context.freeze(market[str(n)],p['at'],p['side'])
        with context_scope(b.previous):obs=observe(ctx.dataset,p['at'],p['side'])
        expected=cache['records'][key];assert (obs is None)==(expected is None)
        if obs:
            for field in ('span','head','local_status','unobserved_fields'):assert obs[field]==expected[field]
            np.testing.assert_allclose(list(obs['facts'].values()),list(expected['facts'].values()),rtol=1e-12,atol=1e-12);checks['current_market15_equal']+=1
        checks['current_market_missing_state_equal']+=1
    save(dest/'input_parity.json',checks);print('inputs',checks,flush=True)
    heads={};fits={}
    for name,b in bundles.items():
        allowed=set(b.previous.original[0]['train_clusters']);rows=design['profiles'][name];assert all(r['cluster'] in allowed for r in rows);X=[list(r['observation']['facts'].values()) for r in rows];y=[bool(r['target_C']) for r in rows];path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec) and saved['features']==list(FEATURES);head=saved['model']
        else:
            head=make_pipeline(StandardScaler(),LogisticRegression(**spec['LR_parameters'])).fit(X,y);joblib.dump(dict(model=head,features=list(FEATURES),train_clusters=sorted(allowed),spec_sha=digest(spec),target='C_vs_nonC'),path)
        heads[name]=head;fits[name]=dict(rows=len(rows),C=sum(y),nonC=len(y)-sum(y),C_sources=len({r['cluster'] for r in rows if r['target_C']}),columns=15,classes=[bool(v) for v in head.classes_]);assert min(fits[name]['C'],fits[name]['nonC'])>=2;print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits)
    cells=read(study/'full-visits-cells.json');given=defaultdict(Counter);rows=[]
    for c in cells:
        if c['dim']!='lk':continue
        n=c['n'];name=profiles[str(n)]['profile'];assert by[n]['cluster'] not in bundles[name].previous.original[0]['train_clusters'];key=f"{n}/{c['at']}_{c['side']}";p=points['records'][key];e=evaluate(cache['records'][key],heads[name]);actual=c['reference']=='C';confirmed=e['confirmed_C'];old=p['grades']['lk'];new='C' if should_veto(p['grades'],e) else old
        for scope in ('all',by[n]['split']):given[scope].update(cases=1,available=e['status']=='measured',C_reference=actual,C_confirmed=confirmed,true_C=actual and confirmed,false_C=not actual and confirmed,unconfirmed_C=actual and not confirmed,old_assembled_LK_correct=old==c['reference'],new_LK_candidate_correct=new==c['reference'])
        rows.append(dict(n=n,split=by[n]['split'],reference=c['reference'],evidence=e,old=old,new=new))
    save(dest/'given_C_score.json',dict(stats=given,rows=rows,scope='Supplied-clock C evidence and conditional LK candidate only; full automatic assembly scored separately'));print('given',dict(given),flush=True)
    base=read(Path(ctl['predictions']));choices={}
    for m in meta:
        n=m['n'];key=str(n);b=base[key];p=points['records'][f"{n}/{b['bar']}_{b['direction']}"];name=profiles[key]['profile'];e=evaluate(cache['records'][f"{n}/{b['bar']}_{b['direction']}"],heads[name]);choices[key]=dict(evidence=e,primary_hook=p['initial_assembly']['lk'],veto=should_veto(p['initial_assembly'],e))
    save(dest/'automatic_C_decisions.json',choices);print('sealed C vetoes',sum(c['veto'] for c in choices.values()),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        c=choices[key];b=base[key];check=not c['veto'] and not sentinel
        if not c['veto'] and not check:pred[key]={**b,'replayed':False,'reused_from':'primary51_no_C_veto'}
        else:
            r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']],heads[profiles[key]['profile']]);assert (r['bar'],r['direction'])==(b['bar'],b['direction']);e=r['lk_C_input_calls'][0]['evidence'];assert e['confirmed_C']==c['evidence']['confirmed_C']
            if e['probability_C'] is not None:assert abs(e['probability_C']-c['evidence']['probability_C'])<1e-10
            if c['veto'] and r['grades']['dl']=='S':assert r['grades']['lk']=='C' and all(r['grades'][k]=='不适用' for k in ['sf','ty','dn'])
            if check:assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True,lk_C_input_calls=r['lk_C_input_calls'],unchanged_sentinel=check);print('full inference',n,'C',c['evidence']['probability_C'],'veto',c['veto'],flush=True)
        save(path,pred)
    save(dest/'automatic_predictions.json',pred);totals=defaultdict(Counter);changes=[];dims=defaultdict(Counter);groups=defaultdict(Counter)
    for m in meta:
        n=m['n'];key=str(n);cs=[c for c in cells if c['n']==n];b=base[key];a=pred[key];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        for c in cs:dims[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
        groups[m['group']].update(total=1,correct=a['group']==m['group'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];save(dest/'automatic_score.json',dict(stats=totals,dimensions=dims,groups=groups,changes=changes,unscored_items=491));print('automatic',dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
