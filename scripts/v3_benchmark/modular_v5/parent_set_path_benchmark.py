"""Fourth fixed feature22/70 by binary/setwise-loss arm, no new grid."""
import argparse,hashlib,time
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from .audit import read,save
from .contracts import Context,digest
from .parent_pairwise import hit
from .parent_path_preference import rank_rows,rank
from .parent_set_loss_extended import fit_cases


def run(study,source,out):
    dest=out/'父窗事实与目标四组收尾';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];obs=read(out/'父窗边界走势事实准备/candidate_observations.json');old_design=read(out/'父窗候选集合损失单因素/training_designs.json');refs=read(study/'V5/连续性核验/开发父窗监督.json');refby={r['n']:r for r in refs};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');prior={r['n']:r for r in read(out/'父窗候选集合损失单因素/coordinate_score.json')['rows']};data={};prepared={};controls={}
    for r in obs['records']:
        n=r['n'];ref=refby[n];ctx=Context.freeze(market[str(n)],r['at'],r['side']);assert digest(ctx.dataset)==r['input_sha']==ref['sha'];data[n]=(ctx,[(v['span'],np.r_[v['original22'],v['path48']]) for v in r['candidates']])
    # Reproduce all five old22 setwise models before any new70 fit.
    for name,design in old_design.items():
        binary22=joblib.load(out/f'父窗成对训练每例等权/{name}.joblib');binary70=joblib.load(out/f'父窗边界走势单因素/{name}.joblib');old22=joblib.load(out/f'父窗候选集合损失单因素/{name}.joblib');assert set(binary22['train_clusters'])==set(binary70['train_clusters'])==set(old22['train_clusters']);cases22=[];cases70=[]
        for c in design['cases']:
            n=c['n'];ctx,rows=data[n];mask=[hit(p,refby[n]) for p,v in rows];assert mask==c['positive'] and digest(ctx.dataset)==c['input_sha'];values=np.asarray([v for p,v in rows]);cases22.append(dict(values=np.asarray(values[:,:22],order='C'),positive=mask,weight=c['weight']));cases70.append(dict(values=values,positive=mask,weight=c['weight']))
        repeated,proof=fit_cases(cases22,binary22['model']);np.testing.assert_array_equal(repeated[-1].coef_,old22['model'][-1].coef_);assert proof==old22['optimization']
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(repeated[0],f),getattr(old22['model'][0],f))
        controls[name]=dict(original22_setwise_factory_coef_scaler_and_optimizer_exact=True,cases=len(cases22),mass=proof['total_case_mass']);prepared[name]=(binary70['model'],old22['model'],cases70,set(old22['train_clusters']))
    save(dest/'generic22_control_reproduction.json',controls);models={};fits={};training={}
    for name,(binary,old22,cases,allowed) in prepared.items():
        path=dest/f'{name}.joblib';start=time.perf_counter()
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model'];proof=saved['optimization'];elapsed=saved['fit_seconds']
        else:head,proof=fit_cases(cases,binary);elapsed=time.perf_counter()-start;joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),optimization=proof,fit_seconds=elapsed),path)
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(head[0],f),getattr(binary[0],f))
        assert head[-1].get_params()==old22[-1].get_params();np.testing.assert_array_equal(head.classes_,old22.classes_);models[name]=head;in_sample=Counter();included={c['n'] for c in old_design[name]['cases']}
        for n in included:
            ctx,rows=data[n];a=rank_rows([(p,v[:22]) for p,v in rows],old22);b=rank_rows(rows,head);x=hit(a['chosen'],refby[n]);z=hit(b['chosen'],refby[n]);in_sample.update(cases=1,old_hit=x,new_hit=z,gain=z and not x,loss=x and not z)
        fits[name]=dict(cases=len(cases),features=70,train_clusters=sorted(allowed),fit_seconds=elapsed,optimization=proof,corresponding_binary70_scaler_exact=True,shared_loss_and_optimizer_parameters_exact=True,training_coordinate_diagnostic=in_sample);training[name]=dict(old_masks_and_weights_sha=digest(old_design[name]['cases']),X70_case_sha=digest([c['values'].tolist() for c in cases]));save(dest/'fit_verification.json',fits);print('fit setwise70',name,round(elapsed,3),'s','success',proof['success'],'training',dict(in_sample),flush=True)
    save(dest/'training_designs.json',training);choices=[];checks=Counter()
    for ref in refs:
        n=ref['n'];name=profiles[str(n)]['profile'];assert ref['cluster'] not in prepared[name][3];ctx,rows=data[n];old=rank_rows([(p,v[:22]) for p,v in rows],prepared[name][1]);assert old==prior[n]['new'];new=rank(ctx,[p for p,v in rows],models[name]);assert new==rank_rows(rows,models[name]);checks['actual70_market_rank_equals_cached_features']+=1;choices.append(dict(n=n,input_sha=ref['sha'],profile=name,old=old,new=new))
    save(dest/'sealed_parent_choices.json',dict(rows=choices,scope='Only market vectors at source-heldout clocks; positive masks absent at inference.'))
    stats=Counter();rows=[]
    for c in choices:
        ref=refby[c['n']];old=c['old'];new=c['new'];x=hit(old['chosen'],ref);z=hit(new['chosen'],ref);stats.update(cases=1,pool=any(hit(v['span'],ref) for v in old['order']),old_chosen=x,new_chosen=z,gain=z and not x,loss=x and not z,old_top3=any(hit(v['span'],ref) for v in old['order'][:3]),new_top3=any(hit(v['span'],ref) for v in new['order'][:3]));rows.append(dict(**c,reference=[ref['start'],ref['end']],old_hit=x,new_hit=z))
    assert stats['old_chosen']==22 and stats['pool']==108;go=stats['new_chosen']>25 and all(r['optimization']['success'] for r in fits.values());save(dest/'coordinate_score.json',dict(stats=stats,rows=rows,checks=checks,full_insertion_gate=go,full_inference_performed=False,factorial_summary=dict(binary22=24,binary70=14,setwise22=22,setwise70=stats['new_chosen']),scope='115 exposeddevelopment coordinate proxy; fourth and final arm of fixed2x2. No independence/automatic137 claim.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('fourth arm coordinates',dict(stats),'gate',go,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
