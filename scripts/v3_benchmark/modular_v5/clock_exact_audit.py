"""Score locked locator outputs against cached market-grade receipts, not proxies.

The choice of clock is already frozen. Reference-bound cached grade receipts
are used only by this scorer, never fed back into market inference.
"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from .audit import read,save
from .contracts import digest


def current_context_receipts(study,out):
    trial=study/'V5/连续性核验'
    given={r['n']:r['values'] for r in read(trial/'父结构独立退离与前置否决/单路及给定入口计分.json')['details']}
    before={r['n']:r['values'] for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    trace=read(out/'PT评级去直接启动特征/decision_trace.json');result={}
    for n,values in given.items():
        result[str(n)]={}
        for k,grades in values.items():
            detail=trace[f'{n}/{k}']
            if not detail or detail.get('decision_equivalent'):
                result[str(n)][k]=grades
            else:
                raw=before[n][k]['paired'];updated={**raw,'pt':detail['new']}
                if 'gap' in detail and detail.get('release_probability',1)<.5:
                    updated.update(dict.fromkeys(('sf','ty','dn'),'不适用'))
                result[str(n)][k]=updated
    control=read(out/'active_research_control.json');automatic=read(Path(control['predictions']))
    for n,r in automatic.items():
        key=f"{r['bar']}_{r['direction']}"
        assert result[n][key]==r['grades']
    save(out/'current_context_grade_receipts.json',dict(values=result,
        automatic_equivalence_checks=len(automatic),control_variant=control['variant'],
        source='Original full given-context receipts plus saved final PT-review decision trace. Scorer use only.'))
    return result


def locked_clocks(study,out):
    trial=study/'V5/连续性核验';result={}
    for name,path in [('pairwise',out/'入口成对排序/market_predictions.json'),
                      ('relative_ranks',out/'入口同图相对排名/market_predictions.json')]:
        result[name]={n:(r['bar'],r['direction']) for n,r in read(path).items()}
    for row in read(trial/'整理中断与承接/入口坐标回放.json')['rows']:
        if row['arm']=='previous':continue
        result.setdefault('clock_'+row['arm'],{})[str(row['n'])]=tuple(row['chosen'])
    for row in read(trial/'整理中断与承接/分步启动定位.json')['rows']:
        if row['arm']=='old':continue
        result.setdefault('detail_'+row['arm'],{})[str(row['n'])]=tuple(row['selected'])
    return result


def run(study,source,out):
    receipts=current_context_receipts(study,out)
    meta=read(study/'manifest.json');data=read(source/'读图行情.json')
    cells=read(study/'full-visits-cells.json');by=defaultdict(list)
    for c in cells:by[c['n']].append(c)
    control=read(out/'active_research_control.json');baseline=read(Path(control['predictions']))
    stats=defaultdict(Counter);rows=[]
    for name,clocks in locked_clocks(study,out).items():
        assert len(clocks)==len(meta)==182
        for m in meta:
            n=str(m['n']);cs=by[m['n']];b=baseline[n];old=(b['bar'],b['direction']);new=clocks[n]
            def hits(clock):
                return {c['dim']:clock==(c['at'],c['side']) and
                    receipts[n][f"{c['at']}_{c['side']}"][c['dim']]==c['reference'] for c in cs}
            x=hits(old);y=hits(new)
            for c in cs:
                ds=data[n];bars=ds['bars'][:c['at']+1]
                assert digest({**ds,'bars':bars,'cutoff':bars[-1]['time']})==c['input_sha']
            for scope in ('all',m['split']):stats[name+'/'+scope].update(cases=1,cells=len(cs),
                old_exact=int(all(x.values())),new_exact=int(all(y.values())),old_flat=sum(x.values()),new_flat=sum(y.values()),
                gain=int(all(y.values()) and not all(x.values())),loss=int(all(x.values()) and not all(y.values())),changed=int(old!=new))
            if old!=new:rows.append(dict(arm=name,n=m['n'],symbol=m['symbol'],split=m['split'],old_clock=list(old),new_clock=list(new),
                old_exact=all(x.values()),new_exact=all(y.values()),old_hits=x,new_hits=y))
        assert [stats[name+'/all'][k] for k in ('old_exact','old_flat')]==control['scores'][:2]
    save(out/'locked_clock_exact_audit.json',dict(stats=stats,changes=rows,
        caveat='Exact and flat scores use previously inferred grades at matching clocks; opportunity groups still require full market replay. No locator was trained or changed.'))
    print(dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
