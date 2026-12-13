"""Produce the sealed LK chain and one separately qualified SF observation."""
from functools import lru_cache
import inspect
from pathlib import Path
import runpy
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
STUDY = HERE/'规则副本'/'20261128_SF第二阶段'
SELECT = STUDY/'SF独立观察点'
PROOF = STUDY/'SF对标LK'


def load(path):
    return runpy.run_path(str(path))


class Worker:
    def __init__(self):
        self.core = load(STUDY/'旧价层与箱内试位.py')['Worker']()
        self.base, self.lk, self.deps = self.core.base, self.core.base.lk, self.core.deps
        self.model = self.base.model
        self.gap = load(SELECT/'跳空延续前的实体启动.py')['choose']
        self.first = load(SELECT/'保留突破段的首根实体穿越.py')['choose']
        self.second = load(SELECT/'同一价格区回踩后的再次启动.py')['choose']
        self.shared = load(SELECT/'已放行结构的后续再启动门禁.py')['proof']
        self.return_clock = load(SELECT/'首破回落确认单因素.py')['choose']
        self.return_proof = load(SELECT/'首破实体被连续收回.py')['confirm']
        spent = load(SELECT/'旧结构耗尽后的首次完整收盘.py')
        self.spent, self.clock = spent['choose'], spent['clock']
        self.day = load(SELECT/'耗尽前完整交易日在新价层.py')['acceptance']
        self.consume = load(PROOF/'旧整理两端与连续释放.py')['consume']
        swings = load(PROOF/'持续运行是否已有反向摆动.py')
        self.swing, self.path = swings['evidence'], swings['turn_path']()
        ranking = load(PROOF/'空头父窗排序单因素.py')
        original = inspect.getsource(self.base.assembly.sf_read)
        assert original.count(ranking['OLD_TEST']) == 1
        updated = original.replace(ranking['OLD_TEST'], ranking['NEW_TEST'])
        env = dict(self.base.assembly.__dict__)
        exec(compile(updated, '<published independent SF short ranking>', 'exec'), env)
        self.short_rank = env['sf_read']

    def natural(self, market, at, side):
        engine = self.model.engine
        return self.deps.at(self.model.bank, market, engine.menu(market), (at, side))

    @staticmethod
    def qualified(p):
        g = p['grades']
        return g['dl'] == 'S' and all(g[k] in ('S','A','B') for k in ('pt','lk'))

    def prefix(self, market, at, side):
        return self.deps.Context.freeze(market, at, side).dataset

    def first_gate(self, market, point, side):
        from scripts.v3_benchmark.modular_v5.sf import assess
        ds = self.prefix(market,point,side)
        engine, bank = self.model.engine,self.model.bank
        menu = engine.menu(ds)
        p = self.deps.at(bank,ds,menu,(point,side))
        if not self.qualified(p) or p['grades']['sf'] not in ('2nd','3rd'):
            return None
        _, ranks, launch = self.base.read(ds,p)
        view,_ = self.base.capture(ds,p)
        assert launch == view['launch']
        ctx = self.deps.Context.freeze(ds,point,side)
        ext = (self.short_rank(ctx,engine.parent_model,engine.sf,engine.contours.selector)['window']
               if side == 'short' else None)
        proof = self.consume(ds['bars'],side,view['observed'],ext,
                             self.swing(ds['bars'],side,view,ranks,self.path))
        if not proof or not proof['consume']:
            return None
        sf = assess(ctx,prior_release_verified=True,parent_consumed=True).grade
        grades={k:p['grades'][k] for k in ('pt','lk')}
        old = self.deps.with_reference_letters(bank,ds,menu,p,grades)
        if not old['effective'] or old['result']!=p:
            return None
        gate=self.deps.with_reference_letters(bank,ds,menu,p,{**grades,'sf':sf})
        result=gate['result']
        if not gate['effective']:
            return None
        assert self.model.point(result)==self.model.point(p)
        assert [result['grades'][k] for k in ('sf','ty','dn')]==['3rd','不适用','不适用']
        return result

    def observe(self, market, p, band, structure):
        from scripts.v3_benchmark.modular_v5.sf import assess
        bars,side = market['bars'],p['direction']
        gap=self.gap(bars,p,band)
        if gap is not None:
            q=self.natural(market,gap,side)
            if self.qualified(q) and q['grades']['sf'] in ('1st','2nd','3rd'):
                return q,q['grades']['sf'],'跳空前实体启动通过该时点的系统门禁。'
        early=self.first(bars,p)
        if early is not None:
            q=self.first_gate(market,early['bar'],side)
            if q:
                return q,'3rd','同一突破段的首次实体穿越已消耗旧结构。'
        late=self.second(bars,p,band,self.path)
        if late is not None:
            at=late['bar']
            ctx,spans,_,_=self.model.engine.observations(market,at,side)
            native=self.natural(market,at,side)
            shared=self.shared(market,late,structure,spans['selected_structure'],native)
            if shared:
                sf=assess(ctx,prior_release_verified=True,parent_consumed=False).grade
                return native,sf,'回试仍守住原价带，按已通过资格的原结构评再次启动。'
        at=self.return_clock(bars,p,band)
        if at is not None and self.return_proof(bars,p['bar'],at,side):
            q=self.natural(market,at,side)
            if self.qualified(q) and q['grades']['sf'] in ('1st','2nd','3rd'):
                return q,q['grades']['sf'],'首破实体被连续收回，按回落确认的收线复核。'
        spent=self.spent(market,p,band,structure)
        if spent and self.day(market,side,spent,self.clock):
            at=spent['bar']
            ctx=self.deps.Context.freeze(market,at,side)
            q=self.natural(market,at,side)
            if q['grades']['dl']=='C':
                sf=assess(ctx,prior_release_verified=True,parent_consumed=True).grade
                return q,sf,'旧结构先在完整交易日站稳新价层，后段推进耗尽后在收盘复核。'
        return p,p['grades']['sf'],None

    def rate(self, market, frozen_primary=None):
        digest=self.deps.digest(market)
        if frozen_primary is None:
            outcome=self.lk.rate(market)
            p=outcome['prediction']
            pt=self.lk.last_pt
            assert pt['input_sha']==outcome['input_sha']==digest
            base=pt['prediction']
            assert self.model.point(base)==self.model.point(p)
            assert all(base['grades'][d]==p['grades'][d] for d in ('dl','pt'))
            basis=self.lk.display['presentation'](pt,self.lk.pt_capture)
            changes=[d for d in p['grades'] if p['grades'][d]!=base['grades'][d]]
            basis['changed_dimensions']=list(dict.fromkeys(basis['changed_dimensions']+changes))
            if 'lk' in changes:
                basis['lk_line']=f"同一冻结收线的纯行情轮廓复核将 LK 从 {base['grades']['lk']} 调整为 {p['grades']['lk']}。"
        else:
            p=frozen_primary
            basis={}
        old=p
        at,side,entry=self.model.point(p)
        band=span=None
        if p['grades']['dl']=='S':
            ctx,spans,_,object_=self.model.engine.observations(market,at,side)
            assert self.deps.digest(ctx.dataset)==entry
            span=spans['selected_structure']
            band=object_.facts.get('selected_band')
        if self.qualified(p):
            # The SF rules can qualify a different stage internally. The live main chain stays intact.
            original_capture=self.base.capture

            @lru_cache(None)
            def capture():
                return original_capture(market,p)

            with patch.object(self.base,'capture',lambda ds,q: capture()
                              if ds is market and self.model.point(q)==self.model.point(p)
                              else original_capture(ds,q)):
                p=self.base.rate(market,p)['prediction']
                p=self.core.current.current.rate(market,p)['prediction']
                p=self.core.current.apply(market,p)['prediction']
                if p['grades']['sf']=='2nd':
                    view,_=capture()
                    p=self.core.apply(market,p,{'scope':view,'band':band})['prediction']
        assert self.model.point(p)==self.model.point(old)
        assert all(p['grades'][k]==old['grades'][k] for k in ('dl','pt','lk'))
        q,sf,reason=self.observe(market,p,band,span)
        s,d,h=self.model.point(q)
        assert d==side and self.deps.digest(self.prefix(market,s,d))==h
        obs=dict(bar=s,direction=d,entry_sha=h,sf=sf)
        if reason:
            obs['reason']=reason
        elif sf != old['grades']['sf']:
            obs['reason']='在原主入口复核先行释放与原整理的归属。'
        return dict(input_sha=digest,prediction=old,sf_observation=obs,basis=basis)
