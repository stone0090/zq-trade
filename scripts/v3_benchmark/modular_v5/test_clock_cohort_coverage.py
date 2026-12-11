import unittest
from dataclasses import dataclass
from types import SimpleNamespace
from .clock_cohort_coverage import eligible_additions,install_clocks,clock_layers,VERSION


@dataclass(frozen=True)
class Node:
    previous:object=None
    original:object=None
    clock_head:object=None
    DL_model:object=None
    variant:str=''


class ClockCoverageTest(unittest.TestCase):
    def test_only_unambiguous_missing_development_cases_in_allowed_sources(self):
        meta=[dict(n=i,split='validation' if i==3 else 'development',cluster='blocked' if i==6 else 'allowed',sha=str(i)) for i in range(1,7)];cells=[dict(n=i,at=10,side='long') for i in range(1,7)]+[dict(n=4,at=11,side='long')];coords={i:[[10,'long',1,2],[11,'long',1,2],[10,'short',1,2]] for i in range(1,7)};coords[5]=[[11,'long',1,2]]
        old=[dict(n=1)];rows,rejected=eligible_additions(meta,cells,old,coords,{'allowed'});self.assertEqual([r['n'] for r in rows],[2]);self.assertEqual(rows[0]['targets'],[True,False,False]);self.assertEqual(rows[0]['weights'],[1,.5,.5]);self.assertEqual({r['reason'] for r in rejected},{'not_development','source_not_allowed','reference_clock_not_unique','reference_clock_not_in_frozen_pool'});self.assertEqual(old,[dict(n=1)])
    def test_only_two_heads_change_in_full_nested_bundle(self):
        old16=object();old17=object();DL=object();grades={'dl':object()};guard=object();b4=Node(original=({'locator':old16,'grades':grades},guard));b5=Node(previous=b4);b7=Node(previous=b5);b8=Node(previous=b7);b9=Node(previous=b8);b10=Node(previous=b9,clock_head=old17);b11=Node(previous=b10,DL_model=DL);b12=Node(previous=b11,variant=VERSION);new16=SimpleNamespace(n_features_in_=16);new17=SimpleNamespace(n_features_in_=17);altered=install_clocks(b12,new16,new17);n11,n10,*_,n4=clock_layers(altered)
        self.assertIs(n11.DL_model,DL);self.assertIs(n10.clock_head,new17);self.assertIs(n4.original[0]['locator'],new16);self.assertIs(n4.original[0]['grades'],grades);self.assertIs(n4.original[1],guard);self.assertIs(b4.original[0]['locator'],old16)
        with self.assertRaises(ValueError):install_clocks(b12,new17,None)
