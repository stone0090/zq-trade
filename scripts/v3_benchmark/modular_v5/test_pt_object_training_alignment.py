import unittest
from dataclasses import dataclass
from . import pt_object_scope as objects
from .pt_object_training_alignment import legacy_training_pool,with_grader


@dataclass
class Node:
    previous: object=None
    pt: object=None
    tag: object=None


class PTTrainingScopeTest(unittest.TestCase):
    def test_legacy_training_helpers_restore_on_failure(self):
        original=(objects.prepare_expanded,objects.extend_options)
        with self.assertRaises(ValueError):
            with legacy_training_pool():
                self.assertNotEqual(original,(objects.prepare_expanded,objects.extend_options));raise ValueError('fixture')
        self.assertEqual(original,(objects.prepare_expanded,objects.extend_options))
    def test_only_grade_head_is_replaced_in_nested_bundle(self):
        selector=object();old=object();model=object();base=Node(pt={'selector':selector,'grader':old},tag=object());b5=Node(previous=base,tag=object());b7=Node(previous=b5,tag=object());b8=Node(previous=b7,tag=object());result=with_grader(b8,model);newbase=result.previous.previous.previous
        self.assertIs(newbase.pt['selector'],selector);self.assertIs(newbase.pt['grader'].model,model);self.assertIs(base.pt['grader'],old)
        self.assertIs(result.tag,b8.tag);self.assertIs(result.previous.tag,b7.tag);self.assertIs(result.previous.previous.tag,b5.tag)
