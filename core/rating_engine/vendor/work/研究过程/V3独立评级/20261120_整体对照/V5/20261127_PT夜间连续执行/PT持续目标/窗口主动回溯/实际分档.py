"""Put the nearest independently supported earlier observation through the actual PT grader."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
NIGHT = TARGET.parent
MARKET = HERE / '在场试价.py'
WORKER = TARGET / '价带双边界/实际评档-早窗证据.py'
BASELINE = TARGET / '研究库完整增量-edges.json'
market = runpy.run_path(str(MARKET))
scope, guard = market['scope'], market['guard']
study, old_engine = market['study'], market['early']


def choose(dataset, direction, reading, options):
    supported = [x for x in options if x['closed'] and x['is_same']]
    if not supported:
        return None
    late_start = max(q['span'][0] for q in supported)
    narrow = [q for q in supported if q['span'][0] == late_start]
    end = narrow[0]['span'][1]
    assert all(q['span'] == [late_start,end] for q in narrow)
    candles = old_engine['normalize'](dataset['bars'][late_start:end + 1], direction)
    unit = median(r['High'] - r['Low'] for r in candles[-64:])
    assert unit > 0
    offers = []
    for q in narrow:
        depth = min((candles[e['peak']]['High'] - candles[e['away']]['Close']) / unit for e in q['events'])
        assert depth > 0
        offers.append(dict(band=q['band'], events=q['events'], weakest_retreat=depth,
                           span=q['span'], quote_origin=q['origin']))
    return max(offers, key=lambda q: (q['band'] == reading['band'], q['weakest_retreat'],
                                     q['events'][-1]['away'], -(q['band'][1] - q['band'][0])))


def run(role):
    assert role in ('development', 'validation')
    evidence = HERE/'开发回溯取证.json'
    frozen_policy = old_engine['PAIR_LOCK']
    seal = dict(scope=scope.sha(scope.ACTIVE), release=scope.scope.RELEASE,
        sources={str(x):scope.sha(x) for x in (Path(__file__),MARKET,WORKER,BASELINE,evidence,frozen_policy)},
        priority='latest independently proven same-range start, same price, weakest completed retreat, last departure')
    pin=HERE/'实际回溯封存.json'
    rules = scope.read(frozen_policy)
    if role=='development':
        development=scope.read(evidence)
        assert development['code']==seal['sources'][str(MARKET)]
        scope.save_once(pin,seal)
    else:
        development=None
        assert scope.read(pin)==seal
        assert scope.read(HERE/'development回溯整链.json')['advance']
    receipt_dir = HERE/'真实回执'/role
    receipt_dir.mkdir(exist_ok=True,parents=True)
    before, results, refs, queue = {}, {}, {}, []
    for row, old, reading, full in study['scan'](role):
        ident, data = row['id'], row['dataset']
        before[ident], refs[ident] = old,row['reference']
        if not reading or old['grades']['pt']!='B' or full:
            continue
        if development is not None:
            options=development['data'].get(ident,{}).get('offers',[])
        else:
            options, _, _ = market['choices'](data,old,reading,rules['full'])
        candidate=choose(data,old['direction'],reading,options)
        if not candidate:
            continue
        digest=scope.scope.digest(data)
        path=receipt_dir/(ident+'.json')
        if path.exists():
            saved=scope.read(path)
            assert saved['seal']==seal and saved['market']==digest and saved['offer']==candidate
            results[ident]=saved['result']
        else:
            queue.append((ident,path,dict(market=data,baseline=dict(published=row['published'],incumbent=old,
                old_reading=reading,offer=candidate,view=candidate['span'])),digest))
    print(role,len(queue),'new actual windows',flush=True)

    def batch(items):
        with subprocess.Popen([sys.executable,'-I','-B',str(WORKER),'worker'],stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE,text=True) as p:
            try:
                for ident,path,req,digest in items:
                    p.stdin.write(json.dumps(req,ensure_ascii=False,allow_nan=False)+'\n')
                    p.stdin.flush()
                    line=p.stdout.readline()
                    if not line:
                        raise RuntimeError(f'Earlier PT window did not return for {ident}')
                    result=json.loads(line)
                    scope.save_once(path,dict(seal=seal,market=digest,offer=req['baseline']['offer'],result=result))
                    results[ident]=result
            finally:
                p.stdin.close()
            assert p.wait(timeout=25)==0
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(batch,(queue[i::3] for i in range(min(3,len(queue))))))
    after=before.copy()
    changes={}
    counts=Counter()
    for ident, item in results.items():
        original, new = before[ident], item['prediction']
        assert guard['point'](original)==guard['point'](new)
        assert all(original['grades'][d]==new['grades'][d] for d in ('dl','lk'))
        counts[item['reason']]+=1
        if new!=original:
            changes[ident]=new
        after[ident]=new
    first, last = (guard['score'](q,refs) for q in (before,after))
    assert first==scope.read(BASELINE)['role_scores'][role]['candidate']
    advance=(last['prefix']['pt']['correct']>first['prefix']['pt']['correct']
             and last['whole']['correct']>=first['whole']['correct'])
    scope.save_once(HERE/(role+'回溯整链.json'),dict(role=role,seal=seal,counts=dict(counts),
             advance=advance,changed=changes,baseline=first,candidate=last))
    print(role,dict(counts),[(x['prefix']['pt']['correct'],x['whole']['correct']) for x in (first,last)],flush=True)


if __name__=='__main__':
    run(sys.argv[1])
