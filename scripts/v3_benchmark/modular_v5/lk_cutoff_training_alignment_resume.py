"""Resume the frozen trial with JSON-normalized cutoff receipts.

The original run sealed all ten fitted heads before a tuple/list receipt
comparison failed. Only normalize serialization in the point assertion;
measurements, heads, branches and the original model-spec digest stay fixed.
"""
import argparse
from pathlib import Path
from unittest.mock import patch
from . import lk_cutoff_training_alignment as original
from .facts import plain


def run(study,source,out):
    point=original.point
    def normalized(*args,**kwargs):
        assessment,features,receipt=point(*args,**kwargs)
        return assessment,features,plain(receipt)
    with patch.object(original,'point',normalized):original.run(study,source,out)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['study','source','out']:p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
