"""Compare actual automatic parent proposals with pre-registered human windows."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
LAST=ROOT/'20261201_DL来路确认'
INNER=ROOT/'20261201_DL原始窗'
WIDE=ROOT/'20261201_DL宽窗锚点'
sys.path[:0]=[str(LAST),str(INNER),str(WIDE)]
from 本轮验收基线 import accepted
from 转折前不计入后段 import LAST as _last
from 本轮基线 import BASE, SUPPLEMENT, read, points
from 冻结评测 import expected

WINDOWS=('selected_structure','balance_envelope_32','balance_envelope_64','balance_envelope_96')


def development():
    edited={r['id']:r for r in read(SUPPLEMENT/'整理右端训练审计逐例.json')['rows']}
    rows,prior=accepted('development')
    for r in rows:
        k=r['id']
        v=edited.get(k)
        if not v:
            continue
        truth=next(c for c in r['reference']['cells'] if c['dim']=='dl')
        t,s,sha,label=expected(truth)
        p=prior[k]['prediction']
        if points(p)!=(t,s,sha):
            continue
        obs=read(BASE/'development-实际结构'/f'{k}.json')
        shape=obs['fixed']
        assert shape['end']==v['actual_end'] and shape['entry_sha']==sha
        yield dict(id=k,symbol=r['dataset']['symbol'],market=r['dataset']['market'],
                   role='development',prior=p['grades']['dl'],truth=label,at=t,side=s,
                   dataset=r['dataset'],e=shape['end'],human=v['start'],
                   human_end=v['recorded_end'],spans=shape['spans'])


def supplementary():
    def read_refs(folder,roster_name,manual_name,stage_name,manual_key):
        casebook=read(folder/manual_name)[manual_key]
        final=read(folder/stage_name) if stage_name is not None else None
        before={r['symbol']:r['before'] for r in final} if final else None
        for r in read(folder/roster_name):
            sym=r['symbol']
            p=r['prefix']
            if sym not in casebook or before is not None and sym not in before:
                continue
            label,q=casebook[sym]
            yield dict(id=p['sha256'],symbol=sym,market=r['market'],role=folder.name,
                       prior=before[sym] if before else None,truth=label,at=r['at'],side=r['side'],
                       dataset=p['dataset'],e=r['end'],human=q-1,human_end=r['end'])
    for folder,base,manual,actual,key in (
            (INNER,'中枢反证裸图输入.json','中枢反证人工冻结.json','中枢反证冷算回执.json','entries'),
            (WIDE,'源外裸图输入.json','源外人工冻结.json',None,'entries'),
            (LAST,'补抽裸图输入.json','补抽人工冻结.json',None,'refs')):
        yield from read_refs(folder,base,manual,actual,key)
    ds={r['prefix']['sha256']:r for r in read(BASE/'平台补证候选.json')}
    for row in read(SUPPLEMENT/'整理右端训练审计逐例.json')['auxiliary']:
        facts=next(x for x in read(SUPPLEMENT/'足长补证冷算.json')['rows'] if x['symbol']==row['symbol'])
        p=ds[facts['id']]['prefix']
        a,s,grade=facts['target']
        yield dict(id=p['sha256'],symbol=row['symbol'],market=p['dataset']['market'],role='earlier-independent',
                   prior=facts['prediction']['grades']['dl'],truth=grade,at=a,side=s,dataset=p['dataset'],
                   e=row['end'],human=row['start'],human_end=row['end'])


def measured(batch):
    from 研究行情入口 import runtime
    from v3_entry_events import measure_entry
    w=runtime()
    out=[]
    with w.deps.threadpool_limits(limits=1):
        for r in batch:
            chart=r['dataset'];t,s=r['at'],r['side']
            ctx,spans,counts,_=w.ty.engine.observations(chart,t,s)
            assert w.deps.digest(ctx.dataset)==r['id']
            end=t-int(measure_entry(ctx.dataset['bars'],s)['proposal_bars'])
            assert end==r['e']
            out.append({k:v for k,v in r.items() if k!='dataset'}|dict(spans=spans,counts=counts))
    return out


def label(value,end):
    return 'S' if end-value+1>=90 else 'C'


def verify(r,votes):
    q=r['human']
    e=r['e']
    t=r['truth']
    values={}
    for source in WINDOWS:
        span=r['spans'].get(source)
        if not span or span[0]>e:
            continue
        p=span[0]
        g=label(p,e)
        values[source]=dict(left=p,right=span[1],length=e-p+1,grade=g,delta_start=p-q)
        votes[source,'here']+=1
        votes[source,'grade']+=g==t
        votes[source,'same-left']+=p==q
        votes[source,'within8']+=abs(p-q)<=8
    votes['at-least-one','grade']+=any(a['grade']==t for a in values.values())
    votes['at-least-one','within8']+=any(abs(p['delta_start'])<=8 for p in values.values())
    votes['human','aligned-e']+=label(q,e)==t
    return values


def main():
    d=list(development())
    assert len(d)>=118
    roots=list({r['id']:r for r in supplementary()}.values())
    with ProcessPoolExecutor(4) as pool:
        rest=[r for batch in pool.map(measured,(roots[i::4] for i in range(4))) for r in batch]
    out=[]
    tables={}
    for r in [*d,*rest]:
        votes=tables.setdefault(r['role'],Counter())
        votes['rows','n']+=1
        picks=verify(r,votes)
        out.append({k:v for k,v in r.items() if k not in ('dataset','spans')}|dict(windows=picks))
    table={k:{'/'.join(v):n for v,n in c.items()} for k,c in tables.items()}
    with (HERE/'同入口窗口覆盖.json').open('x') as f:
        json.dump(dict(stats=table,rows=out),f,ensure_ascii=False,allow_nan=False,indent=2)
    for k,q in table.items():
        print(k,q,flush=True)


if __name__=='__main__':
    main()
