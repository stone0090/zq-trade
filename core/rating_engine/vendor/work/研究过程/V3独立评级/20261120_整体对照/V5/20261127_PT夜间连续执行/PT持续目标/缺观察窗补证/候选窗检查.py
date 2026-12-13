"""Inspect existing market-supplied PT windows when the native parent was absent."""
from collections import Counter, defaultdict
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
NIGHT=TARGET.parent
SCAN=TARGET/'三轮水平线可达/开发扫描.py'
study=runpy.run_path(str(SCAN))
scope,guard=study['scope'],study['guard']
windows=study['prior']['source']['windows']
from pt_component import pick
from scripts.v3_benchmark.modular_v5.parent_market_pool import ParentMarketPool
from v3_entry_events import measure_entry


def compute(data,p):
    at,side=p['bar'],p['direction']
    ctx=windows['Context'].freeze(data,at,side)
    assert windows['digest'](ctx.dataset)==p['entry_sha']
    record=ParentMarketPool().produce(ctx)
    if record.facts.get('raw_main') is not None:
        return None
    candles=ctx.dataset['bars']
    proposal=measure_entry(candles,side)['proposal_bars']
    assert int(proposal)==proposal and 0<proposal<=at
    launch=at+1-int(proposal)
    sign=1 if side=='long' else -1
    actual=study['normalize'](candles,side)
    spans={tuple(v['span']) for v in record.facts.get('candidates',[])}
    windows_to_check=sorted((a,b) for a,b in spans if b==launch-1 and b-a+1>=90)
    counts=Counter()
    families=defaultdict(list)
    for a,b in windows_to_check:
        closed=windows['Context'].freeze(data,at,side,[a,b])
        geometry,candidate=pick(closed)
        counts[geometry.status]+=1
        if not candidate or not candidate['eligible']:
            continue
        price=sign*candidate['center']
        assert all(a<=e['peak']<=b for e in candidate['accepted'])
        trials=tuple(e['peak'] for e in candidate['accepted'][-3:])
        assert len(trials)==3
        solid=[i for i in range(launch,at+1) if actual[i]['Open']<=price<actual[i]['Close']]
        reached=[i for i in range(launch,at+1) if actual[i]['Low']<=price<=actual[i]['High']]
        families[trials].append(dict(window=[a,b],price=candidate['center'],band=candidate['band'],
                                    solid=solid,reached=reached,settled=actual[at]['Close']>price))
    return dict(at=at,side=side,launch=launch,counts=dict(counts),
                touched_window_count=len(windows_to_check),basis_count=len(spans),
                families=[dict(peaks=key,observations=group) for key,group in families.items()])


def run():
    out={}
    totals=Counter()
    fact=NIGHT/'PT分档230/行情事实/development'
    parent=NIGHT/'PT技术验证/正式父窗提取/development'
    for row,p,reading in study['rows']('development'):
        if reading or p['grades']['dl']!='S' or p['grades']['pt'] not in ('A','B'):
            continue
        ident=row['id']
        input_sha=scope.scope.digest(row['dataset'])
        original=scope.read(fact/(ident+'.json'))
        if original['prediction']!=p:
            continue
        assert original['input_sha']==input_sha and original['reading'] is None
        cached_parent=scope.read(parent/(ident+'.json'))
        evidence=next(v for v in cached_parent['points'] if (v['at'],v['side'],v['entry'])==guard['point'](p))
        assert cached_parent['full_input_sha']==input_sha and cached_parent['release']==scope.scope.RELEASE
        if evidence['selected'] or evidence['selected_observed']:
            continue
        found=compute(row['dataset'],p)
        if found is None:
            continue
        ref=next((r['reference'] for r in row['reference']['cells']
                  if r['dim']=='pt' and guard['point'](p)==(r['at'],r['side'],r['input_sha'])),None)
        totals['eligible']+=1
        totals['with_three_reactions']+=bool(found['families'])
        totals['with_solid_crossing']+=any(x['solid'] for group in found['families'] for x in group['observations'])
        totals['with_any_trade_at_level']+=any(x['reached'] for group in found['families'] for x in group['observations'])
        out[ident]=dict(result=found,target=ref,baseline=p['grades']['pt'],symbol=row['dataset']['symbol'])
        print(row['dataset']['symbol'],ref,found['touched_window_count'],
            [(x['peaks'],len(x['observations']),tuple(sorted({v['price'] for v in x['observations']})),
              sum(bool(v['solid']) for v in x['observations']),sum(bool(v['reached']) for v in x['observations']))
              for x in found['families']],flush=True)
    scope.save_once(HERE/'开发窗口补证.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        source=scope.sha(Path(__file__)),count=dict(totals),records=out))
    print(dict(totals),flush=True)


if __name__=='__main__':
    run()
