import unittest
from unittest.mock import patch
from web.services.research_live import status
class FeedStatusTests(unittest.TestCase):
 def test_manual_refresh_does_not_claim_autopoll(self):
  with patch.dict('os.environ',{'ZQ_PLAN_RESEARCH_ENABLED':'1','ZQ_PLAN_RESEARCH_AUTOPOLL':'0'}):self.assertFalse(status()['autopoll_enabled'])
 def test_active_and_disabled_poll_settings(self):
  for enabled,poll,expected in [('1','1',True),('0','1',False),('1','0',False)]:
   with patch.dict('os.environ',{'ZQ_PLAN_RESEARCH_ENABLED':enabled,'ZQ_PLAN_RESEARCH_AUTOPOLL':poll}):self.assertEqual(status()['autopoll_enabled'],expected)
