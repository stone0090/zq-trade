import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from .parent_kernel_journal import JournaledKernelRankings
from . import test_parent_archived_rbf as fixtures


class KernelJournalTests(unittest.TestCase):
    def test_committed_prediction_survives_restart_without_reranking(self):
        frozen,rows=fixtures.ArchivedKernelTests().inputs()
        with tempfile.TemporaryDirectory() as folder:
            first=JournaledKernelRankings(fixtures.NonlinearMargin(),'h'*64,folder,'s'*64);expected=first.rank(frozen,'long',rows);self.assertEqual(first.counts['new_kernel_inference'],1);second=JournaledKernelRankings(fixtures.NonlinearMargin(),'h'*64,folder,'s'*64)
            with patch('scripts.v3_benchmark.modular_v5.parent_archived_rbf.strengths',side_effect=AssertionError('completed inference must not rerun')):self.assertEqual(second.rank(frozen,'long',rows),expected)
            self.assertEqual(second.counts['completed_runtime_kernel_inference'],1)

    def test_modified_receipt_or_wrong_model_spec_rejected(self):
        frozen,rows=fixtures.ArchivedKernelTests().inputs()
        with tempfile.TemporaryDirectory() as folder:
            first=JournaledKernelRankings(fixtures.NonlinearMargin(),'h'*64,folder,'s'*64);first.rank(frozen,'long',rows)
            with self.assertRaises(ValueError):JournaledKernelRankings(fixtures.NonlinearMargin(),'x'*64,folder,'s'*64)
            p=next(p for p in Path(folder).glob('*.json') if p.name!='manifest.json');p.write_text(p.read_text()+' ')
            with self.assertRaises(ValueError):JournaledKernelRankings(fixtures.NonlinearMargin(),'h'*64,folder,'s'*64)


if __name__=='__main__':unittest.main()
