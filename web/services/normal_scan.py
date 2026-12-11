"""Ordinary scan: completed-bar rule engine; model research stays independent."""
from web.services.research_live import CompletedBarRuleBackend
from web.services.scan_context import NORMAL_SUPPORT

class NormalRuleBackend(CompletedBarRuleBackend):
    def fetch_bars(self,symbol,market,receipt_dir):
        from web.services.normal_quotes import fetch_bars
        return fetch_bars(symbol,market,receipt_dir=receipt_dir)

def analyze(symbol,end_date,chart_dir,*,context):
    if any(context.get(k)!=v for k,v in NORMAL_SUPPORT.items()):
        raise ValueError('普通扫描策略范围不一致')
    # Do not pass the legacy research context: that contract forces long.
    result=NormalRuleBackend().analyze(symbol,end_date,chart_dir)
    result['score_card']['scan_task_context']=context
    result['score_card']['scan_execution_policy']='attention-v4'
    return result
