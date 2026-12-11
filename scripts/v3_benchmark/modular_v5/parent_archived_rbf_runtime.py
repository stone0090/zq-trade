"""Same guarded shared-parent integration with archived nonlinear ranking."""
from unittest.mock import patch
from . import parent_evidence_runtime as previous
from .parent_evidence_domain import DomainParents


class ArchivedRBFParents(DomainParents):
    def __init__(self,selector,model=None,arm='archived_RBF',rankings=None,pool=None,base_cache=None):
        if model is not None and (rankings is None or rankings.model is not model):raise ValueError('Exact archived model and ranking cache identity required')
        super().__init__(selector,model,arm,pool,base_cache);self.rankings=rankings

    def select(self,frozen,side):
        def ranking(rows,head):
            if head is not self.model:raise ValueError('Wrong kernel head in shared-parent request')
            return self.rankings.rank(frozen,side,rows)
        with patch.object(previous,'rank_rows',ranking):return super().select(frozen,side)
