import unittest,os,urllib.request
from unittest.mock import patch
from core.data.fetcher import _system_proxies,_get_proxies
class SystemProxyTests(unittest.TestCase):
 def test_system_proxy_survives_domestic_no_proxy(self):
  with patch.dict(os.environ,{'NO_PROXY':'sinajs.cn'},clear=True),patch('sys.platform','darwin'),patch.object(urllib.request,'getproxies_macosx_sysconf',return_value={'http':'http://127.0.0.1:1082','https':'http://127.0.0.1:1082','no':'*.local'},create=True):
   self.assertEqual(_get_proxies(),{'http':'http://127.0.0.1:1082','https':'http://127.0.0.1:1082'})
 def test_explicit_environment_wins(self):
  with patch.dict(os.environ,{'HTTPS_PROXY':'http://127.0.0.1:9999'},clear=True),patch('core.data.fetcher._system_proxies') as reader:
   self.assertEqual(_get_proxies(),{'http':'http://127.0.0.1:9999','https':'http://127.0.0.1:9999'});reader.assert_not_called()
 def test_other_platform_does_not_read_macos(self):
  with patch('sys.platform','linux'),patch.object(urllib.request,'getproxies_macosx_sysconf',create=True) as reader:self.assertEqual(_system_proxies(),{});reader.assert_not_called()
 def test_unavailable_system_settings(self):
  with patch('sys.platform','darwin'),patch.object(urllib.request,'getproxies_macosx_sysconf',side_effect=OSError('unavailable'),create=True):self.assertEqual(_system_proxies(),{})
