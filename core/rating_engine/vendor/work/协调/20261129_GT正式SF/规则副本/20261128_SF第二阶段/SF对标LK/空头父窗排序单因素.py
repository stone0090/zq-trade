"""Enable existing normalized parent ranking for shorts in an isolated process."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import inspect
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MARKETS = ROOT / 'SF67-229逐例总验收.json'
TRAIN = ROOT / 'SF同入口续验/58条训练组SF同入口.json'
VALIDATION = ROOT / 'SF同入口续验/15条已固定验证SF同入口.json'
DUAL = HERE / '同一走势双收线父窗回执.json'

# Existing production code is loaded in a child process. This is the sole change.
OLD_TEST = "if ctx.side=='long' and pool:"
NEW_TEST = 'if pool:'


def worker():
    sys.argv[1:] = []
    model = runpy.run_path(str(ROOT / '旧价层与箱内试位.py'))['Worker']().base
    deps = model.deps
    engine = model.model.engine
    source = inspect.getsource(model.assembly.sf_read)
    assert source.count(OLD_TEST) == 1
    changed = source.replace(OLD_TEST, NEW_TEST).replace('def sf_read(', 'def shadow(')
    env = dict(model.assembly.__dict__)
    exec(compile(changed, '<research short parent ranking>', 'exec'), env)
    shadow = env['shadow']
    with deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            q = json.loads(line)
            ds,p = q['market'],q['point']
            ctx = deps.Context.freeze(ds,p['bar'],p['direction'])
            entry = deps.digest(ctx.dataset)
            assert deps.digest(ds) == p['entry_sha'] == entry and p['direction'] == 'short'
            before = model.assembly.sf_read(ctx,engine.parent_model,engine.sf,engine.contours.selector)
            after = shadow(ctx,engine.parent_model,engine.sf,engine.contours.selector)
            assert before['sha'] == after['sha'] == entry
            assert before['ranked'] == []
            snap = dict(dataset=ds,sha256=entry)
            original = model.assembly.raw_structure(snap,ctx.side)
            pool = model.assembly.propose(ctx, original)
            data = model.assembly.arrays(ds['bars'],ctx.side)
            scores = engine.parent_model.predict_proba([model.assembly.descriptors(data,*span) for span in pool])[:,1]
            order = [{'span':list(pool[i]),'prob':float(scores[i])} for i in sorted(range(len(scores)),key=lambda i:-scores[i])]
            answer = dict(point=p,control=before,shadow=after,all_ranks=order,
                          source=hashlib.sha256(source.encode()).hexdigest())
            print(json.dumps(answer,ensure_ascii=False,allow_nan=False),flush=True)


def probe(q):
    stdin = ''.join(json.dumps(x,ensure_ascii=False,allow_nan=False)+'\n' for x in q)
    proc = subprocess.run([sys.executable,'-I','-B',str(Path(__file__)),'worker'],input=stdin,
                          text=True,capture_output=True,timeout=180)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-4500:])
    return list(map(json.loads,proc.stdout.splitlines()))


def main():
    _,_,state,scope,_,_ = runpy.run_path(str(ROOT / '完整父窗阶段验收.py'))['context']()
    mode = sys.argv[1]
    assert mode in ('development','validation')
    manifest = scope.read(MARKETS)['rows']
    fixed = scope.read(TRAIN if mode=='development' else VALIDATION)['rows']
    comparison = scope.read(DUAL)['rows']
    stamp = dict(code=scope.sha(Path(__file__)),automatic=scope.sha(MARKETS),development=scope.sha(TRAIN))
    if mode=='validation':
        assert scope.read(HERE / 'development-空头父窗排序试验.json')['stamp'] == stamp
    work, cases = {}, {}
    for r in state['read_rows']():
        if r['role'] != mode:
            continue
        k = r['id']
        m = manifest[k]['final']
        points = {}
        if m['direction']=='short' and m['grades']['sf']=='2nd':
            points['automatic'] = (m['bar'],m['entry_sha'])
        if k in fixed and fixed[k]['reference']['side']=='short':
            ref = fixed[k]['reference']
            points['fixed_reference'] = (ref['at'],ref['input_sha'])
        if not points:
            continue
        case = cases[k] = dict(symbol=r['dataset']['symbol'],rows={},reference=fixed.get(k,{}).get('reference'))
        for mode_, (at,digest) in points.items():
            data = r['dataset']
            bars = data['bars'][:at+1]
            market = {**data,'bars':bars,'cutoff':bars[-1]['time']}
            assert scope.scope.digest(market) == digest
            p = dict(bar=at, direction='short', entry_sha=digest)
            work[k,at] = dict(market=market,point=p)
            case['rows'][mode_] = at
    keys = list(work)
    chunks = [keys[chunk::2] for chunk in range(2)]
    out = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        inputs = [[work[k] for k in chunk] for chunk in chunks]
        for chunk, receipts in zip(chunks, pool.map(probe, inputs), strict=True):
            out.update(dict(zip(chunk, receipts, strict=True)))
    assert len({value['source'] for value in out.values()})==1
    counts = {}
    for k, case in cases.items():
        for kind,at in case['rows'].items():
            receipt=out[k,at]
            case['rows'][kind]=receipt
            assert receipt['point'] == work[k,at]['point']
            if k in comparison:
                prior = comparison[k]['auto' if kind=='automatic' else 'reference']
                assert receipt['control']==prior['read']
            old,new=receipt['control'],receipt['shadow']
            totals=counts.setdefault(kind,Counter())
            totals.update(n=1,changed_window=old['window']!=new['window'],
                          changed_grade_trigger=old['first']!=new['first'],
                          downgrades_2nd_to_1st=not old['first'] and new['first'])
            if old['window']!=new['window']:
                print(case['symbol'],kind,old['window'],'->',new['window'],
                      old['first'],'->',new['first'],flush=True)
    print({k:dict(v) for k,v in counts.items()}, flush=True)
    scope.save_once(HERE/f'{mode}-空头父窗排序试验.json',dict(stamp=stamp,counts=counts,cases=cases))


if __name__=='__main__':
    worker() if sys.argv[1]=='worker' else main()
