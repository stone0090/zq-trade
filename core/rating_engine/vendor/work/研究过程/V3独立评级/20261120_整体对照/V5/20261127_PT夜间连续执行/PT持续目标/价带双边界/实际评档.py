"""Run a market-proposed pair of PT edges through the real fixed-entry grader."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import json
import math
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
SOURCE=NIGHT/'PT分档230/取证.py'
option_replay=runpy.run_path(str(SOURCE))
core=option_replay['core']
BASE=NIGHT/'PT整库验收/合并候选'


def experiment(request,deps,bank):
    from dataclasses import replace
    from scripts.v3_benchmark.modular_v5 import pt_policy,pt_retained_witness,pt_pool
    from scripts.v3_benchmark.modular_v5 import pt_witness_binding as binding
    from scripts.v3_benchmark.modular_v5 import pt_signed_input,pt_signed_runtime
    from scripts.v3_benchmark.modular_v5.facts import plain
    from core import teacher_v3_runtime as runtime
    from v5_band_close_transition import observed_layers
    from v5_band_diagnostic import auto_band,reaction_facts

    market=request['market']
    packet=request['baseline']
    published=packet['published']
    incumbent=packet['incumbent']
    point=(incumbent['bar'],incumbent['direction'])
    assert deps.digest(deps.Context.freeze(market,*point).dataset)==incumbent['entry_sha']
    control=option_replay['extract'](dict(market=market,baseline=published),deps,bank)
    if control['prediction']!=incumbent or control['reading']!=packet['old_reading']:
        return plain(dict(prediction=incumbent,reason='control_not_exact',control=control))
    at,side=point
    sign=1 if side=='long' else -1
    offer=packet['offer']
    market_band=offer['band']
    signed=sorted(sign*p for p in market_band)
    center=sum(signed)/2
    time_origin=packet['old_reading']['prelaunch'][0]
    absolute=[time_origin+x['peak'] for x in offer['events']]
    assert max(absolute)<packet['old_reading']['launch']<=at
    assert min(absolute)>=time_origin
    owner=deps.membership
    original_outer=owner.outer_clock.predict
    traces=[]

    def observe(snap,bundle):
        native=owner.pt_return_retest.review
        def change(data,k,direction,grades,head,stop_heads,*args,**kwargs):
            assert (k,direction)==point
            assert deps.digest(deps.Context.freeze(data,k,direction).dataset)==incumbent['entry_sha']
            if grades['dl']!='S' or grades['pt'] not in ('A','B'):
                return native(data,k,direction,grades,head,stop_heads,*args,**kwargs)

            registered={}
            consumed=[]
            original_evidence=pt_policy.evidence
            def keep_source(prepare):
                def record(ds,key,parent=None,wick=False):
                    pair=prepare(ds,key,parent=parent,wick=wick)
                    if not pair or key!=f'{k}_long':
                        return pair
                    if parent is None:
                        ctx=deps.Context.freeze(ds,k,'long')
                        snapshot=dict(dataset=ctx.dataset,sha256=deps.digest(ctx.dataset))
                        if prepare.__module__.endswith('.pt_reaction_candidates'):
                            parent=runtime.select_structure(snapshot,'long')['main']
                        else:
                            parent=pt_pool.analyze(snapshot,'long')['structure']['main']
                    if not parent:
                        return pair
                    left,end=parent[0],min(parent[1],k-1)
                    if left==time_origin and absolute[-1]<=end:
                        bars=ds['bars'][:k+1]
                        registered[id(pair)]=(pair,bars[left:end+1],bars[-1]['Close'],left,end)
                    return pair
                return record

            def consume(pair,rank):
                linear=original_evidence(pair,rank)
                saved=registered.get(id(pair))
                if not saved:
                    return linear
                assert saved[0] is pair
                _,rows,last,left,end=saved
                opts,unit=pair
                physical=list(map(float,reaction_facts(rows,signed)))
                movement,_=observed_layers(rows,signed)
                width=len(opts[0]['grade_features'])
                shape=physical+list(movement)
                assert len(shape)==width
                prior=sum(auto_band(rows))/2
                quote_geometry=[
                    (center-prior)/unit,
                    (center-last)/unit,
                    len(absolute),
                    math.log1p(absolute[-1]-absolute[0]),
                    math.log1p(k-absolute[-1]),
                    1.,
                    (packet['old_reading']['prelaunch'][1]-left+1)/180,
                    math.log1p(offer['weakest_retreat']),
                ]
                assert len(linear)==width+len(quote_geometry)+2
                active=shape+quote_geometry+linear[-2:]
                assert all(math.isfinite(v) for v in active)
                consumed.append(dict(window=[left,end],band=market_band,events=absolute))
                return active

            def winner(pair,selector):
                return center,float(pair[1])

            def width_override(rows):
                return signed

            before=(None,None)
            if side=='short':
                before=native(data,k,direction,grades,head,stop_heads,*args,**kwargs)
                if before[0]['pt'] not in ('A','B'):
                    return before

            with ExitStack() as stack:
                stack.enter_context(patch.object(pt_policy,'evidence',consume))
                stack.enter_context(patch.object(pt_retained_witness,'winner',winner))
                stack.enter_context(patch.object(pt_retained_witness,'auto_band',width_override))
                if side=='long':
                    stack.enter_context(patch.object(binding,'winner',winner))
                    stack.enter_context(patch.object(binding,'auto_band',width_override))
                    stack.enter_context(patch.object(binding,'reaction_prepare',keep_source(binding.reaction_prepare)))
                    stack.enter_context(patch.object(binding,'prepare_expanded',keep_source(binding.prepare_expanded)))
                    stack.enter_context(patch.object(pt_retained_witness,'prepare_expanded',
                                                     keep_source(pt_retained_witness.prepare_expanded)))
                    stack.enter_context(patch.object(binding,'reaction_scope',
                        lambda:patch.object(pt_retained_witness,'prepare_expanded',binding.reaction_prepare)))
                    result,trace=native(data,k,direction,grades,head,stop_heads,*args,**kwargs)
                else:
                    stack.enter_context(patch.object(pt_retained_witness,'prepare_expanded',
                                                     keep_source(pt_retained_witness.prepare_expanded)))
                    stack.enter_context(patch.object(pt_signed_input,'prepare_expanded',
                                                     keep_source(pt_signed_input.prepare_expanded)))
                    stack.enter_context(patch.object(pt_signed_input,'evidence',consume))
                    parent_result=pt_signed_input.SignedPTInputProducer.produce
                    def signed_observe(self,context,selector,*p,**kw):
                        record=parent_result(self,context,selector,*p,**kw)
                        if record.status!='measured':
                            return record
                        info=record.facts
                        return replace(record,facts={**info,'selected_center':center*sign,
                            'signed_center':center,'selected_band':market_band,
                            'selected_coords':absolute}).validate(context)
                    stack.enter_context(patch.object(pt_signed_input.SignedPTInputProducer,'produce',signed_observe))
                    result,trace=pt_signed_runtime.review(data,k,direction,before[0],head,stop_heads,
                        pt_signed_input.SignedPTInputProducer(),enabled=True,band_mode='candidate',close_tolerance=0)
            selected=trace.get('PT_object_binding',{}).get('selected_band') or                      trace.get('normalization',{}).get('selected_band')
            if consumed:
                assert selected is not None and all(math.isclose(a,b,abs_tol=1e-9)
                            for a,b in zip(selected,market_band,strict=True))
            traces.append(dict(consumed=consumed,selected=selected,probability_B=trace.get('prob'),
                                input_grade=grades['pt'],emitted_grade=result['pt']))
            return result,trace
        with patch.object(owner.pt_return_retest,'review',change):
            return original_outer(snap,bundle)
    menu=bank.engine.menu(market)
    with patch.object(owner.outer_clock,'predict',observe):
        result=deps.at(bank,market,menu,point,'S')
    assert all(result[k]==incumbent[k] for k in ('bar','direction','entry_sha'))
    assert result['grades']['dl']==incumbent['grades']['dl']
    used=bool(traces and traces[-1]['consumed'] and traces[-1]['probability_B'] is not None)
    lk_fixed=result['grades']['lk']==incumbent['grades']['lk']
    return plain(dict(prediction=result if used and lk_fixed else incumbent,
        reason='measured' if used and lk_fixed else 'missing_adopted_band_or_LK_differs',
        attempted=result,trace=traces))


def driver(role,pilot=None):
    semantic=runpy.run_path(str(HERE/'摆动独立提名.py'))
    scope=semantic['scope']
    judge=runpy.run_path(str(NIGHT/'55_旧库固定分母与DL逐例锁.py'))
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
              sources={str(p):scope.sha(p) for p in (SOURCE,Path(__file__),HERE/'摆动独立提名.py')},
              policy='fill_missing_witness')
    if role=='development':
        scope.save_once(HERE/'实际新边界封存-v3.json',lock)
        recorded=scope.read(HERE/'摆动独立提名开发.json')
        assert recorded['code']==lock['sources'][str(HERE/'摆动独立提名.py')]
    else:
        assert role=='validation'
        assert scope.read(HERE/'实际新边界封存-v3.json')==lock
        assert scope.read(HERE/'development实际新边界.json')['advance']
        recorded=None
    out=HERE/'实际回执-v3'/role
    out.mkdir(exist_ok=True,parents=True)
    rows=[]
    pending=[]
    for r in scope.load_split(role):
        ident=r['id']
        o=scope.read(NIGHT/'PT分档230/行情事实'/role/(ident+'.json'))
        old=o['prediction']
        read=o['reading']
        assert o['input_sha']==scope.scope.digest(r['dataset'])
        assert old==scope.read(BASE/role/(ident+'.json'))['prediction']
        rows.append((r,old))
        if not read or old['grades']['dl']!='S' or old['grades']['pt'] not in ('A','B'):
            continue
        a,z=read['prelaunch']
        proposal=(recorded['observations'][ident] if recorded else
                  semantic['select'](r['dataset']['bars'][a:z+1],old['direction'],read['band']))
        offer=proposal['offered'].get(lock['policy'])
        if not offer:
            continue
        req=dict(market=r['dataset'],baseline=dict(incumbent=old,published=r['published'],
                                                  offer=offer,old_reading=read))
        pending.append((ident,req))
    if pilot:
        pending=pending[:pilot]
    queue=[(ident,q) for ident,q in pending if not (out/(ident+'.json')).exists()]
    print(role,'candidate interventions',len(pending),'new',len(queue),flush=True)

    def batch(part):
        if not part:
            return
        with subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__)),'worker'],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
            try:
                for ident,req in part:
                    proc.stdin.write(json.dumps(req,ensure_ascii=False,allow_nan=False)+'\n')
                    proc.stdin.flush()
                    line=proc.stdout.readline()
                    if not line:
                        raise RuntimeError(f'New PT edges failed before {ident}')
                    scope.save_once(out/(ident+'.json'),dict(lock=lock,offer=req['baseline']['offer'],
                               input=scope.scope.digest(req['market']),treatment=json.loads(line)))
            finally:
                proc.stdin.close()
            assert proc.wait(timeout=25)==0
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(batch,(queue[i::4] for i in range(4))))

    prepared=dict(pending)
    stats=Counter()
    ref={}
    before={}
    after={}
    changed={}
    for row,old in rows:
        i=row['id']
        ref[i]=row['reference']
        before[i]=after[i]=old
        if i not in prepared:
            continue
        file=scope.read(out/(i+'.json'))
        assert file['lock']==lock and file['offer']==prepared[i]['baseline']['offer']
        assert file['input']==scope.scope.digest(row['dataset'])
        measured=file['treatment']
        stats[measured['reason']]+=1
        p=measured['prediction']
        assert judge['point'](p)==judge['point'](old)
        assert all(p['grades'][k]==old['grades'][k] for k in ('dl','lk'))
        after[i]=p
        if p!=old:
            changed[i]=p
    scored=[judge['score'](d,ref) for d in (before,after)]
    b,p=scored
    advanced=p['prefix']['pt']['correct']>b['prefix']['pt']['correct'] and p['whole']['correct']>=b['whole']['correct']
    print(role,dict(stats),[(t['prefix']['pt']['correct'],t['whole']['correct']) for t in scored],flush=True)
    if not pilot:
        scope.save_once(HERE/(role+'实际新边界.json'),dict(lock=lock,baseline=b,candidate=p,
                      changes=changed,counts=dict(stats),advance=advanced))


if __name__=='__main__':
    if sys.argv[1:]==['worker']:
        with patch.object(core,'fixed_case',experiment):
            core.worker()
    else:
        driver(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else None)
