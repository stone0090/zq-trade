from collections import Counter,defaultdict
from pathlib import Path
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
STUDY=ROOT.parents[1]
sys.path.insert(0,str(ROOT/'LK相同正反模板的轮廓与回撤事实'))
from 形态与数值同源正反对照 import Context,digest,src,read,select,research_runtime,teacher_v3_runtime
sys.path.insert(0,str(ROOT/'DL同价触及的来向与退离时刻'))
from 穿带后的反弹归属 import decide
from scripts.v3_benchmark.modular_v5.dl_context_roles import measure
from scripts.v3_benchmark.modular_v5.dl_same_band_bridge import produce
from v3_entry_events import measure_entry

def compare(ctx,spans,end,band,early):
    candidates=sorted((a,min(b,end)) for s in spans.values() if s for a,b in [s] if early<a<min(b,end))
    if not candidates:return dict(early=early,late=None,order=None)
    late,stop=candidates[0]
    return dict(early=early,late=late,end=stop,**decide(ctx.dataset['bars'],early,late,stop,band,ctx.side))

def main():
    results=ROOT/'77例支线的LK价位对齐与SF父窗独立组装'
    baseline=read(results/'含中间调用核查的自动182例.json')
    profiles=read(STUDY/'learned-events.json')
    market=read(src/'读图行情.json')
    meta={r['n']:r for r in read(STUDY/'manifest.json')}
    counts_cache=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    market_cache=read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    prior=read(ROOT/'DL以已有父窗排序选同段比较点/先筛位置的66对首选.json')['rows']
    pairby=defaultdict(list)
    for r in prior:pairby[r['n']].append(r)
    groups=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):groups[c['n']].append(c)
    rows=[];pairs=[];stats=defaultdict(Counter);changes=defaultdict(lambda:dict(gains=[],losses=[]));selectors={}
    for n,m in meta.items():
        k=str(n);p=baseline[k];cells=groups[n];ref=next(c for c in cells if c['dim']=='dl')
        auto=(p['bar'],p['direction']);manual=(ref['at'],ref['side'])
        positions=[auto]+([manual] if manual!=auto and n in pairby else [])
        for at,side in positions:
            key=f'{n}/{at}_{side}';ctx=Context.freeze(market[k],at,side);sha=digest(ctx.dataset)
            assert sha==(p['entry_sha'] if (at,side)==auto else ref['input_sha'])
            model=profiles[k]['profile']
            if key not in counts_cache or key not in market_cache:
                if model not in selectors:selectors[model]=research_runtime.load(STUDY,model).pt
                assert m['cluster'] not in selectors[model]['train_sources']
                sel=selectors[model]['selector']
            if key in counts_cache:
                cached=counts_cache[key];assert sha==cached['input_sha'];roles=cached['roles']
            else:
                snapshot=dict(dataset=ctx.dataset,sha256=sha)
                parent=select(snapshot,side,teacher_v3_runtime.select_structure(snapshot,side),sel)[0]['main']
                z=measure(Context.freeze(market[k],at,side,parent));roles=dict(facts=z.facts,spans=z.spans)
            if key in market_cache:
                e=market_cache[key];assert e['input_sha']==sha;facts=e['facts']
            else:facts=produce(ctx,sel).facts
            end=at-int(measure_entry(ctx.dataset['bars'],side)['proposal_bars'])
            assert 'launch_hypothesis' not in facts or end==facts['launch_hypothesis']-1
            band=facts.get('selected_band');spans=roles['spans'];counts=roles['facts']['counts']
            if (at,side)==manual:
                for r in pairby[n]:
                    assert r['sha']==sha
                    z=compare(ctx,spans,end,band,r['start'])
                    pairs.append(dict(n=n,sha=sha,side=side,named_late=r['named_late'],truth=r['truth'],original=r['answer'],split=m['split'],**z))
                    for arm,answer in [('ranked',r['answer']),('count',z['order'])]:
                        name=f"{arm}/{m['split']}/"+('keep' if r['truth'] else 'drop')
                        stats[name].update(n=1,right=int(answer==r['truth']),unknown=int(answer is None))
            if (at,side)!=auto:continue
            supports={name:compare(ctx,spans,end,band,spans[name][0]) for name,cnt in counts.items() if cnt>=90}
            veto=bool(supports) and all(z['order'] is False for z in supports.values())
            no96=set(supports)=={'balance_envelope_96'}
            rows.append(dict(n=n,sha=sha,counts=counts,spans=spans,end=end,band=band,supports=supports,veto=veto,remove96=no96,old=p['grades']['dl']))
            for arm,trigger in [('baseline',False),('bound',veto),('remove96',no96)]:
                active=trigger and p['grades']['dl']=='S'
                g=dict.fromkeys(p['grades'],'不适用') if active else p['grades']
                if active:g['dl']='C'
                hit=lambda gr:[(at,side,sha,gr[c['dim']])==(c['at'],c['side'],c['input_sha'],c['reference']) for c in cells]
                exact=all(hit(g));old=all(hit(p['grades']))
                for split in ('all',m['split']):
                    name=arm+'/'+split
                    stats[name].update(n=1,flat=sum(hit(g)),exact=int(exact),changed=int(active))
                    if exact!=old:changes[name]['gains' if exact else 'losses'].append(n)
    pair_idx={(r['n'],r['early'],r['named_late']):r for r in pairs}
    for r in read(ROOT/'DL两窗判据的无行情对照/等长异源反例.json'):
        both=all(pair_idx[(v['n'],v['early'],v['late'])]['order']==label for v,label in [(r['keep'],True),(r['drop'],False)])
        stats['matched/'+r['split']].update(n=1,right=int(both))
    assert len(rows)==182 and len(pairs)==66 and stats['baseline/all']['exact']==79 and stats['baseline/all']['flat']==345
    z=dict(stats=stats,changes=changes,rows=rows,pairs=pairs)
    file=HERE/'实际窗口与整例配对.json'
    if file.exists():assert read(file)==json.loads(json.dumps(z))
    else:file.write_text(json.dumps(z,ensure_ascii=False,indent=2))
    print(dict(stats),dict(changes))
if __name__=='__main__':main()
