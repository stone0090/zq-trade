"""Web scheduling and migrations for opportunity horizons."""
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo

from core.data.market_clock import (
    ZONES as ZONES,
    analysis_mode as analysis_mode,
    latest_bucket as latest_bucket,
    session_slots as session_slots,
)
from core.opportunity_horizon import (
    ATTENTION_VERSION as ATTENTION_VERSION,
    DAYS as DAYS,
    LABELS as LABELS,
    POLICY_VERSION as POLICY_VERSION,
    _classify_direction as _classify_direction,
    attention_review as attention_review,
    classify as classify,
)

def scan_window_open(market,now=None):
    from web.services.market_clock import market_open
    now=now or datetime.now(timezone.utc)
    if not market_open(market,now):return False
    local=now.astimezone(ZoneInfo(ZONES[market]));slots=session_slots(market,local.date())
    return bool(slots and now>=slots[0])

def next_due(market,horizon,finished):
    """Hourly active review; other tiers work after close, ahead of next open."""
    now=datetime.fromisoformat(finished).astimezone(ZoneInfo(ZONES[market]))
    if horizon=='soon':return (now+timedelta(hours=1)).astimezone().replace(tzinfo=None).isoformat()
    from web.services.premarket_schedule import following_plan,local_db
    return local_db(following_plan(market,horizon,now)['start'])

def migrate(conn):
    from web.database import _ensure_column
    _ensure_column(conn,'stocks','opportunity_horizon',"TEXT DEFAULT 'other'")
    _ensure_column(conn,'stocks','opportunity_reason','TEXT')
    _ensure_column(conn,'stocks','horizon_version','TEXT')
    _ensure_column(conn,'stocks','scan_window_start_at','TEXT')
    _ensure_column(conn,'stocks','scan_deadline_at','TEXT')
    import json
    for row in conn.execute("SELECT id,market,score_card_json,dl_grade,pt_grade,lk_grade,sf_grade,ty_grade,dn_grade,last_scan_success_at FROM stocks WHERE end_date IS NULL AND monitoring_state IS NOT NULL AND horizon_version IS NULL").fetchall():
        r=dict(row)
        try:card=json.loads(r['score_card_json'] or '{}')
        except ValueError:card={}
        horizon,reason=classify(r,card)
        due=next_due(r['market'],horizon,r['last_scan_success_at']) if r['last_scan_success_at'] else None
        conn.execute("UPDATE stocks SET opportunity_horizon=?,opportunity_reason=?,horizon_version='attention-v4',next_scan_at=CASE WHEN scan_error IS NULL THEN ? ELSE next_scan_at END WHERE id=?",(horizon,reason,due,r['id']))
    for row in conn.execute("SELECT id,market,opportunity_horizon,last_scan_success_at,scan_error FROM stocks WHERE end_date IS NULL AND monitoring_state IS NOT NULL AND horizon_version IN ('attention-v1','attention-v2','attention-v3')").fetchall():
        due=next_due(row['market'],row['opportunity_horizon'],row['last_scan_success_at']) if row['last_scan_success_at'] else None
        conn.execute("UPDATE stocks SET horizon_version=?,next_scan_at=CASE WHEN scan_error IS NULL THEN ? ELSE next_scan_at END WHERE id=?",(POLICY_VERSION,due,row['id']))

    from web.services.premarket_schedule import refresh
    refresh(conn)
