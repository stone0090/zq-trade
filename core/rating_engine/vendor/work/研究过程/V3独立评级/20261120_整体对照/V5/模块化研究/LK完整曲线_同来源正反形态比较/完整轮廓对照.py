from core.rating_engine.paths import VENDOR_WORK_ROOT
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,json
import numpy as np
from scripts.v3_benchmark.modular_v5.contracts import digest,Context
from scripts.v3_benchmark.modular_v5.lk_ab_partial_runtime import pick
from scripts.v3_benchmark.modular_v5.lk_c_evidence import should_veto

dest=Path(__file__).resolve().parent
root=dest.parent
study=root.parents[1]
prior=root/'LK完整收线曲线单因素'
notes=(VENDOR_WORK_ROOT / '研究过程/GT独立判图/20261120_全库复判')
def read(path):
    return json.loads(Path(path).read_text())
def save(name,rows):
    p=dest/name
    if p.exists():assert read(p)==json.loads(json.dumps(rows))
    else:p.write_text(json.dumps(rows,indent=2,ensure_ascii=False))
def extract(result,ctx):
    assert result['context_key']==ctx.key
    if result['status']!='measured':
        return None
    f=result['facts']
    assert f['samples']==64 and f['width']>0
    keys=[f'close_path_{i:02}' for i in range(64)]
    assert list(f['path'])==keys
    x=np.array([f['path'][k] for k in keys])
    start,end=result['spans']['measurement']
    assert 0<=start<=end<=ctx.at
    close=np.array([r['Close'] for r in ctx.dataset['bars'][start:end+1]])*(1 if ctx.side=='long' else -1)
    y=np.interp(np.linspace(0,1,64),np.linspace(0,1,len(close)),(close-np.median(close))/f['width'])
    np.testing.assert_allclose(x,y,rtol=1e-12,atol=1e-12)
    return x

def distances(x,templates,band=6):
    count,width=templates.shape
    fixed=((templates-x)**2).sum(axis=1)
    prev=np.full((width+1,count),np.inf)
    prev[0]=0.
    for i in range(width):
        cur=np.full_like(prev,np.inf)
        for j in range(max(0,i-band),min(width,i+band+1)):
            cur[j+1]=np.minimum(np.minimum(prev[j],prev[j+1]),cur[j])+(x[i]-templates[:,j])**2
        prev=cur
    return fixed,prev[-1]
def vote(values,rows,groups):
    positive=0.; evidence=[]
    for source,ab in groups.items():
        a=min(ab['A'],key=values.__getitem__);b=min(ab['B'],key=values.__getitem__)
        da,db=map(float,(values[a],values[b]))
        positive+=1 if da<db else .5 if da==db else 0
        evidence.append(dict(source=source,A=rows[a]['n'],B=rows[b]['n'],cost_A=da,cost_B=db))
    fraction=positive/len(groups) if groups else None
    grade=None if fraction is None else 'A' if fraction>=.65 else 'B' if 1-fraction>=.65 else None
    return dict(grade=grade,vote_A=fraction,source_votes=evidence)

