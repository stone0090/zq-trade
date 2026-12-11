"""Declare the adapter's actual17-column public sklearn input contract.

The enclosed fitted classifier remains18 columns. No feature matrix or model
attribute is disguised: the adapter checks17 and explicitly derives column18.
The original source and failed integration receipt remain preserved.
"""
from unittest.mock import patch
from . import clock_body_runtime as previous


class BoundBodyHead(previous.BoundBodyHead):
    n_features_in_=17

    @property
    def classes_(self):return self.model.classes_


install=previous.install
VERSION=previous.VERSION


def predict(snapshot,bundle,model,coords,old17,facts):
    with patch.object(previous,'BoundBodyHead',BoundBodyHead):
        return previous.predict(snapshot,bundle,model,coords,old17,facts)
