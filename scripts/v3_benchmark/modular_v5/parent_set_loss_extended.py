"""Dimension-general factory; objective/optimizer are unchanged from phase72."""
from copy import deepcopy
import numpy as np
from scipy.optimize import minimize
from sklearn.pipeline import make_pipeline
from .parent_set_loss import LinearParentUtility,loss_gradient


def fit_cases(cases,old):
    scaler,original=old;width=old.n_features_in_
    if original.solver!='lbfgs' or width not in (22,70):raise ValueError('Corresponding original22/70 binary LBFGS head required')
    groups=[]
    for case in cases:
        X=np.asarray(case['values'],dtype=float);good=np.asarray(case['positive']);weight=float(case['weight'])
        if X.ndim!=2 or X.shape[1]!=width or not np.isfinite(X).all() or good.dtype!=bool or good.shape!=(len(X),) or not good.any() or good.all() or not np.isfinite(weight) or weight<=0:raise ValueError('Original mixed candidate case and positive mass required')
        groups.append((scaler.transform(X),good,weight))
    if not groups:raise ValueError('Nonempty original case cohort required')
    C=float(original.C);initial=original.coef_[0].copy();initial_value=loss_gradient(initial,groups,C)[0];options=dict(maxiter=original.max_iter,maxls=50,gtol=original.tol,ftol=64*np.finfo(float).eps)
    result=minimize(loss_gradient,initial,args=(groups,C),method='L-BFGS-B',jac=True,options=options);final,grad=loss_gradient(result.x,groups,C)
    if not np.isfinite(final) or not np.isfinite(grad).all() or final>initial_value+1e-12:raise ValueError('Optimizer did not yield a finite non-increasing objective')
    head=LinearParentUtility(C=C,tol=original.tol,max_iter=original.max_iter);head.coef_=np.asarray([result.x]);head.intercept_=np.zeros(1);head.classes_=old.classes_.copy();head.n_features_in_=width
    receipt=dict(success=bool(result.success),status=int(result.status),message=str(result.message),iterations=int(result.nit),function_calls=int(result.nfev),initial_objective=float(initial_value),final_objective=float(final),gradient_max_abs=float(np.max(np.abs(grad))),total_case_mass=float(sum(g[2] for g in groups)),training_cases=len(groups),optimizer='L-BFGS-B',options=options,C=C,intercept='Zero; case-wise common utility offsets cancel exactly',utility_scope='Uncalibrated linear preference, no probability or independence claim')
    return make_pipeline(deepcopy(scaler),head),receipt
