"""Isolated market-only replay of the high-confidence minimum-duration guard."""
import argparse
import hashlib
from pathlib import Path

import joblib
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

from evaluate_v3_frozen import fingerprint,read,save
from v3_entry_events import gated
from v5_joint_replay import predict
from v5_ninetieth_bar import at_boundary


def draw(bars, at, candidates):
    from io import BytesIO
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.collections import LineCollection
    from matplotlib.figure import Figure
    start = max(0,min(c['start'] for c in candidates)-30)
    rows = bars[start:at+1]
    fig = Figure(figsize=(11,4.6),layout='constrained')
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    colors=['#14855d' if b['Close']>=b['Open'] else '#bf4341' for b in rows]
    for a,b,width in [('High','Low',.9),('Close','Open',2.4)]:
        ax.add_collection(LineCollection([[(r['id'],r[a]),(r['id'],r[b])] for r in rows],colors=colors,linewidths=width))
    ax.autoscale()
    ax.set_xlabel('Closed hourly bars')
    ax.grid(alpha=.15)
    stream=BytesIO()
    fig.savefig(stream,format='png',dpi=100)
    return stream.getvalue()


def predict_market(snapshot, base_model, guard):
    old=predict(snapshot,base_model)
    prefix=snapshot['dataset']['bars'][:old['at']+1]
    x=at_boundary(prefix,old['side']) if old['grades']['dl']=='S' else None
    probability=float(guard.predict_proba([x])[0,1]) if x is not None else None
    changed=probability is not None and probability>=.75
    return dict(source_sha=old['source'],bar=old['at'],direction=old['side'],entry_sha=old['entry_sha'],
                grades=gated({**old['grades'],'dl':'C'}) if changed else old['grades'],
                horizon=old['v3'] if changed else old['horizon'],
                horizon_source='v3_at_close' if changed else old['horizon_source'],
                p_short=probability,changed=changed)


def run(study,source,trial):
    ds=read(source/'读图行情.json')
    manifest=read(study/'manifest.json');meta={r['n']:r for r in manifest}
    cells=[r for r in read(study/'full-visits-cells.json') if r['dim']=='dl']
    samples={}
    for c in cells:
        n=c['n'];bars=ds[str(n)]['bars'][:c['at']+1]
        if meta[n]['split']!='development':continue
        assert fingerprint({**ds[str(n)],'bars':bars,'cutoff':bars[-1]['time']})==c['input_sha']
        x=at_boundary(bars,c['side'])
        if x is not None:samples[n]=(x,c['reference']=='C')
    dest=trial/'DL九十根单路回放';dest.mkdir(exist_ok=True)
    raw={}
    for file in sorted((trial/'前置修正组合回放').glob('*.joblib')):
        base=joblib.load(file)
        assert set(read(study/'profiles-visits'/f'{file.stem}.json')['train_clusters'])==set(base['train_clusters'])
        train=[samples[n] for n in samples if meta[n]['cluster'] in base['train_clusters']]
        guard=make_pipeline(StandardScaler(),LogisticRegression(C=.07,max_iter=500))
        guard.fit(*zip(*train))
        head_file=dest/f'{file.stem}.joblib'
        joblib.dump(guard,head_file)
        guard=joblib.load(head_file)
        digest=hashlib.sha256(head_file.read_bytes()).hexdigest()
        for m in manifest:
            n=m['n']
            j=read(trial/f'前置修正组合回放/predictions/{n:03}.json')
            if j['profile']!=file.stem:continue
            assert m['cluster'] not in base['train_clusters']
            result=predict_market(dict(dataset=ds[str(n)],sha256=m['sha']),base,guard)
            raw[n]=dict(**result,profile=file.stem,guard_sha=digest)
            if result['changed']:
                at=result['bar']
                png=draw(ds[str(n)]['bars'][:at+1],at,[dict(start=max(0,at-165))])
                (dest/f'{n:03}.png').write_bytes(png)
    assert len(raw)==182
    # Reopen the reference ledger and other implementation's receipts only after market inference.
    save(dest/'predictions.json',raw)
    comparisons=read(trial/'DL九十根临界位置回放.json')
    for row in comparisons['rows']:
        if row['arm']!='conservative':continue
        n=row['n'];r=raw[n];key=f"{r['bar']}_{r['direction']}"
        j=read(trial/f'前置修正组合回放/predictions/{n:03}.json')
        assert r['entry_sha']==j['entry_sha'] and r['changed']==(key in row['changed'])
        assert r['grades']==(gated({**j['grades'],'dl':'C'}) if key in row['changed'] else j['grades'])
        assert r['horizon']==row['horizon']
    all_cells=read(study/'full-visits-cells.json')
    strict=sum(raw[c['n']]['bar']==c['at'] and raw[c['n']]['direction']==c['side']
               and raw[c['n']]['grades'][c['dim']]==c['reference'] for c in all_cells)
    horizon=sum(raw[n]['horizon']==meta[n]['group'] for n in raw)
    assert horizon==comparisons['metrics']['conservative/all']['horizon'] and strict==comparisons['metrics']['conservative/all']['strict']
    summary=dict(compared=len(raw),horizon=horizon,strict=strict,changed=[n for n,r in raw.items() if r['changed']])
    save(dest/'summary.json',summary);print(summary)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
