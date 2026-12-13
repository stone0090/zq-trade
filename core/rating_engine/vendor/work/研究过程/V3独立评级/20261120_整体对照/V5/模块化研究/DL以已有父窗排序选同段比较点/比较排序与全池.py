import json
import sys
from pathlib import Path
from collections import defaultdict, Counter

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
PREV=ROOT/'DL同价触及的来向与退离时刻'
sys.path.insert(0,str(PREV))
sys.path.insert(0,str(Path.cwd()/'scripts/v3_benchmark'))
from 穿带后的反弹归属 import decide, read, SRC, STUDY
from scripts.v3_benchmark.modular_v5.contracts import Context, digest


def main():
    market=read(SRC/'读图行情.json')
    cells={c['n']:c for c in read(STUDY/'full-visits-cells.json') if c['dim']=='dl'}
    votes=read(PREV/'撤去人工晚起点全池投票.json')['pairs']
    sources={(r['n'],r['early'],r['late']):r for r in read(PREV/'原反弹与穿越收复对照.json')['pairs']}
    rows=[]; stats=defaultdict(Counter); decisions={}
    for v in votes:
        n,start,last,end=v['n'],v['early'],v['named_late'],v['end']
        c=cells[n]; truth=v['target']
        r=sources[n,start,last];assert truth==r['target']
        ctx=Context.freeze(market[str(n)],c['at'],c['side'])
        assert digest(ctx.dataset)==c['input_sha']
        file=ROOT.parent/'连续性核验/父窗排序回放/predictions'/f'{n:03}.json'
        frame=read(file)['entries'].get(f"{c['at']}_{c['side']}") if file.exists() else None
        if frame:assert frame['sha']==c['input_sha']
        ranked=frame['ranked'] if frame else []
        assert len(ranked)<=3
        options={}
        for left,right in ranked:
            if start<left<right<=c['at']:
                options[left,right]=decide(ctx.dataset['bars'],start,left,right,r['result']['band'],c['side'])['order']
                if right==end:
                    assert v['votes']['order'][v['later'].index(left)]==options[left,right]
        keep_votes=v['votes']['order']
        arms={'majority':v['decisions']['order'],'pool_oracle':truth if truth in keep_votes else None}
        picked={}
        for name,allowed in [('same_end',[(l,z) for l,z in options if z==end]),('ranked_window',list(options))]:
            picked[name]=allowed[0] if allowed else None
            arms[name]=options[allowed[0]] if allowed else None
            arms[name+'_oracle']=truth if any(options[k]==truth for k in allowed) else None
        decisions[n,start,last]=arms
        for name,value in arms.items():
            k='/'.join((name,r['split'],'keep' if truth else 'drop'))
            stats[k].update(n=1,right=int(value==truth),absent=int(value is None))
        rows.append(dict(n=n,early=start,named_late=last,end=end,sha=c['input_sha'],split=r['split'],
                         truth=truth,has_frame=bool(frame),ranked=ranked,picked=picked,arms=arms))
    matched=read(ROOT/'DL两窗判据的无行情对照/等长异源反例.json')
    for m in matched:
        for name in rows[0]['arms']:
            correct=all(decisions[a['n'],a['early'],a['late']][name]==target for a,target in [(m['keep'],True),(m['drop'],False)])
            stats['matched/'+m['split']+'/'+name].update(n=1,right=int(correct))
    assert len(rows)==66
    out=dict(stats=dict(stats),rows=rows)
    path=HERE/'六十六对给定早根的机选复核.json'
    if path.exists():assert read(path)==out
    else:path.write_text(json.dumps(out,ensure_ascii=False,indent=2))
    for name in rows[0]['arms']:
        print(name,[stats['/'.join((name,s,t))]['right'] for s in ('development','validation') for t in ('keep','drop')])
    print('ranked windows',dict(Counter(len(r['ranked']) for r in rows)))
    print({k:v for k,v in stats.items() if k.startswith('matched/') and k.endswith('ranked_window')})

if __name__=='__main__':main()
