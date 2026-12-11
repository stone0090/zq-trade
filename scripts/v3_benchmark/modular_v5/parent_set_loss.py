"""Optimize selecting any acceptable candidate, instead of all binary pairs.

Training-only positive masks retain the existing coordinate tolerance. Runtime
uses an ordinary linear utility with the frozen source-training scaler. A
utility is not a probability or a certificate of structural independence.
"""
from copy import deepcopy
import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp
from sklearn.base import BaseEstimator
from sklearn.pipeline import make_pipeline


class LinearParentUtility(BaseEstimator):
    def __init__(self,C=.2,tol=.0001,max_iter=500):self.C,self.tol,self.max_iter=C,tol,max_iter
    def fit(self,X,y=None):
        raise TypeError('Use fit_cases with the frozen original scaler and case masks')
    def decision_function(self,X):
        X=np.asarray(X,dtype=float)
        if X.ndim!=2 or X.shape[1]!=self.n_features_in_ or not np.isfinite(X).all():raise ValueError('Finite original parent feature matrix required')
        return X@self.coef_[0]


def loss_gradient(coef,groups,C):
    """Mean mass-weighted -log softmax mass of all good candidates, plus L2."""
    coef=np.asarray(coef,dtype=float);mass=sum(weight for X,good,weight in groups)
    if not np.isfinite(C) or C<=0 or not np.isfinite(mass) or mass<=0:raise ValueError('Positive regularizer and case mass required')
    loss=0.;grad=np.zeros_like(coef)
    for X,good,weight in groups:
        scores=X@coef;all_log=logsumexp(scores);good_log=logsumexp(scores[good]);p=np.exp(scores-all_log);q=np.exp(scores[good]-good_log)
        loss+=weight*(all_log-good_log);grad+=weight*(p@X-q@X[good])
    return float(loss/mass+(coef@coef)/(2*C*mass)),grad/mass+coef/(C*mass)


def fit_cases(cases,old):
    scaler,original=old
    if original.solver!='lbfgs' or old.n_features_in_!=22:raise ValueError('Original22 weighted LBFGS head required')
    groups=[]
    for case in cases:
        X=np.asarray(case['values'],dtype=float);good=np.asarray(case['positive']);weight=float(case['weight'])
        if X.ndim!=2 or X.shape[1]!=22 or not np.isfinite(X).all() or good.dtype!=bool or good.shape!=(len(X),) or not good.any() or good.all() or not np.isfinite(weight) or weight<=0:raise ValueError('Original mixed positive/negative candidate case and positive mass required')
        groups.append((scaler.transform(X),good,weight))
    if not groups:raise ValueError('Nonempty original case cohort required')
    C=float(original.C);initial=original.coef_[0].copy();initial_value=loss_gradient(initial,groups,C)[0]
    options=dict(maxiter=original.max_iter,maxls=50,gtol=original.tol,ftol=64*np.finfo(float).eps)
    result=minimize(loss_gradient,initial,args=(groups,C),method='L-BFGS-B',jac=True,options=options)
    final,grad=loss_gradient(result.x,groups,C)
    if not np.isfinite(final) or not np.isfinite(grad).all() or final>initial_value+1e-12:raise ValueError('Optimizer did not yield a finite non-increasing objective')
    head=LinearParentUtility(C=C,tol=original.tol,max_iter=original.max_iter);head.coef_=np.asarray([result.x]);head.intercept_=np.zeros(1);head.classes_=old.classes_.copy();head.n_features_in_=22
    receipt=dict(success=bool(result.success),status=int(result.status),message=str(result.message),iterations=int(result.nit),function_calls=int(result.nfev),initial_objective=float(initial_value),final_objective=float(final),gradient_max_abs=float(np.max(np.abs(grad))),total_case_mass=float(sum(g[2] for g in groups)),training_cases=len(groups),optimizer='L-BFGS-B',options=options,C=C,intercept='Zero; case-wise common utility offsets cancel exactly',utility_scope='Uncalibrated linear preference, no probability or independence claim')
    return make_pipeline(deepcopy(scaler),head),receipt
