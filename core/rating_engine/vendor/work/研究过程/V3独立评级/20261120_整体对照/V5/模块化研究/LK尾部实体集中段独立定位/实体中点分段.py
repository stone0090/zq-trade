from core.rating_engine.paths import VENDOR_WORK_ROOT
from pathlib import Path
import json
from math import log
import numpy as np
from scripts.v3_benchmark.modular_v5.contracts import Context,digest

dest=Path(__file__).resolve().parent
root=dest.parent
study=root.parents[1]
notes=(VENDOR_WORK_ROOT / '研究过程/GT独立判图/20261120_全库复判')
def read(path):
    return json.loads(Path(path).read_text())

def save(name,value):
    file=dest/name
    value=json.loads(json.dumps(value,ensure_ascii=False))
    if file.exists():
        assert read(file)==value
    else:
        file.write_text(json.dumps(value,ensure_ascii=False,indent=2))

def segments(bars,span):
    if not span:
        return dict(status='missing_parent',selected=None,segments=[])
    start,end=span
    assert 0<=start<=end<len(bars)
    oc=np.array([[b['Open'],b['Close']] for b in bars[start:end+1]])
    n=len(oc)
    body=np.abs(oc[:,1]-oc[:,0])
    if n<3 or not np.any(body):
        return dict(status='insufficient_observation',selected=None,segments=[])
    floor=(float(np.median(body)) or float(np.min(body[body>0])))/2
    # Normalize before accumulating sums, preserving the optimum under changes
    # of currency units or reflection of the entire price series.
    mids=oc.mean(axis=1)
    x=(mids-mids.mean())/floor
    sums=np.r_[0.,np.cumsum(x)]
    squares=np.r_[0.,np.cumsum(x*x)]
    dp=np.full(n+1,np.inf)
    prev=np.full(n+1,-1,dtype=int)
    penalty=3*log(n)
    dp[0]=-penalty
    for stop in range(3,n+1):
        ix=np.arange(stop-2)
        lens=stop-ix
        sse=np.maximum(squares[stop]-squares[ix]-(sums[stop]-sums[ix])**2/lens,0.)
        var=np.maximum(sse/lens,1.)
        costs=dp[ix]+lens*np.log(var)+sse/var+penalty
        j=int(np.argmin(costs))
        dp[stop]=costs[j];prev[stop]=j
    partitions=[]
    end_offset=n
    while end_offset:
        begin=int(prev[end_offset])
        assert 0<=begin<=end_offset-3
        partitions.append([start+begin,start+end_offset-1])
        end_offset=begin
    partitions.reverse()
    reference_var=float(np.var(x))
    chosen=None
    if len(partitions)>1:
        chosen=next((p for p in reversed(partitions) if np.var(x[p[0]-start:p[1]-start+1])<reference_var),None)
    return dict(status='measured',selected=chosen,segments=partitions)

def iou(a,b):
    if not a:return 0.
    overlap=max(0,min(a[1],b[1])-max(a[0],b[0])+1)
    return overlap/((a[1]-a[0]+1)+(b[1]-b[0]+1)-overlap)

def run():
    ctl=read(root/'active_research_control.json')
    receipts=read(ctl['context_receipts'])['records']
    market=read(notes/'读图行情.json')
    observations={}
    for k,r in receipts.items():
        n=k.split('/')[0]
        ctx=Context.freeze(market[n],r['at'],r['side'])
        assert digest(ctx.dataset)==r['input_sha']
        obs=r['lk_AB15_observation'] or {}
        prediction=segments(ctx.dataset['bars'],obs.get('span'))
        observations[k]=dict(input_sha=r['input_sha'],span=obs.get('span'),baseline=obs.get('late_context'),**prediction)
    assert len(observations)==241
    save('行情分段.json',observations)
    meta={r['n']:r for r in read(study/'manifest.json')}
    rows=[]
    for ref in read(root/'lk_coordinate_evidence.json')['records']:
        n=ref['n'];key=f"{n}/{ref['at']}_{ref['side']}";truth=ref['span']
        assert ref['split']==meta[n]['split'] and digest(read(ref['source']))==ref['annotation_sha']==meta[n]['annotation_sha']
        obs=observations[key]
        assert ref['input_sha']==obs['input_sha']
        best=max(obs['segments'],key=lambda v:iou(v,truth),default=None)
        rows.append(dict(n=n,split=ref['split'],role=ref['role'],truth=truth,observed=obs['span'],
                         selected=obs['selected'],baseline=obs['baseline'],best=best,
                         selected_iou=iou(obs['selected'],truth),baseline_iou=iou(obs['baseline'],truth),
                         best_iou=iou(best,truth),source=meta[n]['cluster']))
    stats={}
    for split in ('development','validation','all'):
        rr=[r for r in rows if r['role']=='tail_consolidation' and (split=='all' or r['split']==split)]
        stats[split]=dict(cases=len(rr),sources=len({r['source'] for r in rr}),scored=sum(r['selected'] is not None for r in rr),
                          exact=sum(r['truth']==r['selected'] for r in rr),
                          hits={key:sum(r[key+'_iou']>=.5 for r in rr) for key in ['selected','baseline','best']})
    save('尾段坐标评测.json',dict(stats=stats,rows=rows))
    print(stats)
    for r in rows:
        if r['role']=='tail_consolidation':print(r['n'],r['truth'],r['selected'],round(r['selected_iou'],3),r['best'])
if __name__=='__main__':run()

