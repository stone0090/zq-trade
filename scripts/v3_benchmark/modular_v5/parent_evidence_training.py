"""Fitting-only symmetric pairs with the original per-case total mass fixed."""
from copy import deepcopy
import warnings
import numpy as np
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.exceptions import ConvergenceWarning


def paired_cases(cases):
    differences=[];masses=[];order=[]
    for case in cases:
        positive=np.asarray(case['positive'],dtype=float);negative=np.asarray(case['negative'],dtype=float);mass=float(case['mass'])
        if positive.ndim!=2 or negative.ndim!=2 or not len(positive) or not len(negative) or positive.shape[1]!=22 or negative.shape[1]!=22 or not np.isfinite(positive).all() or not np.isfinite(negative).all() or not np.isfinite(mass) or mass<=0:raise ValueError('Mixed original22 case and positive original mass required')
        amount=len(positive)*len(negative);weight=mass/(2*amount)
        for a in positive:
            for b in negative:differences.append(a-b);masses.append(weight);order.append(case['n'])
    if not differences:raise ValueError('Nonempty original case cohort required')
    return np.asarray([*differences,*[-v for v in differences]]),np.asarray([True]*len(differences)+[False]*len(differences)),np.asarray([*masses,*masses]),[*order,*order]


def fit_frozen_scaler(old,X,y,weights):
    if old.n_features_in_!=22:raise ValueError('Original22 model required')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always',ConvergenceWarning);classifier=clone(old[-1]).fit(old[0].transform(X),y,sample_weight=weights)
    model=make_pipeline(deepcopy(old[0]),classifier)
    proof=dict(converged=not any(issubclass(w.category,ConvergenceWarning) for w in caught) and bool(np.all(classifier.n_iter_<classifier.max_iter)),warnings=[dict(category=w.category.__name__,message=str(w.message)) for w in caught],iterations=list(map(int,classifier.n_iter_)))
    return model,proof
