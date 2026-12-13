from core.rating_engine.paths import VENDOR_WORK_ROOT
from collections import defaultdict, Counter
from pathlib import Path
from hashlib import sha256
import sys,json,importlib.util
import numpy as np
here=Path(__file__).resolve().parent
root=here.parent; study=root.parents[1]
current=root/'公共入口_73例支线的同次启动与评估收线'
sys.path.insert(0,str(Path.cwd()/'scripts/v3_benchmark'))
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.lk_partial import partial,legacy_cutoff
from scripts.v3_benchmark.modular_v5.lk_close_path import measure
from scripts.v3_benchmark.modular_v5.parent_pt_reactions import select
from scripts.v3_benchmark.modular_v5 import research_runtime
from core import teacher_v3_runtime
src=(VENDOR_WORK_ROOT / '研究过程/GT独立判图/20261120_全库复判')

def read(p):return json.loads(Path(p).read_text())
def save(name,obj):
    path=here/name
    if path.exists():assert read(path)==obj
    else:path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
def get_module():
    spec=importlib.util.spec_from_file_location('shape_pairs',root/'LK完整曲线_同来源正反形态比较/完整轮廓对照.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
def vote(obs, pairs, templates, scales):
    counts={name:Counter() for name in ('shape','facts','both')}
    details=[]
    for pair in pairs:
        a,b=[templates[pair[k]] for k in ('A','B')]
        assert a['cluster']==b['cluster']==pair['source'] and a['reference_lk']=='A' and b['reference_lk']=='B'
        av,bv=a['market_observation'],b['market_observation']
        keys=sorted(set(obs['observed_fields'])&set(av['observed_fields'])&set(bv['observed_fields'])&set(scales))
        costs=[sum(((obs['facts'][k]-x['facts'][k])/scales[k])**2 for k in keys)/len(keys) for x in (av,bv)] if keys else [None,None]
        def closer(x,y):
            return None if x is None or x==y else 'A' if x<y else 'B'
        shape=closer(pair['cost_A'],pair['cost_B']);facts=closer(*costs)
        for name,word in [('shape',shape),('facts',facts),('both',shape if shape==facts else None)]:
            if word:counts[name][word]+=1
        details.append(dict(source=pair['source'],A=pair['A'],B=pair['B'],shape=shape,facts=facts,fields=len(keys)))
    answers={name:next((w for w in ('A','B') if pairs and tally[w]/len(pairs)>=.65),None) for name,tally in counts.items()}
    return answers,details

def prepare_training():
    train=read(root/'LK完整收线曲线单因素/training_designs.json')
    selectors={v['path']:v for v in read(root/'LK独立C训练父窗对齐/nested_selector_receipts.json')}
    prep={}
    for fold,tr in train.items():
        tr=[r for r in tr if r['reference_lk'] in ('A','B')]
        allowed=set(read(study/f'profiles/{fold}.json')['train_clusters'])
        fields=defaultdict(list);groups=defaultdict(lambda:defaultdict(list))
        for i,r in enumerate(tr):
            proof=selectors[r['selector_path']]
            assert r['cluster'] in allowed and proof['blocked']==r['cluster'] and proof['outer']==fold and set(proof['train_clusters'])==allowed-{r['cluster']}
            groups[r['cluster']][r['reference_lk']].append(i)
            v=r['market_observation']
            for k in v['observed_fields']:fields[k].append(v['facts'][k])
        scales={k:float(np.std(a)) for k,a in fields.items() if np.std(a)>0}
        prep[fold]=(tr,{r['n']:r for r in tr},scales,{s:g for s,g in groups.items() if g['A'] and g['B']},allowed)
    return prep

def main():
    old=get_module()
    prior=root/'LK完整曲线_同来源正反形态比较'
    archive=read(prior/'冻结形态对照.json')
    obs_cache=read(read(root/'active_research_control.json')['context_receipts'])['records']
    prep=prepare_training()
    actual=read(current/'方向确认自动182例.json'); prof=read(study/'learned-events.json')
    ref=read(current/'当前支线六种收线全库预检.json')['reference_values']
    cells=defaultdict(list); meta={r['n']:r for r in read(study/'manifest.json')}
    for c in read(study/'full-visits-cells.json'):cells[c['n']].append(c)
    market=read(src/'读图行情.json');heads={}; decisions={}
    def lookup(n,at,side,sha):
        key=f'{n}/{at}_{side}'
        if key in decisions:return decisions[key]
        fold=prof[str(n)]['profile'];tr,idx,scales,groups,allowed=prep[fold]
        assert meta[n]['cluster'] not in allowed
        ctx=Context.freeze(market[str(n)],at,side);assert digest(ctx.dataset)==sha
        if key in archive:
            assert archive[key]['input_sha']==obs_cache[key]['input_sha']==sha
            pairs=archive[key]['elastic']['source_votes'];obs=obs_cache[key]['lk_AB15_observation']
        else:
            if fold not in heads:heads[fold]=research_runtime.load(study,fold).pt
            assert meta[n]['cluster'] not in heads[fold]['train_sources']
            frozen=dict(dataset=ctx.dataset,sha256=sha)
            raw=teacher_v3_runtime.select_structure(frozen,side)
            structure,_=select(frozen,side,raw,heads[fold]['selector'])
            obs=partial(legacy_cutoff(Context.freeze(ctx.dataset,at,side,structure['main'])))
            measured=measure(ctx,obs)
            if measured.status=='measured':
                x=np.array(list(measured.facts['path'].values()))
                samples=np.array([list(r['path_result']['facts']['path'].values()) for r in tr])
                _,cost=old.distances(x,samples)
                pairs=old.vote(cost,tr,groups)['source_votes']
            else:pairs=[]
        if pairs:assert set(v['source'] for v in pairs)==set(groups)
        words,details=vote(obs,pairs,idx,scales) if obs else ({m:None for m in ('shape','facts','both')},[])
        decisions[key]=dict(sha=sha,arms=words,pairs=details,archived=key in archive)
        return decisions[key]
    rows=[];given=[];stats=defaultdict(Counter);diff=defaultdict(lambda:dict(gain=[],loss=[]))
    def apply(base,d,name):return (d['arms'][name] or base) if base in ('A','B') and name!='base' else base
    for n,m in meta.items():
        p=actual[str(n)];base=p['grades']['lk'];auto=lookup(n,p['bar'],p['direction'],p['entry_sha'])
        cs=cells[n]
        oldhits={c['dim']:(p['bar'],p['direction'],p['entry_sha'],p['grades'][c['dim']])==(c['at'],c['side'],c['input_sha'],c['reference']) for c in cs}
        record={}
        for name in ('base','shape','facts','both'):
            y=apply(base,auto,name);h=dict(oldhits)
            for c in cs:
                if c['dim']=='lk':h['lk']=(p['bar'],p['direction'],p['entry_sha'],y)==(c['at'],c['side'],c['input_sha'],c['reference'])
            for scope in ('all',m['split']):
                k=f'auto/{name}/{scope}'
                stats[k].update(n=1,flat=sum(h.values()),exact=int(all(h.values())),changed=int(y!=base))
                if all(h.values())!=all(oldhits.values()):diff[k]['gain' if all(h.values()) else 'loss'].append(n)
            record[name]=y
        rows.append(dict(n=n,split=m['split'],old=base,arms=record))
        for c in cs:
            if c['dim']!='lk':continue
            d=lookup(n,c['at'],c['side'],c['input_sha'])
            b=ref[str(n)]['lk'];target=c['reference'];out={}
            for name in ('base','shape','facts','both'):
                y=apply(b,d,name);out[name]=y
                for scope in ('all',m['split']):
                    k=f'given/{name}/{scope}'
                    stats[k].update(n=1,right=int(y==target),gain=int(y==target and b!=target),loss=int(y!=target and b==target))
                    stats[k+'/'+target].update(n=1,right=int(y==target))
            given.append(dict(n=n,split=m['split'],target=target,old=b,arms=out))
    assert stats['auto/base/all']['exact']==75 and stats['auto/base/all']['flat']==339 and len(given)==128
    save('同模板两种距离的全库配对.json',dict(rows=rows,given=given,contexts=decisions,stats=stats,changes=diff))
    for n in ('base','shape','facts','both'):print(n,stats[f'given/{n}/all'],stats[f'auto/{n}/all'],dict(diff[f'auto/{n}/development']),dict(diff[f'auto/{n}/validation']))
if __name__=='__main__':main()
