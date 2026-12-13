"""Research inference on a single frozen prefix. Only the fitted proposal heads are loaded."""
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import joblib
import numpy as np
from 从完整摆动提名中排前三个起点 import matrix
from 宽窄窗各自是否完成本次压力的往返 import responses
from 确认两次真实测试能否跨满九十根 import agree
from 同区往返的源外技术验证 import measure_entry
import 固定行情入口的六维输出 as fixed

BANK=Path(__file__).resolve().parent/'跨九十根的独立构件'/'全开发两侧提名.joblib'

@lru_cache(maxsize=1)
def saved_heads():
    return joblib.load(BANK)

def evidence(prefix,side,heads):
    t=len(prefix)-1
    if t<96:return dict(supported=False)
    end=t-int(measure_entry(prefix,side)['proposal_bars'])
    if end<90:return dict(supported=False)
    view=matrix(prefix[:end+1],side,end);starts=[]
    for side_id,model in enumerate(heads):
        mask=(end-view['points']+1>=90)==(side_id==0)
        if not np.any(mask) or model is None:return dict(supported=False)
        points=view['points'][mask]
        starts.append(int(points[np.argmax(model.predict_proba(view['price'][mask])[:,1])]))
    high=side=='long';key='High' if high else 'Low'
    edge=float(np.quantile([b[key] for b in prefix[t-90:t]],.9 if high else .1))
    record=responses(prefix,side,end,*starts,[edge,edge],.5)
    modes=agree(prefix,side,end,record,.5)
    return dict(supported=modes['between'],unbroken=modes['unbroken'],edge=edge,end=end,starts=starts,
                early=record['early'] if record else [],late=record['late'] if record else [])

def apply_to_point(ds,engine,menu,old,starts_model):
    point=(old['bar'],old['direction'])
    # This isolated replay reuses the established propagation of DL through all later dimensions.
    observe=lru_cache(None)(lambda t,s:engine.observations(ds,t,s))
    with patch.object(fixed,'rate171',return_value='S'):
        output=fixed.predict_at(engine,ds,menu,point,starts_model,observe,['171'])['171']
    assert output['grades']['dl']=='S'
    assert (output['bar'],output['direction'],output['entry_sha'])==(*point,old['entry_sha'])
    return output

def predict(ds,engine,versions,trace):
    old=versions['171'];t=old['bar'];s=old['direction']
    if old['grades']['dl']!='C' or not evidence(ds['bars'][:t+1],s,saved_heads())['supported']:return old
    return apply_to_point(ds,engine.engine,engine.engine.menu(ds),old,lambda:engine.heads['starts'])