def run():
    ctl=read(root/'active_research_control.json');points=read(ctl['context_receipts'])['records']
    market=read(notes/'读图行情.json');meta={r['n']:r for r in read(study/'manifest.json')}
    profiles=read(study/'learned-events.json')
    archive=read(prior/'training_designs.json');fit=read(prior/'fit_verification.json')
    runtime=read(prior/'runtime_observations.json')
    anchors=read(root/'LK十五事实联合分级/sealed_choices.json')
    selectors={r['path']:r for r in read(root/'LK独立C训练父窗对齐/nested_selector_receipts.json')}
    for path,r in selectors.items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==r['sha256']
    prepared={}
    for fold,all_rows in archive.items():
        allowed=set(read(study/f'profiles/{fold}.json')['train_clusters'])
        rows=[r for r in all_rows if r['reference_lk'] in ('A','B')]
        assert digest([r['reference_lk'] for r in rows])==fit[fold+'/AB']['target_sha']
        assert digest([list(r['path_result']['facts']['observation']['facts'].values()) for r in rows])==fit[fold+'/AB']['X79_sha']
        X=[];by_source=defaultdict(lambda:defaultdict(list))
        for i,r in enumerate(rows):
            m=meta[r['n']]; proof=selectors[r['selector_path']]
            assert m['split']=='development' and m['cluster']==r['cluster'] in allowed
            assert proof['outer']==fold and proof['blocked']==r['cluster'] and set(proof['train_clusters'])==allowed-{r['cluster']}
            ctx=Context.freeze(market[str(r['n'])],r['at'],r['side'])
            assert digest(ctx.dataset)==r['input_sha']
            X.append(extract(r['path_result'],ctx));by_source[r['cluster']][r['reference_lk']].append(i)
        groups={s:ab for s,ab in by_source.items() if ab['A'] and ab['B']}
        prepared[fold]=(np.asarray(X),rows,groups,allowed)
    result={}
    for key,z in points.items():
        n=int(key.split('/')[0]);fold=profiles[str(n)]['profile'];X,rows,groups,allowed=prepared[fold]
        assert meta[n]['cluster'] not in allowed
        ctx=Context.freeze(market[str(n)],z['at'],z['side'])
        assert digest(ctx.dataset)==z['input_sha']==anchors[key]['input_sha']
        x=extract(runtime[key],ctx)
        costs=distances(x,X) if x is not None else [None,None]
        def final(ab):
            raw=pick(ab,z['raw_heads']['lk'])
            return ('C' if should_veto({'lk':raw},anchors[key]['C']) else raw) if z['grades']['dl']=='S' else '不适用'
        assert final(anchors[key]['AB'])==z['grades']['lk']
        rec=dict(input_sha=z['input_sha'],base=z['grades']['lk'],profile=fold)
        for model,v in zip(('fixed','elastic'),costs):
            rec[model]=vote(v,rows,groups) if v is not None else dict(grade=None,vote_A=None,source_votes=[])
            rec[model]['lk']=final(rec[model])
        result[key]=rec
    save('冻结形态对照.json',result)
    cells=read(study/'full-visits-cells.json');pred=read(ctl['predictions'])
    ledger=[]
    for k,p in pred.items():
        n=int(k);test=[r for r in cells if r['n']==n]
        cur=result[f"{n}/{p['bar']}_{p['direction']}"]
        assert cur['input_sha']==p['entry_sha'] and cur['base']==p['grades']['lk']
        row=dict(n=n,split=meta[n]['split'])
        for model in ('base','fixed','elastic'):
            grade=cur['base'] if model=='base' else cur[model]['lk']
            flags=[(r['at'],r['side'],r['input_sha'],r['reference'])==(p['bar'],p['direction'],p['entry_sha'],grade if r['dim']=='lk' else p['grades'][r['dim']]) for r in test]
            row[model]=dict(flat=sum(flags),exact=all(flags),lk=grade)
        ledger.append(row)
    given=[]
    for r in cells:
        if r['dim']!='lk':continue
        z=result[f"{r['n']}/{r['at']}_{r['side']}"]; assert z['input_sha']==r['input_sha']
        given.append(dict(n=r['n'],split=meta[r['n']]['split'],ref=r['reference'],base=z['base'],
            fixed=z['fixed']['lk'],elastic=z['elastic']['lk'],fixed_vote=z['fixed']['vote_A'],elastic_vote=z['elastic']['vote_A']))
    assert len(given)==128 and sum(r['base']==r['ref'] for r in given)==75
    assert [sum(r['base'][k] for r in ledger) for k in ('exact','flat')]==[62,330]
    stats={}
    for model in ('base','fixed','elastic'):
        stats[model]={}
        for scope in ('development','validation','all'):
            a=[r for r in ledger if scope=='all' or r['split']==scope];g=[r for r in given if scope=='all' or r['split']==scope];ab=[r for r in g if r['ref'] in ('A','B')]
            stats[model][scope]=dict(given=sum(r['ref']==r[model] for r in g),AB=sum(r['ref']==r[model] for r in ab),AB_total=len(ab),
                      exact=sum(r[model]['exact'] for r in a),flat=sum(r[model]['flat'] for r in a),
                      gains=[r['n'] for r in a if r[model]['exact'] and not r['base']['exact']],
                      losses=[r['n'] for r in a if not r[model]['exact'] and r['base']['exact']])
    save('独立模块与全库静态评分.json',dict(stats=stats,ledger=ledger,given=given,paired_sources={k:len(v[2]) for k,v in prepared.items()}))
    print(stats);print('sources',{k:len(v[2]) for k,v in prepared.items()})
if __name__=='__main__':run()

