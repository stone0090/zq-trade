from collections import defaultdict,Counter
from 比较排序与全池 import HERE,ROOT,STUDY,SRC,Context,digest,read,json
from v5_onset_rank import arrays,descriptors,np,StandardScaler,LogisticRegression,make_pipeline


def fit_old(study,market):
    trial=study/'V5/连续性核验'
    refs={r['n']:r for r in read(trial/'开发父窗监督.json')}
    negative=defaultdict(list)
    for line in (trial/'开发父窗明确反例.txt').read_text().splitlines():
        if line and not line.startswith('#'):
            n,start=map(int,line.split())
            assert str(start) in refs[n]['note']
            negative[n].append(start)
    labeled=[]
    for n,r in refs.items():
        assert digest(read(SRC/f'{n:03}_逐维精读.json'))==r['annotation_sha']
        ctx=Context.freeze(market[str(n)],r['at'],r['side'])
        assert digest(ctx.dataset)==r['sha']
        data=arrays(ctx.dataset['bars'],r['side'])
        for left in [r['start'],*negative[n]]:
            v=descriptors(data,left,r['end'])
            if v is not None:labeled.append((r['cluster'],v,left==r['start']))
    heads={}
    for path in sorted((study/'profiles-visits').glob('*.json')):
        allowed=set(read(path)['train_clusters'])
        x,y=zip(*[(v,b) for src,v,b in labeled if src in allowed])
        model=make_pipeline(StandardScaler(),LogisticRegression(C=.2,class_weight='balanced',max_iter=500)).fit(x,y)
        heads[path.stem]=(allowed,model)
    return heads


def main():
    market=read(SRC/'读图行情.json')
    heads=fit_old(STUDY,market)
    meta={r['n']:r for r in read(STUDY/'manifest.json')}
    cells={c['n']:c for c in read(STUDY/'full-visits-cells.json') if c['dim']=='dl'}
    profiles=read(STUDY/'learned-events.json')
    old=read(HERE/'六十六对给定早根的机选复核.json')['rows']
    full=read(HERE/'使用候选自带双端的可达上限.json')['rows']
    stats=defaultdict(Counter);rows=[];ordercache={};answers={}
    for r,q in zip(old,full,strict=True):
        n=r['n'];start=r['early'];c=cells[n]
        assert (n,start,r['sha'])==(q['n'],q['early'],q['sha'])
        if n not in ordercache:
            ctx=Context.freeze(market[str(n)],c['at'],c['side'])
            assert digest(ctx.dataset)==r['sha']
            modelname=profiles[str(n)]['profile']; allowed,head=heads[modelname]
            assert meta[n]['cluster'] not in allowed
            frame=read(ROOT.parent/'连续性核验/父窗排序回放/predictions'/f'{n:03}.json')['entries'][f"{c['at']}_{c['side']}"]
            pool=frame['pool'];order=[]
            if c['side']=='long' and pool:
                data=arrays(ctx.dataset['bars'],c['side'])
                score=head.predict_proba([descriptors(data,l,z) for l,z in pool])[:,1]
                order=[pool[int(i)] for i in np.argsort(-score,kind='stable')]
            check=[]
            for l,z in order:
                if all(abs(p[0]-l)>=5 for p in check):check.append([l,z])
                if len(check)==3:break
            assert check==frame['ranked']==r['ranked']
            ordercache[n]=order
        options={(v['left'],v['end']):v['answer'] for v in q['options']}
        pick=next((p for p in ordercache[n] if tuple(p) in options),None)
        ans=options[tuple(pick)] if pick else None
        if r['picked']['ranked_window'] and r['ranked'][0]==r['picked']['ranked_window']:
            assert r['arms']['ranked_window']==ans
        stat=stats[r['split']+('/keep' if r['truth'] else '/drop')]
        stat.update(n=1,correct=int(ans==r['truth']),missing=int(ans is None))
        rows.append(dict(n=n,start=start,named_late=r['named_late'],split=r['split'],sha=r['sha'],side=c['side'],truth=r['truth'],picked=pick,answer=ans))
        answers[n,start,r['named_late']]=ans
    for p in read(ROOT/'DL两窗判据的无行情对照/等长异源反例.json'):
        ok=all(answers[v['n'],v['early'],v['late']]==target for v,target in [(p['keep'],True),(p['drop'],False)])
        stats['matched/'+p['split']].update(n=1,correct=int(ok))
    out=dict(stats=dict(stats),rows=rows,ranked_contexts_reproduced=len(ordercache))
    path=HERE/'先筛位置的66对首选.json'
    if path.exists():assert read(path)==out
    else:path.write_text(json.dumps(out,ensure_ascii=False,indent=2))
    print(dict(stats),len(ordercache))

if __name__=='__main__':main()
