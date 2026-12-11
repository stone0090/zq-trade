import unittest
from unittest.mock import patch,Mock
import requests
from web.services.research_quotes import _fetch_yahoo_response
class YahooEndpointTests(unittest.TestCase):
 def test_primary_success_has_no_extra_call(self):
  r=Mock()
  with patch('requests.get',return_value=r) as get:
   self.assertEqual(_fetch_yahoo_response('0700.HK'),(r,'query1',[]));self.assertEqual(get.call_count,1)
 def test_timeout_recovers_same_supplier_secondary(self):
  r=Mock()
  with patch('requests.get',side_effect=[requests.ReadTimeout('failed'),r]) as get:
   response,host,failures=_fetch_yahoo_response('0700.HK');self.assertIs(response,r);self.assertEqual(host,'query2');self.assertEqual(failures,[{'host':'query1','error_type':'ReadTimeout'}]);self.assertIn('query2.finance.yahoo.com',get.call_args.args[0])
 def test_both_fail_no_cached_or_fake_result(self):
  with patch('requests.get',side_effect=requests.ReadTimeout('failed')) as get:
   with self.assertRaisesRegex(ValueError,'两个行情端点均失败'):_fetch_yahoo_response('0700.HK')
   self.assertEqual(get.call_count,2)
 def test_existing_system_proxy_is_used_without_mutating_settings(self):
  import os
  r=Mock()
  with patch.dict(os.environ,{'ZQ_RESEARCH_QUOTE_PROXY':''}),patch('urllib.request.getproxies',return_value={'https':'http://127.0.0.1:1082'}),patch('requests.get',return_value=r) as get:
   _fetch_yahoo_response('0700.HK')
   self.assertEqual(get.call_args.kwargs['proxies'],{'http':'http://127.0.0.1:1082','https':'http://127.0.0.1:1082'})
