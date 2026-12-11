"""The research backend must preserve the identity needed by auction validation."""
import unittest
from unittest.mock import patch
import pandas as pd
from web.services.research_live import ResearchRuleBackend
class ResearchIdentityTests(unittest.TestCase):
    def test_verified_hk_auction_source_survives_backend_boundary(self):
        frame=pd.DataFrame({'Open':[10.],'High':[11.],'Low':[9.],'Close':[10.],'Volume':[100.]},index=pd.to_datetime(['2026-10-05 15:30:00']))
        frame.attrs={'closed_bar_times':['2026-10-05T08:10:00Z'],'bar_spans':[{'provider_start':'2026-10-05T15:30:00+08:00','coverage':[['2026-10-05T15:30:00+08:00','2026-10-05T16:10:00+08:00']]}]}
        def analyze(*args,frame,**kw):
            return {'score_card':{'input_evidence':{'dataset':{'bars':[{'time':str(frame.index[-1])}]}}}}
        with patch('web.services.research_live.require_isolated'),patch('web.services.research_live.fetch_research_bars',return_value=(frame,{'includes_closing_auction':True,'provider_time_label':'start'})),patch('web.services.analysis._rule_analyze_stock',side_effect=analyze):
            result=ResearchRuleBackend().analyze('00700')
        self.assertEqual(result['engine'],'rules-research-closed-bars')
        self.assertTrue(result['score_card']['market_data_provenance']['includes_closing_auction'])
        self.assertEqual(result['score_card']['input_evidence']['dataset']['bars'][0]['time'],'2026-10-05 16:10:00')
