import copy,unittest
from datetime import datetime,timedelta
from web.services.scan_joint_m35.geometry import bind,mirror,validate,BRANCH_EVENTS

def fixture(mode='intent',branch='key_level_breakout'):
 start=datetime(2026,1,1);bars=[dict(bar_id=f'b{i}',source_time=(start+timedelta(hours=i)).isoformat(),open=10.,high=10.5,low=9.5,close=10.,volume=100.) for i in range(120)]
 for i in (2,3,6,7):bars[i].update(open=12,high=12.5,low=11.5,close=12)
 for i in (100,101,102,110,111,112,113):bars[i].update(open=11,high=13,low=10.8,close=12)
 bars[106].update(open=10,high=10.4,low=9.8,close=10.2)
 all_events={'structure':[0,109],'tests':[[0,1],[4,5],[8,9]],'squeeze':[105,108],'startup':[110,110], 'confirmation':[111,113], 'prior_breakout':[100,100],'run':[101,102],'return':[104,104],'reaction':[105,106],'lean':[104,104],'concentration':[20,90]}
 events={k:all_events[k] for k in BRANCH_EVENTS[mode,branch]}
 return bind({'task_id':'engineering-fixture','mode':mode,'branch':branch,'direction':'long','instrument_type':'stock','origin':'synthetic_not_teacher_GT','bars':bars,'cutoff':bars[-1]['source_time'],'level':[9.9,10.5],'events':events,'rule_refs':{k:'provisional text reference; not reviewed audio' for k in events}})
def changed(inp,fn):
 value=copy.deepcopy(inp);value.pop('input_sha256');fn(value);return bind(value)

