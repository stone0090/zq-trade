import unittest
from .class_support_audit import fallback


class ClassSupportTest(unittest.TestCase):
    def test_only_valid_unrepresented_component_grade_can_replace(self):
        self.assertEqual(fallback('2nd','3rd',['1st','2nd'],['1st','2nd','3rd']),'3rd')
        self.assertEqual(fallback('2nd','1st',['1st','2nd'],['1st','2nd','3rd']),'2nd')

    def test_pending_and_inapplicable_are_not_invented_rare_grades(self):
        for value in ('待定','不适用','unknown'):
            self.assertEqual(fallback('A',value,['A','B'],['S','A','B','C']),'A')


if __name__=='__main__':unittest.main()
