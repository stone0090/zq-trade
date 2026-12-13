"""从自然入口接续到晚次突破回测。训练与市场推理分开。"""
from functools import lru_cache
import json
import sys
import numpy as np
from 原始行情推理 import H,ROOT,STUDY,MODELS,read,scope,digest,Context,clock_gate,measure_entry,joblib
from 比较全收线候选 import quote_matrix,fit_ranker
from 验证跨日无实体的时点 import choose as flat_day
from 验证两次突破之间的新层根数 import earlier_break,choose as choose_break
from 检查较晚突破后的新价回测 import inspect_pair
sys.path.insert(0,str(ROOT/'公共入口_反向候选能否收复前一次启动'))
from 启动逆侧的逐根核对 import proposal


def prepare_dense(market,meta,train_ids):
    signature=digest(list(train_ids))
    file=MODELS/f'全收线定位_{signature}.joblib'
    if file.exists():return joblib.load(file)
    allowed={r['n'] for r in meta}
    if not set(train_ids)<=allowed:raise ValueError('Training outside development split')
    refs={c['n']:c for c in read(STUDY/'full-visits-cells.json') if c['dim']=='dl' and c['n'] in allowed}
    cases={}
    for j in train_ids:
        points,features=quote_matrix(market[str(j)])
        cases[j]=dict(clocks=points,x=features)
    head=fit_ranker(cases,train_ids,refs)
    joblib.dump(head,file)
    return head


def birth(ds,natural,menu,original):
    last=len(ds['bars'])-1
    if menu['gate']['apply_augmented'] or tuple(menu['selected'])!=natural:return natural
    @lru_cache(None)
    def winner(t):
        coords,x=clock_gate.proposals(Context.freeze(ds,t,'long').dataset)
        return tuple(coords[int(np.argmax(original.predict_proba(x)[:,1]))][:2])
    for i in menu['order'][:6]:
        c=tuple(menu['coords'][i][:2]);at=c[0]
        if winner(at)==c and (natural[0]==last or (at<last and winner(at+1)==c)):return c
    return natural


def select(ds,natural,menu,original,dense):
    bars=ds['bars'];coords=[tuple(c[:2]) for c in menu['coords']]
    starts=[t+1-int(measure_entry(bars[:t+1],s)['proposal_bars']) for t,s in coords]
    first=dict(zip(coords,starts,strict=True))
    born=birth(ds,natural,menu,original)
    other=next((coords[i] for i in menu['order'] if coords[i][1]!=born[1]),None)
    flipped=other if other and proposal(bars,born,other)['body'] else born
    t,s=flipped
    aligned=flipped
    points,x=quote_matrix(ds);best=points[int(np.argmax(dense.predict_proba(x)[:,1]))]
    if best==(t+1,s) and bars[t]['time'][:10]==bars[t+1]['time'][:10]:
        a=first[flipped];h='High' if s=='long' else 'Low';sg=1 if s=='long' else -1
        if a>=90:
            edge=max(sg*b[h] for b in bars[a-90:a])
            if max(sg*b['Close'] for b in bars[a:t+1])<=edge<sg*bars[t+1]['Close']:aligned=best
    at=aligned[0];start=first.get(aligned)
    if start is None:start=at+1-int(measure_entry(bars[:at+1],s)['proposal_bars'])
    t=flat_day(bars[:at+1],at,s,start)[0]
    valid=(t,s) in first
    young=[r for r in earlier_break(bars,s,coords,starts,t) if r['new_layer_max_bars']<90] if valid else []
    early=choose_break(young,t)
    back=early if early!=t and inspect_pair(bars,s,early,t)['pick']==early else t
    return dict(birth=born,body=flipped,dense=best,adjacent=aligned,flat=(t,s),back=(back,s))
