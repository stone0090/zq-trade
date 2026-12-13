from pathlib import Path
from collections import defaultdict
import json
import sys
import numpy as np
from scipy.stats import rankdata
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
CURRENT=ROOT/'公共入口_此前两次收市仍选同一动作'
sys.path.insert(0,str(ROOT/'LK相同正反模板的轮廓与回撤事实'))
sys.path.insert(0,str(ROOT/'77例支线的LK价位对齐与SF父窗独立组装'))
from 同一入口的联合研究推理 import PriceContours
from 价位对齐的轮廓比较 import (shifted,read,study,src,Context,digest,select,teacher_v3_runtime,
    research_runtime,partial,legacy_cutoff,measure,PTMarketInput,prepare_training,vote)

def save(path,value):
    if path.exists():assert read(path)==value
    else:path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))

def compare(ctx,obs,path,center,head):
    x=shifted(path,center,ctx.side)
    if x is None:
        old,_=head.fallback.assess(ctx,obs)
        return dict(old=old,new=old,paired=[])
    _,cost=head.method.distances(x,head.samples)
    pairs=head.method.vote(cost,head.rows,head.groups)['source_votes']
    new_pairs=[];audits=[]
    for pair in pairs:
        group=head.groups[pair['source']]
        indices=group['A']+group['B']
        fields=set(head.scales).intersection(obs['observed_fields'])
        for i in indices:fields.intersection_update(head.rows[i]['market_observation']['observed_fields'])
        if not fields:
            new_pairs.append(pair);audits.append(dict(source=pair['source'],common=[],changed=False))
            continue
        fields=sorted(fields)
        local=[sum(((obs['facts'][k]-head.rows[i]['market_observation']['facts'][k])/head.scales[k])**2 for k in fields)/len(fields) for i in indices]
        shape_rank=rankdata(cost[indices],method='min');local_rank=rankdata(local,method='min')
        rank={i:(max(sr,lr),sr+lr,cost[i]) for i,sr,lr in zip(indices,shape_rank,local_rank)}
        a,b=(min(group[g],key=rank.__getitem__) for g in ('A','B'))
        replacement=dict(source=pair['source'],A=head.rows[a]['n'],B=head.rows[b]['n'],cost_A=float(cost[a]),cost_B=float(cost[b]))
        new_pairs.append(replacement)
        audits.append(dict(source=pair['source'],common=fields,old=[pair['A'],pair['B']],new=[replacement['A'],replacement['B']],
                           changed=any(pair[g]!=replacement[g] for g in ('A','B'))))
    old,old_details=vote(obs,pairs,head.by_id,head.scales)
    new,details=vote(obs,new_pairs,head.by_id,head.scales)
    for r,p,q in zip(audits,old_details,details):
        r.update(old_shape=p['shape'],old_facts=p['facts'],new_shape=q['shape'],new_facts=q['facts'])
    return dict(old=old,new={**old,'both':new['both']},paired=audits)

def main():
    profiles=read(study/'learned-events.json');meta={m['n']:m for m in read(study/'manifest.json')}
    pred=read(CURRENT/'候选出生复核自动182例.json')
    old=read(ROOT/'LK保留两次采样之间的收盘范围/原轮廓与逐格范围.json')
    clocks={r['key']:old['contexts'][r['key']]['sha'] for r in old['rows'] if r['mode']=='given'}
    for n,p in pred.items():clocks[f"{n}/{p['bar']}_{p['direction']}"]=p['entry_sha']
    inputs=read(ROOT/'LK市场父窗绑定实际价带/context_facts.json');paths=read(ROOT/'LK完整收线曲线单因素/runtime_observations.json')
    points=read(read(ROOT/'active_research_control.json')['context_receipts'])['records']
    prep=prepare_training();heads={};out={};market=read(src/'读图行情.json')
    for key,sha in clocks.items():
        n,coord=key.split('/');ts,side=coord.split('_');at=int(ts);fold=profiles[n]['profile'];ctx=Context.freeze(market[n],at,side)
        assert digest(ctx.dataset)==sha and meta[int(n)]['cluster'] not in prep[fold][-1]
        if fold not in heads:
            selector=research_runtime.load(study,fold).pt['selector']
            heads[fold]=PriceContours(prep[fold],read(ROOT/f'LK市场父窗绑定实际价带/training_{fold}.json'),selector)
        head=heads[fold]
        if key in points:
            path=paths[key];p=inputs[key];assert ctx.key==p['context_key']==path['context_key']
            obs=points[key]['lk_AB15_observation'];center=(p['facts'].get('price_context') or {}).get('selected_center')
        else:
            snap=dict(dataset=ctx.dataset,sha256=sha);shape,_=select(snap,side,teacher_v3_runtime.select_structure(snap,side),head.selector)
            obs=partial(legacy_cutoff(Context.freeze(ctx.dataset,at,side,shape['main'])))
            z=measure(ctx,obs);path=dict(status=z.status,facts=z.facts)
            center=PTMarketInput().produce(ctx,head.selector).facts.get('selected_center')
        result=compare(ctx,obs,path,center,head)
        if key in old['contexts']:assert result['old']==old['contexts'][key]['arms']['control'],key
        out[key]=dict(sha=sha,fold=fold,**result)
    save(HERE/'同窗同价的两种行情票.json',out)
    print(len(out),'截面',sum(any(r['changed'] for r in v['paired']) for v in out.values()),'更换过实例')
if __name__=='__main__':main()
