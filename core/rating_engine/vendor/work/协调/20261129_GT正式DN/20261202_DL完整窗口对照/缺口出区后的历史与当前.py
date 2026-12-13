"""Separate historical release rating from current group after the release has moved away."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from 足长外沿缺口真实入口 import HERE, accepted, BASE
import 足长外沿缺口真实入口 as native
from 缺口重新跨轨之前的完整事件 import first_paid_break
from 旧突破候选回归验收 import read,write
from 尾段形态初判候选 import result
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain

NEW = HERE/'缺口接续新图'


def with_current_attention(chart, initial):
    historical = initial['after']
    prior=initial['before']['prediction']
    judged=historical['prediction']
    if 'proof' not in initial or prior['group']==judged['group']:
        return initial
    if prior['group']!='近两周没机会' or prior['grades']['pt']!='C':
        return initial
    proof=initial['proof']
    origin,after=judged['bar'],prior['bar']
    bars=chart['bars']
    sign=1 if judged['direction']=='long' else -1
    rail=proof.get('own_rail',proof['edge'])
    closed=[sign*bar[key] for bar in bars[after:] for key in ('Open','Close')]
    if min(closed)<=rail:
        return initial
    # Preserve the independently evaluated current P/T and its current
    # opportunity category. Historical DL/entry never use these later bars.
    provenance=dict(historical_entry=BASE.points(judged),
                    current_entry=BASE.points(prior),current_pt=prior['grades']['pt'],
                    earlier_rail=sign*rail,last_close=bars[-1]['Close'])
    corrected=dict(historical,prediction=dict(judged,group=prior['group']),
                   basis=dict(historical.get('basis',{}),attention_entry=list(BASE.points(prior)),
                              attention_reason='原释放已推进到整根缺口之外，当前独立入口的关键位未通过。'))
    return dict(initial,after=corrected,current_attention=provenance)


def checked(task):
    chart,stamp,existing,reference=task
    with patch.object(native,'released_first',first_paid_break):
        out=native.compared(chart,stamp,existing)
    revised=with_current_attention(chart,out)
    data=dict(symbol=chart['symbol'],source=stamp,evidence=revised)
    if reference:
        w=native.upstream.clock.runtime()
        required=set(tuple(v) for v in reference['points'])
        after=result(revised['after'])
        wanted=[]
        fixed=[]
        with w.deps.threadpool_limits(limits=1):
            menu=w.ty.engine.menu(chart)
            for at,side in sorted(required):
                digest_=digest(Context.freeze(chart,at,side).dataset)
                wanted.append((at,side,digest_,reference['grade']))
                rating=w.deps.at(w.ty.bank,chart,menu,(at,side))
                assert BASE.points(rating)==(at,side,digest_)
                fixed.append((*BASE.points(rating),rating['grades']['dl']))
        data.update(reference=wanted,grade=reference['grade'],unique=reference['unique'],
                    fixed=fixed,changed=result(revised['before'])!=after)
    return plain(data)


def main():
    facts=read(NEW/'人工逐例参考.json')
    quotes=NEW/'行情输入.json'
    assert sha256(quotes.read_bytes()).hexdigest()==facts['input_sha']
    assert sha256((NEW/'裸图逐例判读.md').read_bytes()).hexdigest()==facts['notes_sha']
    reg={r['prefix']['sha256']:r['prefix']['dataset'] for r in read(quotes)}
    tasks=[(reg[r['id']],r['id'],None,r) for r in facts['rows']]
    records,old=accepted('development')
    ran={}
    for row in records:
        base=old[row['id']]
        p=base['prediction']
        if p['grades']['dl']=='S' and first_paid_break(row['dataset']['bars'],p['bar'],p['direction']):
            ran[row['input_sha']]=row['id']
            tasks.append((row['dataset'],row['input_sha'],base,None))
    assert len(ran)==1
    results=[]
    with ProcessPoolExecutor(5,max_tasks_per_child=1) as pool:
        for task in as_completed([pool.submit(checked,arg) for arg in tasks]):
            row=task.result()
            results.append(row)
            out=row['evidence']
            print(row['symbol'],result(out['before'])[:2]+(result(out['before'])[-1],),
                  result(out['after'])[:2]+(result(out['after'])[-1],),out['stage'],
                  bool(out.get('current_attention')),flush=True)
    updates={ran[r['source']]:r['evidence']['after'] for r in results if r['source'] in ran}
    scoreboard=BASE.scope_score(records,old,old|updates)
    make=HERE/'缺口出区后完整预检.json'
    write(make,dict(score=scoreboard,rows=results,
                    inputs={str(p):sha256(p.read_bytes()).hexdigest()
                            for p in (quotes,NEW/'人工逐例参考.json',Path(__file__))}))
    score=scoreboard['all']
    print(score['before']['dl_hit'],score['after']['dl_hit'],len(score['gains']),
          len(score['losses']),flush=True)


if __name__=='__main__':
    main()
