"""Shared stop guard: retain analysis/GT while cancelling active scan intent."""
from web.services.opportunities import expire

def deactivate(conn,sid,now,stop_daily=False):
 cancelled=conn.execute("UPDATE analysis_tasks SET state='cancelled',finished_at=?,error_message='品种已停用' WHERE stock_id=? AND state IN ('queued','running')",(now,sid)).rowcount
 if cancelled:conn.execute("UPDATE stocks SET status='error',error_message='品种已停用',analysis_task_id=NULL WHERE id=?",(sid,))
 else:conn.execute('UPDATE stocks SET analysis_task_id=NULL WHERE id=?',(sid,))
 expire(conn,sid,now)
 if stop_daily:
  conn.execute("UPDATE scan_daily_targets SET state='cancelled' WHERE stock_id=? AND state IN ('pending','queued','failed')",(sid,))
  conn.execute('DELETE FROM scan_focus WHERE stock_id=? AND valid_until>?',(sid,now))
