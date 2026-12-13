"""Market-only main and independent TY ratings on the installed SF release."""
from core.rating_engine.paths import VENDOR_WORK_ROOT
from core.rating_engine.manifest import read_nested_release
from pathlib import Path
import runpy
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
SF=(VENDOR_WORK_ROOT / '协调/20261129_GT正式SF')/'发布封存.json'
RULES=('four','selection','relaunch','break_gap','contained_gap','drift','wide_return','adverse_gap',
       'short_pullback','failed_push','contained_return','early_gap','two_sided','consensus')
UPSTREAM=('dl','pt','lk','sf')
READY={'S','A','B'}


def point(p):
    return p['bar'],p['direction'],p['entry_sha']


def unsupported_control(error):
    tb=error.__traceback__
    while tb.tb_next:
        tb=tb.tb_next
    f=tb.tb_frame.f_code
    a=error.args
    return (f.co_name=='retain' and Path(f.co_filename).name=='正式入口无改动核验.py'
            and len(a)==1 and isinstance(a[0],tuple) and len(a[0])==2
            and isinstance(a[0][0],dict) and a[0][0].get('dl')=='C')


class Worker:
    def __init__(self):
        source=read_nested_release(SF)['market_runtime']
        self.sf=runpy.run_path(source)['Worker']()
        self.deps=self.sf.deps
        self.engine,self.bank=self.sf.model.engine,self.sf.model.bank
        self.rules={name:runpy.run_path(str(HERE/'规则'/f'{name}.py')) for name in RULES}
        from scripts.v3_benchmark.modular_v5.ty_candidates import frame, observation
        from scripts.v3_benchmark.modular_v5.ty import PriorOnlyTYHead
        from 未完成外沿试探的研究入口 import fixed
        self.frame,self.observe,self.fixed=frame,observation,fixed
        self.model=PriorOnlyTYHead(self.engine.bundle.TY_model)

    def predict(self,facts):
        return str(self.model.predict([facts])[0])

    def editor(self,m,p,f,menu,*,grade,index=None,override=False,exact=False):
        cut,side,entry=point(p)
        bars=m['bars'][:cut+1]
        letters={k:p['grades'][k] for k in ('pt','lk','sf')}
        regrade=self.deps.with_reference_letters
        try:
            control=regrade(self.bank,m,menu(),p,letters)
            if not control['effective'] or control['result']['grades']!=p['grades']:
                return None
            if exact and control['result']!=p:
                return None
            if index is None:
                trial=regrade(self.bank,m,menu(),p,{**letters,'ty':grade})
            else:
                chosen={**f,'legacy_index':index}
                raw=self.deps.joint.measure
                adjust=self.fixed.rate_closed_prefix
                traced=[]

                def measure(data,direction):
                    result=raw(data,direction)
                    if direction==side and data==bars:
                        assert result==self.observe(f)
                        result=self.observe(chosen)
                        traced.append(result['span'])
                    return result

                def finish(data,direction,g):
                    local=chosen if direction==side and data==bars else None
                    return adjust(data,direction,g,selected_frame=local)

                wanted={**letters,'ty':grade} if override else letters
                with patch.object(self.deps.joint,'measure',measure),patch.object(self.fixed,'rate_closed_prefix',finish):
                    trial=regrade(self.bank,m,menu(),p,wanted)
                if not traced:
                    return None
        except AssertionError as error:
            if unsupported_control(error):
                return None
            raise
        result=trial['result']
        if not trial['effective'] or result['grades']['ty']!=grade:
            return None
        assert point(result)==(cut,side,entry)
        assert all(result['grades'][k]==p['grades'][k] for k in UPSTREAM)
        return result

    def primary(self,m,p,f,menu):
        if not f:
            return p,None,None
        project=self.rules['four']['propose'](m,p,f)
        if project:
            changed=self.editor(m,p,f,menu,grade=project['ty'],exact=True)
            if changed:
                return changed,None,'四根尾部排除进入价区的大实体。'
        proposals=self.rules['selection']['proposals'](m,p,f,self.predict)
        for project in proposals.values():
            index=project['index']
            changed=self.editor(m,p,f,menu,grade=project['ty'],index=index,exact=True)
            if changed:
                return changed,project['window'] if index is not None else None,'复核尾部是否仍属于当前调整。'
        return p,None,None

    def prep_gap(self,m,p,o):
        marker=self.rules['early_gap']['find'](m,p,o)
        if not marker:
            return None
        at,side,entry=point(p)
        context,spans,_,_=self.engine.observations(m,at,side)
        assert self.deps.digest(context.dataset)==entry
        opening=marker['initial']
        history=m['bars'][:opening+1]
        parent=spans['selected_structure']
        f=self.frame(history,side)
        if not f or f['launch']!=opening or not parent or parent[0]>opening-4:
            return None
        choices=sorted((v for v in f['candidates'] if v['span'][1]==opening-1 and
                  v['span'][0]>=parent[0] and self.predict(v['facts14']) in READY),key=lambda q:q['span'][0])
        for option in choices:
            a,b=option['span']
            if self.rules['two_sided']['physical'](history,a,b):
                grades=self.deps.joint.gated({**p['grades'],'ty':'B'})
                if grades['ty']=='B':
                    return dict(o,ty='B',span=[a,b],launch=opening)
                return None
        return None

    def independent(self,m,p,o,s,f,menu):
        clock=self.rules['relaunch']
        if clock['matching_clock'](p,s):
            result=clock['check'](self.sf,m,p,s)
            if result:
                return result['observation'],'同一结构回试后再启动，按后一次收线复核尾部。'
        if not f or not o['span']:
            return o,None

        # Preserve the tested order. Alternate windows still use the same
        # gates and only the independent TY result is projected to the UI.
        def amend(q, text, *, forced=False, empty=False):
            if not q:
                return None
            index=q.get('index')
            result=self.editor(m,p,f,menu,grade=q['ty'],index=index,override=forced)
            if result:
                change=dict(o,ty=result['grades']['ty'])
                if empty:
                    change.update(span=None,launch=None)
                elif index is not None:
                    change['span']=q['window']
                return change,text
            return None

        attempts=(
            ('break_gap','proposal',False,False,'原候选尾部在启动前已失守。'),
            ('contained_gap','propose',True,False,'间隔收线仍属于同一段尾部，纳入后复评。'),
            ('drift','evidence',False,False,'末端仍持续朝不利方向走，统一区间尚未形成。'),
            ('wide_return','propose',True,False,'最后四根经历明显往返，尾部紧缩不足。'),
            ('adverse_gap','propose',True,True,'间隔收线离开实体区，仍属于较松的原调整。'),
            ('short_pullback','propose',True,True,'扩回实际四根后可见未完全收回的往返。'),
            ('failed_push','propose',False,False,'尾部试探后两次回落，末根收出实体区域。'),
            ('contained_return','propose',False,False,'原价带内有明显往返，尾部保留普通等级。'),
            ('early_gap','find',False,False,'回到第一次跳空离开前的连续尾部复评。'),
            ('consensus','propose',True,False,'连续合格尾部的候选一致支持当前档位。'),
        )
        for name,key,with_window,forced,line in attempts:
            if name=='early_gap':
                q=self.prep_gap(m,p,o)
                if q:
                    return q,line
                continue
            fn=self.rules[name][key]
            if name=='drift':
                found=fn(m,p,o).get('pending_recurring_adverse')
            elif with_window:
                found=fn(m,p,o,f,self.predict)
            else:
                found=fn(m,p,o)
            change=amend(found,line,forced=forced,empty=name=='drift')
            if change:
                return change
        return o,None

    def rate(self,m,frozen=None):
        from functools import lru_cache
        receipt=self.sf.rate(m) if frozen is None else frozen
        assert receipt['input_sha']==self.deps.digest(m)
        prior=receipt['prediction']
        at,side,entry=point(prior)
        assert self.deps.digest(self.deps.Context.freeze(m,at,side).dataset)==entry

        @lru_cache(None)
        def menu():
            return self.engine.menu(m)

        f=self.frame(m['bars'][:at+1],side) if prior['grades']['ty'] not in ('不适用','待定') else None
        p,chosen,main_reason=self.primary(m,prior,f,menu)
        ty=p['grades']['ty']
        launch,span=None,None
        if f and ty not in ('不适用','待定'):
            q=self.observe(f)
            launch=q['launch']
            span=chosen or q['span']
        observation=dict(bar=at,direction=side,entry_sha=entry,ty=ty,launch=launch,span=span)
        ty_obs,why=self.independent(m,p,observation,receipt['sf_observation'],f,menu)
        basis=dict(receipt.get('basis',{}))
        if main_reason:
            basis['changed_dimensions']=list(dict.fromkeys([*basis.get('changed_dimensions',()),'ty']))
        return dict(receipt,prediction=p,ty_observation=ty_obs,
                    ty_reason=why or main_reason,basis=basis)
