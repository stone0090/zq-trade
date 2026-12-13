from collections import defaultdict,Counter
from 形态与数值同源正反对照 import here,root,current,study,src,read,save,prepare_training,get_module,Context,digest,np
from 形态与数值同源正反对照 import partial,legacy_cutoff,select,research_runtime,teacher_v3_runtime,measure,vote
from 原等级覆盖与共识配对 import grade
from scripts.v3_benchmark.modular_v5.pt_market_input import PTMarketInput

def shifted(result,price,side):
    f=result['facts']
    if result['status']!='measured' or price is None:return None
    path=np.array(list(f['path'].values()))
    sign=1 if side=='long' else -1
    return path+(f['center']-sign*price)/f['width']

def main():
    prep=prepare_training();old=get_module();heads={};models={}
    source=root/'LK市场父窗绑定实际价带'
    for fold,(rows,index,sc,groups,allowed) in prep.items():
        px={v['n']:v for v in read(source/f'training_{fold}.json')}
        samples=[]
        for v in rows:
            p=px[v['n']]
            assert p['input_sha']==v['input_sha'] and p['selector_path']==v['selector_path']
            r=p['result']
            assert r['spans']['body']==v['path_result']['spans']['measurement']
            price=r['facts']['price_context']['selected_center']
            samples.append(shifted(v['path_result'],price,v['side']))
        assert not any(v is None for v in samples)
        models[fold]=(np.array(samples),rows,index,sc,groups)
    ctx=read(read(root/'active_research_control.json')['context_receipts'])['records']
    records=read(source/'context_facts.json');paths=read(root/'LK完整收线曲线单因素/runtime_observations.json')
    market=read(src/'读图行情.json');prior=read(here/'原判与共同证据2x2.json')
    orig=read(here/'同模板两种距离的全库配对.json')['contexts']
    profiles=read(study/'learned-events.json');meta={m['n']:m for m in read(study/'manifest.json')}
    output={};detail={}
    for case in prior['given']+prior['rows']:
        k=case['key'];n=case['n'];side=k.split('_')[-1];at=int(k.split('/')[1].split('_')[0])
        c=Context.freeze(market[str(n)],at,side);assert digest(c.dataset)==case['sha']
        fold=profiles[str(n)]['profile'];X,rows,idx,sc,gps=models[fold]
        if k not in detail:
            if k in ctx:
                r=paths[k];o=ctx[k]['lk_AB15_observation'];p=records[k]
                assert c.key==p['context_key']==r['context_key']
                price=(p['facts'].get('price_context') or {}).get('selected_center')
            else:
                if fold not in heads:heads[fold]=research_runtime.load(study,fold).pt
                selector=heads[fold]['selector']
                snap=dict(dataset=c.dataset,sha256=case['sha'])
                shape,_=select(snap,side,teacher_v3_runtime.select_structure(snap,side),selector)
                o=partial(legacy_cutoff(Context.freeze(c.dataset,at,side,shape['main'])))
                rr=measure(c,o)
                r=dict(status=rr.status,facts=rr.facts)
                price=PTMarketInput().produce(c,selector).facts.get('selected_center')
            x=shifted(r,price,side)
            if x is None:detail[k]=dict(price=price,available=False)
            else:
                _,cost=old.distances(x,X)
                pairs=old.vote(cost,rows,gps)['source_votes']
                arms,evidence=vote(o,pairs,idx,sc)
                detail[k]=dict(price=price,available=True,arms=arms,pairs=evidence)
    groups=defaultdict(Counter);diff=defaultdict(lambda:dict(gain=[],loss=[]))
    base=read(here/'复核整段与局部自动182例.json');cells=defaultdict(list)
    for c in read(study/'full-visits-cells.json'):cells[c['n']].append(c)
    known={r['n']:r for r in read(here/'来源逐一撤票与剩余目标可达性.json')['singles']}
    for mode,rs in [('given',prior['given']),('auto',prior['rows'])]:
        out=[]
        for r in rs:
            k=r['key'];n=r['n'];point=base[str(n)]
            before=r['grades']['both'];z=detail[k]
            assert grade(r['old'],r['raw'],orig[k]['arms'],True,True)==before
            raw=r['raw']
            if z['available'] and k not in ctx and z['arms']['shape'] not in (None,r['old']) and r['old'] in ('A','B'):
                # Recover pre-override letter where it could change the decision.
                old_call=read(root/f'公共入口_内沿与外侧旧高的两道障碍/实际入口与六维_{n}.json')['lk_AB15_input_calls'][0]
                if old_call['AB']['grade'] is None:raw=r['old']
                else:
                    # This is only a score bound when the old raw letter was not recorded.
                    options={grade(r['old'],x,z['arms'],True,True) for x in ('A','B')}
                    if len(options)>1:
                        assert all((c['at'],c['side'])!=(point['bar'],point['direction']) for c in cells[n])
                        out.append(dict(n=n,undetermined=sorted(options)))
                        for s in ('all',r['split']):
                            groups[mode+'/'+s].update(n=1,unknown_letter=1,exact=0,flat=0)
                        continue
            y=grade(r['old'],raw,z['arms'],True,True) if z['available'] else before
            for s in ('all',r['split']):
                t=groups[mode+'/'+s];t.update(n=1,changed=int(y!=before))
                if mode=='given':
                    t.update(right=int(y==r['target']),gain=int(y==r['target']!=before),loss=int(before==r['target']!=y))
                else:
                    assert before==point['grades']['lk']
                    def hits(v):
                        return [(point['bar'],point['direction'],point['entry_sha'],v if c['dim']=='lk' else point['grades'][c['dim']])==(c['at'],c['side'],c['input_sha'],c['reference']) for c in cells[n]]
                    a,b=hits(before),hits(y);t.update(exact=int(all(b)),flat=sum(b))
                    if all(a)!=all(b):diff[s]['gain' if all(b) else 'loss'].append(n)
            out.append(dict(n=n,key=k,old=before,new=y,ref=r['target'],target_20=n in known))
        output[mode]=out
    assert groups['given/all']['n']==128 and groups['auto/all']['n']==182
    save('平移价格原点的分项与整例.json',dict(stats=groups,changes=diff,contexts=detail,rows=output))
    print(dict(groups),dict(diff))
    print([r for r in output['given'] if r['n'] in (73,94,102,107,161)])
if __name__=='__main__':main()
