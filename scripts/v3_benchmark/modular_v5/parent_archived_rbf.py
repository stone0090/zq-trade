"""Reuse completed kernel rankings only for exact market/pool/model identity."""
from copy import deepcopy
from collections import Counter
import numpy as np
from .contracts import digest
from .parent_margin_rank import strengths


def row_form(rows):
    result=[dict(span=list(span),features22=list(map(float,values))) for span,values in rows]
    if not result:return result
    X=np.asarray([r['features22'] for r in result])
    if X.shape!=(len(rows),22) or not np.isfinite(X).all():raise ValueError('Complete finite22 candidate rows required')
    if len({tuple(r['span']) for r in result})!=len(result):raise ValueError('Unique ordered parent spans required')
    return result


def direct_rank(rows,model):
    if not rows:return dict(chosen=None,order=[],independence_verified=False)
    row_form(rows);scores=strengths([v for _,v in rows],model);order=np.argsort(-scores,kind='stable')
    return dict(chosen=list(rows[int(order[0])][0]),order=[dict(span=list(rows[int(i)][0]),mean_symmetric_margin=float(scores[i])) for i in order],independence_verified=False,score_scope='Mean antisymmetric decision margins, not probabilities')


class ArchivedKernelRankings:
    def __init__(self,model,head_sha):
        if model.n_features_in_!=22 or not np.array_equal(model.classes_,[False,True]) or len(head_sha)!=64:raise ValueError('SHA-pinned Boolean22 parent preference head required')
        self.model,self.head_sha=model,head_sha;self.entries={};self.counts=Counter();self.events=[]

    def key(self,input_sha,side,rows):
        if side not in ('long','short') or len(input_sha)!=64:raise ValueError('Explicit exact market identity and direction required')
        return self.head_sha,input_sha,side,digest(row_form(rows))

    def add_prediction(self,input_sha,side,rows,prediction,origin):
        key=self.key(input_sha,side,rows);spans=[list(s) for s,v in rows];r=deepcopy(prediction)
        if not spans or len(r['order'])!=len(spans) or sorted(tuple(v['span']) for v in r['order'])!=sorted(tuple(s) for s in spans) or r['chosen']!=r['order'][0]['span'] or not np.isfinite([v['mean_symmetric_margin'] for v in r['order']]).all():raise ValueError('Complete archived model ranking must cover exactly this pool')
        if key in self.entries and self.entries[key]['prediction']!=r:raise ValueError('Conflicting prediction for identical model/market/ordered pool')
        self.entries[key]=dict(prediction=r,origin=deepcopy(origin))

    def rank(self,frozen,side,rows):
        if digest(frozen['dataset'])!=frozen['sha256']:raise ValueError('Closed exact market SHA required')
        for span,values in rows:
            if len(span)!=2 or any(type(v) is not int for v in span) or not 0<=span[0]<span[1]<len(frozen['dataset']['bars']):raise ValueError('Parent candidates must stay inside the closed input')
        key=self.key(frozen['sha256'],side,rows);cached=self.entries.get(key)
        if cached is not None:r=deepcopy(cached['prediction']);kind='archived_exact_inference';origin=cached['origin']
        else:r=direct_rank(rows,self.model);kind='new_kernel_inference';origin=None
        self.counts[kind]+=1;self.events.append(dict(head_sha=self.head_sha,input_sha=key[1],side=side,pool_sha=key[3],kind=kind,origin=origin));return r
