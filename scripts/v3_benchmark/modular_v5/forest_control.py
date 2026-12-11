"""Exact frozen-forest reproduction before claiming a one-factor refit."""
import numpy as np
from sklearn.base import clone


def verify_forest(original,X,y):
    repeated=clone(original).fit(X,y)
    assert original.get_params()==repeated.get_params()
    np.testing.assert_array_equal(original.classes_,repeated.classes_)
    for a,b in zip(original.estimators_,repeated.estimators_):
        for field in ('feature','threshold','value','children_left','children_right','n_node_samples','weighted_n_node_samples'):
            np.testing.assert_array_equal(getattr(a.tree_,field),getattr(b.tree_,field))
    assert len(original.estimators_)==len(repeated.estimators_)
    return len(repeated.estimators_)
