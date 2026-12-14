"""After-close work windows for the existing single scan worker.

Daily/weekly/fortnightly cadence selects a trading session. Work starts after
the preceding close and targets completion 30 minutes before that session.
Estimates are capacity planning, never a guarantee of provider response times.
"""
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
import math,json
from web.services.market_clock import calendar
ZONES={'cn':'Asia/Shanghai','hk':'Asia/Hong_Kong','us':'America/New_York'}
VERSION='attention-v4'
STALE_WINDOW='；关注窗口='
STALE_BACKOFF='；相同过期行情重复失败，自动退避至下一窗口 '

def aware(value):
    value=datetime.fromisoformat(value) if isinstance(value,str) else value
    return value.astimezone(timezone.utc)

def local_db(value):return value.astimezone().replace(tzinfo=None).isoformat()

def window(market,session):
    cal=calendar(market,session.year)
    previous=cal.previous_session(session.isoformat())
    opening=cal.session_open(session.isoformat()).to_pydatetime()
    start=cal.session_close(previous).to_pydatetime()+timedelta(minutes=10)
    return {'market':market,'session':session.isoformat(),'start':start,'deadline':opening-timedelta(minutes=30),'opening':opening}

def next_window(market,after,*,target_date=None):
    stamp=aware(after);day=stamp.astimezone(ZoneInfo(ZONES[market])).date()
    if target_date is not None:day=max(day,target_date)
    for n in range(40):
        candidate=day+timedelta(days=n);cal=calendar(market,candidate.year)
        if not cal.is_session(candidate.isoformat()):continue
        plan=window(market,candidate)
        if plan['deadline']>stamp:return plan
    raise ValueError('无法找到盘前扫描窗口')

def following_plan(market,horizon,finished):
    stamp=aware(finished);current=next_window(market,stamp)
    if horizon=='week':
        # A completed after-close scan already serves the upcoming session.
        if current['start']<=stamp:
            return next_window(market,current['opening']+timedelta(seconds=1))
        return current
    days=7 if horizon=='fortnight' else 14
    target=datetime.fromisoformat(current['session']).date()+timedelta(days=days)
    return next_window(market,stamp,target_date=target)

def refresh(conn,now=None):
    now=now or datetime.now();stamp=aware(now)
    rows=conn.execute("SELECT id,market,opportunity_horizon,last_scan_success_at,next_scan_at,scan_error,scan_deadline_at,score_card_json FROM stocks WHERE monitoring_state='enabled' AND end_date IS NULL AND opportunity_horizon!='soon'").fetchall()
    for row in rows:
        try:card=json.loads(row['score_card_json'] or '{}')
        except ValueError:card={}
        joint=card.get('joint_judgement') or {}
        prepared_only=(card.get('scan_execution_policy') not in ('attention-v3','attention-v4')
                       and joint.get('decision')=='UNKNOWN'
                       and any(i.get('code')=='visual_review_pending' for i in joint.get('issues',[]) if isinstance(i,dict)))
        if not prepared_only and row['scan_deadline_at'] and aware(row['scan_deadline_at'])>stamp:continue
        plan=next_window(row['market'],stamp)
        if not prepared_only and not row['scan_deadline_at'] and row['last_scan_success_at'] and aware(row['last_scan_success_at'])>=plan['start']:
            plan=following_plan(row['market'],row['opportunity_horizon'],row['last_scan_success_at'])
        elif not prepared_only and not row['scan_deadline_at'] and row['next_scan_at'] and aware(row['next_scan_at'])>stamp:
            plan=next_window(row['market'],stamp,target_date=aware(row['next_scan_at']).astimezone(ZoneInfo(ZONES[row['market']])).date())
        # Preserve a failed attempt's backoff inside its active window.
        due=max(plan['start'],aware(row['next_scan_at'])) if row['scan_error'] and row['next_scan_at'] and aware(row['next_scan_at'])<plan['deadline'] else plan['start']
        if row['next_scan_at'] and (row['scan_error'] or '').endswith(STALE_BACKOFF+row['next_scan_at']):
            due=max(due,aware(row['next_scan_at']))
        conn.execute('UPDATE stocks SET next_scan_at=?,scan_window_start_at=?,scan_deadline_at=?,horizon_version=? WHERE id=?',
                     (local_db(due),local_db(plan['start']),local_db(plan['deadline']),VERSION,row['id']))

def capacity(conn,now=None):
    stamp=aware(now or datetime.now());plans=[]
    samples=[r[0] for r in conn.execute("SELECT (julianday(finished_at)-julianday(started_at))*86400 FROM analysis_tasks WHERE purpose='scan' AND state IN ('completed','failed') AND finished_at IS NOT NULL AND started_at IS NOT NULL ORDER BY finished_at DESC LIMIT 500") if r[0] and 0<r[0]<180]
    samples.sort();p95=samples[min(len(samples)-1,math.ceil(len(samples)*.95)-1)] if samples else 5
    seconds=max(3,p95*1.5) # shared minute-dispatch limit and measured worker speed
    total_work=0
    for market in ZONES:
        plan=next_window(market,stamp)
        count=conn.execute("SELECT COUNT(*) FROM stocks WHERE market=? AND monitoring_state='enabled' AND end_date IS NULL AND opportunity_horizon!='soon' AND (scan_deadline_at IS NULL OR scan_deadline_at<=?)",(market,local_db(plan['deadline']))).fetchone()[0]
        work=count*seconds;total_work+=work
        plans.append({'market':market,'session':plan['session'],'planned_start':local_db(plan['start']),'target_finish':local_db(plan['deadline']),'opening':local_db(plan['opening']),'pending':count,'work_seconds':round(work)})
    # One worker serves all markets: don't forecast each market as independent.
    cursor=stamp
    for plan in sorted(plans,key=lambda p:p['target_finish']):
        start=max(cursor,aware(plan['planned_start']));cursor=start+timedelta(seconds=plan['work_seconds']+300 if plan['pending'] else 0)
        plan.update(estimated_finish=local_db(cursor),at_risk=bool(plan['pending'] and cursor>aware(plan['target_finish'])))
    return {'plans':plans,'samples':len(samples),'p95_task_seconds':round(p95,2),'planning_seconds_per_stock':round(seconds,2),'safety':'1.5 × p95, dispatch at most 20/minute, 5-minute batch reserve; 30 minutes before open','single_worker':True}
