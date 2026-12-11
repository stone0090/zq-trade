"""Explicit raw22/model23 parent schema; count is measured, never certified."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import hashlib
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.preprocessing import StandardScaler
from .contracts import Context, digest
from .dl import assess
from .audit import read, save
from .parent_archived_rbf import ArchivedKernelRankings, row_form
from .parent_margin_rank import strengths

SCHEMAS={22:'parent.raw22.model22.v1',23:'parent.raw22.plus_dl_count.model23.v1'}


def counts(context, spans):
    result=[]
    for span in spans:
        if len(span)!=2 or any(type(v) is not int for v in span) or not 0<=span[0]<span[1]<=context.at:
            raise ValueError('Closed integer parent bounds required')
        measured=assess(replace(context,parent=tuple(span),launch=None),independent=None)
        assert measured.status=='measured' and measured.grade is None and measured.facts['independent'] is None
        result.append(measured.facts['count'])
    return np.asarray(result,dtype=float)


class Frozen22PlusCountScaler(TransformerMixin,BaseEstimator):
    """Two separately sourced fits; no fabricated global sample count."""
    def __init__(self, frozen22):self.frozen22=frozen22

    def fit(self,X,y=None):
        X=self.checked(X)
        if self.frozen22.n_features_in_!=22:raise ValueError('Frozen original22 scaler required')
        self.count_scaler_=StandardScaler().fit(X[:,22:]);self.n_features_in_=23
        return self

    @staticmethod
    def checked(X):
        X=np.asarray(X,dtype=float)
        if X.ndim!=2 or X.shape[1]!=23 or not np.isfinite(X).all():raise ValueError('Finite explicitly23 matrix required')
        return X

    def transform(self,X):
        X=self.checked(X)
        return np.c_[self.frozen22.transform(X[:,:22]),self.count_scaler_.transform(X[:,22:])]


class CountKernelJournal(ArchivedKernelRankings):
    """Same raw22 rows; explicit transform/schema participates in durable key."""
    def __init__(self,model,head_sha,folder,spec_sha):
        width=model.n_features_in_
        if width not in SCHEMAS or len(head_sha)!=64 or not np.array_equal(model.classes_,[False,True]):
            raise ValueError('SHA-pinned Boolean22or23 head required')
        self.model,self.head_sha,self.schema=model,head_sha,SCHEMAS[width]
        self.entries={};self.events=[];self.counts=Counter();self.folder=Path(folder);self.spec_sha=spec_sha
        self.path=self.folder/'manifest.json'
        self.manifest=dict(spec_sha=spec_sha,head_sha=head_sha,schema=self.schema,entries={})
        if self.path.exists():
            self.manifest=read(self.path)
            if (self.manifest['spec_sha'],self.manifest['head_sha'],self.manifest['schema'])!=(spec_sha,head_sha,self.schema):raise ValueError('Model/spec/schema mismatch')
            for name,h in self.manifest['entries'].items():
                p=self.folder/name
                if self.sha(p)!=h:raise ValueError('Journal SHA mismatch')
                r=read(p);rows=[(v['span'],v['features22']) for v in r['rows']]
                if (r['spec_sha'],r['head_sha'],r['schema'])!=(spec_sha,head_sha,self.schema) or p.stem!=digest(self.key(r['input_sha'],r['side'],rows)):raise ValueError('Journal key mismatch')
                self.add_prediction(r['input_sha'],r['side'],rows,r['prediction'],dict(path=str(p),sha256=h))

    @staticmethod
    def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

    def key(self,input_sha,side,rows):
        return (*super().key(input_sha,side,rows),self.schema)

    def rank(self,frozen,side,rows):
        ds=frozen['dataset']
        if digest(ds)!=frozen['sha256']:raise ValueError('Exact closed market SHA required')
        for span,v in rows:
            if len(span)!=2 or any(type(x) is not int for x in span) or not 0<=span[0]<span[1]<len(ds['bars']):raise ValueError('Closed integer candidate required')
        key=self.key(frozen['sha256'],side,rows);cached=self.entries.get(key)
        if cached is not None:
            answer=deepcopy(cached['prediction']);kind='completed_runtime_kernel_inference';origin=cached['origin']
        else:
            values=np.asarray([v for s,v in rows],dtype=float)
            if len(rows) and self.model.n_features_in_==23:
                ctx=Context(ds,len(ds['bars'])-1,side)
                values=np.c_[values,counts(ctx,[s for s,v in rows])]
            if not rows:answer=dict(chosen=None,order=[],independence_verified=False)
            else:
                margins=strengths(values,self.model);order=np.argsort(-margins,kind='stable')
                answer=dict(chosen=list(rows[int(order[0])][0]),order=[dict(span=list(rows[int(i)][0]),mean_symmetric_margin=float(margins[i])) for i in order],independence_verified=False,score_scope='Mean antisymmetric decision margins, not probabilities')
            path=self.folder/(digest(key)+'.json')
            save(path,dict(spec_sha=self.spec_sha,head_sha=self.head_sha,schema=self.schema,input_sha=key[1],side=side,rows=row_form(rows),prediction=answer))
            h=self.sha(path);self.manifest['entries'][path.name]=h;save(self.path,self.manifest)
            origin=dict(path=str(path),sha256=h);kind='new_kernel_inference'
            if rows:self.add_prediction(key[1],side,rows,answer,origin)
        self.counts[kind]+=1;self.events.append(dict(head_sha=self.head_sha,input_sha=key[1],side=side,pool_sha=key[3],schema=self.schema,kind=kind,origin=origin))
        return answer
