"""开发拟合与新图推理两个入口。新图入口只接收冻结行情和已冻结的参数。"""
from functools import lru_cache
from 市场选点前半段 import select,prepare_dense
from 同次启动共同选点 import prepare_votes,choose
from 其余行情选点 import measured
from 固定行情入口的六维输出 import prepare_starts,predict_at
from 核对同启动选点 import training_data
from 原始行情推理 import OldMarket,MODELS,read,ROOT,STUDY,joblib,measure_entry,scope,digest,threadpool_limits
from 研究范围 import MARKET,OUT
import sys,json


def fit_development():
    meta=scope('development');market=read(MARKET);fold='development'
    allowed=set(read(STUDY/'profiles-visits'/f'{fold}.json')['train_clusters'])
    ids=tuple(r['n'] for r in meta if r['cluster'] in allowed)
    refs,ends=training_data();menus=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    heads=dict(dense=prepare_dense(market,meta,ids),votes=prepare_votes(ids,meta,market,menus,refs,ends),
               starts=prepare_starts(ids,meta,market))
    joblib.dump(heads,MODELS/'新来源完整开发定位与起点参数.joblib')
    (OUT/'新来源训练范围.json').write_text(json.dumps(dict(training=list(ids),sources=sorted({r['cluster'] for r in meta if r['n'] in ids})),ensure_ascii=False,indent=2))


class ChartRater:
    def __init__(self,market,heads):
        self.engine=market;self.heads=heads

    @classmethod
    def frozen(cls):
        return cls(OldMarket(),joblib.load(MODELS/'新来源完整开发定位与起点参数.joblib'))

    def run(self,ds):
        engine=self.engine
        menu=engine.menu(ds)
        raw=engine.natural(ds,menu)
        bars=ds['bars'];pts=menu['coords']
        starts=[t+1-int(measure_entry(bars[:t+1],s)['proposal_bars']) for t,s,*_ in pts]
        early=select(ds,(raw['bar'],raw['direction']),menu,engine.original,self.heads['dense'])
        mid=choose(ds,menu,starts,early['flat'],early['back'],self.heads['votes'])
        obs=lru_cache(None)(lambda t,s:engine.observations(ds,t,s))
        tail=measured(ds,menu,starts,mid,early,lambda t,s:obs(t,s)[1]['selected_structure'],engine.pt,engine.original)
        groups={}
        for v in ('162','171'):groups.setdefault(tail['point'+v],[]).append(v)
        results={}
        for pt,versions in groups.items():results.update(predict_at(engine,ds,menu,pt,lambda:self.heads['starts'],obs,versions))
        return results,dict(source_sha=digest(ds),natural=(raw['bar'],raw['direction']),early=early,mid=mid,tail=tail)
if __name__=='__main__':
    if sys.argv[1:]!=['--fit-old-development']:raise SystemExit('Explicit development fitting flag required')
    with threadpool_limits(limits=1):fit_development()
