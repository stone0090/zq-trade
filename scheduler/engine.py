"""定时任务引擎 — APScheduler 封装"""
import json
import uuid
import logging
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR

from web.database import get_db

logger = logging.getLogger(__name__)

_scheduler: Optional[BackgroundScheduler] = None

# ─── 任务定义 ───

JOB_DEFINITIONS = {
    "visual_review": {"name":"视觉复核待办","trigger":"interval","trigger_args":{"seconds":15},
                      "func":"scheduler.jobs:visual_review","enabled":True},
    "scan_sweep": {"name":"按机会分层扫描","trigger":"interval","trigger_args":{"minutes":1},
                   "func":"scheduler.jobs:scan_sweep","enabled":True},
    "alert_delivery": {"name":"发送机会提醒","trigger":"interval","trigger_args":{"seconds":15},
                       "func":"scheduler.jobs:alert_delivery","enabled":True},
}



def _log_job_event(event):
    """记录任务执行结果到 job_logs"""
    job_id = event.job_id
    now = datetime.now().isoformat()
    duration_ms = int((event.scheduled_run_time.timestamp() - datetime.now().timestamp()) * -1000) if event.scheduled_run_time else 0

    try:
        with get_db() as conn:
            if event.exception:
                conn.execute(
                    """INSERT INTO job_logs (id, job_name, started_at, finished_at, duration_ms, status, error_message)
                       VALUES (?, ?, ?, ?, ?, 'error', ?)""",
                    (str(uuid.uuid4()), job_id, now, now, max(0, duration_ms), str(event.exception))
                )
            else:
                result = str(event.retval) if event.retval else ""
                conn.execute(
                    """INSERT INTO job_logs (id, job_name, started_at, finished_at, duration_ms, status, result_summary)
                       VALUES (?, ?, ?, ?, ?, 'success', ?)""",
                    (str(uuid.uuid4()), job_id, now, now, max(0, duration_ms), result[:500])
                )
    except Exception as e:
        logger.warning(f"记录任务日志失败: {e}")


def _restore_pause_states():
    """服务启动后，从 job_config.paused 恢复暂停状态"""
    try:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT job_id FROM job_config WHERE paused = 1"
            ).fetchall()
        for r in rows:
            job_id = r['job_id']
            if _scheduler and _scheduler.get_job(job_id):
                _scheduler.pause_job(job_id)
                logger.info(f"恢复暂停状态: {job_id}")
    except Exception as e:
        logger.warning(f"恢复暂停状态失败: {e}")


def start_scheduler():
    """启动定时任务调度器"""
    global _scheduler
    if _scheduler and _scheduler.running:
        return

    _scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    _scheduler.add_listener(_log_job_event, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)

    configs = _load_job_configs()
    for job_id, definition in JOB_DEFINITIONS.items():
        job_def=dict(definition)
        saved = configs.get(job_id,{})
        # Old all-universe cron settings cannot override the tier due checker.
        if job_id!='scan_sweep' and saved.get("trigger_type") and saved.get("trigger_args"):
            job_def["trigger"] = saved["trigger_type"]
            job_def["trigger_args"] = json.loads(saved["trigger_args"])
        if not job_def["enabled"]:
            continue

        if job_def["trigger"] == "cron":
            trigger = CronTrigger(timezone="Asia/Shanghai", **job_def["trigger_args"])
        else:
            trigger = IntervalTrigger(timezone="Asia/Shanghai", **job_def["trigger_args"])

        _scheduler.add_job(
            job_def["func"],
            trigger=trigger,
            id=job_id,
            name=job_def["name"],
            replace_existing=True,
            misfire_grace_time=60,
            max_instances=1,
            coalesce=True,
        )

    _scheduler.start()

    # 恢复持久化的暂停状态
    _restore_pause_states()

    logger.info(f"定时任务引擎启动，{sum(1 for d in JOB_DEFINITIONS.values() if d['enabled'])} 个任务已注册")


def stop_scheduler():
    """停止定时任务调度器"""
    global _scheduler
    if _scheduler and _scheduler.running:
        try:
            _scheduler.shutdown(wait=False)
            logger.info("定时任务引擎已停止")
        except Exception as e:
            logger.warning(f"定时任务引擎停止时出现异常(可忽略): {e}")


def get_scheduler() -> Optional[BackgroundScheduler]:
    return _scheduler


# ─── 默认任务描述 ───

_DEFAULT_DESCRIPTIONS = {
    "scan_sweep":"近日按小时复查；其他到期品种从收盘10分钟后分批扫描，目标开盘前30分钟完成；单队列按截止优先排程并估算容量。",
    "alert_delivery":"发送已持久化的机会提醒；失败有限重试，过期或停用品种不发送。",
}



def _load_job_configs() -> dict:
    """从 job_config 表加载自定义配置"""
    configs = {}
    try:
        with get_db() as conn:
            rows = conn.execute("SELECT * FROM job_config").fetchall()
            for r in rows:
                configs[r['job_id']] = dict(r)
    except Exception:
        pass
    return configs


def get_all_jobs_status() -> list[dict]:
    """获取所有任务状态
    state: active=调度中, paused=已暂停, disabled=未启用/调度器未运行
    """
    configs = _load_job_configs()

    result = []
    for job_id, job_def in JOB_DEFINITIONS.items():
        cfg = configs.get(job_id, {})
        default_desc = _DEFAULT_DESCRIPTIONS.get(job_id, "")

        info = {
            "id": job_id,
            "name": cfg.get("custom_name") or job_def["name"],
            "description": cfg.get("custom_description") or default_desc,
            "trigger": job_def["trigger"],
            "trigger_args": job_def["trigger_args"],
            "enabled": job_def["enabled"],
            "state": "disabled",
            "next_run": None,
            "sort_order": cfg.get("sort_order", 999),
        }

        if _scheduler and _scheduler.running:
            job = _scheduler.get_job(job_id)
            if job:
                if job.next_run_time is not None:
                    info["state"] = "active"
                    info["next_run"] = job.next_run_time.isoformat()
                else:
                    info["state"] = "paused"
            else:
                info["state"] = "disabled"
        else:
            info["state"] = "disabled"

        result.append(info)

    result.sort(key=lambda x: x["sort_order"])
    return result


def pause_job(job_id: str) -> bool:
    if _scheduler and _scheduler.get_job(job_id):
        _scheduler.pause_job(job_id)
        _persist_pause_state(job_id, True)
        logger.info(f"任务 {job_id} 已暂停")
        return True
    return False


def resume_job(job_id: str) -> bool:
    if _scheduler and _scheduler.get_job(job_id):
        _scheduler.resume_job(job_id)
        _persist_pause_state(job_id, False)
        logger.info(f"任务 {job_id} 已恢复")
        return True
    return False


def _persist_pause_state(job_id: str, paused: bool):
    """将暂停状态持久化到 job_config 表"""
    try:
        with get_db() as conn:
            existing = conn.execute(
                "SELECT job_id FROM job_config WHERE job_id=?", (job_id,)
            ).fetchone()
            if existing:
                conn.execute("UPDATE job_config SET paused=? WHERE job_id=?", (1 if paused else 0, job_id))
            else:
                conn.execute(
                    "INSERT INTO job_config (job_id, paused, sort_order) VALUES (?,?,?)",
                    (job_id, 1 if paused else 0, 999)
                )
    except Exception as e:
        logger.warning(f"持久化暂停状态失败: {e}")


def run_job_now(job_id: str) -> bool:
    """立即执行一次任务"""
    job_def = JOB_DEFINITIONS.get(job_id)
    if not job_def:
        return False
    if _scheduler and _scheduler.running:
        _scheduler.add_job(
            job_def["func"],
            id=f"{job_id}_manual_{uuid.uuid4().hex[:8]}",
            name=f"{job_def['name']}(手动)",
            replace_existing=False,
        )
        return True
    return False


def update_job_trigger(job_id: str, trigger_type: str, trigger_args: dict) -> bool:
    """更新任务的调度周期"""
    if job_id not in JOB_DEFINITIONS:
        return False

    if trigger_type not in ('cron','interval'):
        raise ValueError('不支持的调度类型')
    if trigger_type == 'interval' and sum(float(trigger_args.get(k,0)) for k in ('weeks','days','hours','minutes','seconds')) <= 0:
        raise ValueError('调度间隔必须大于零')
    trigger = (CronTrigger if trigger_type == 'cron' else IntervalTrigger)(timezone='Asia/Shanghai', **trigger_args)
    with get_db() as conn:
        conn.execute("INSERT INTO job_config(job_id,trigger_type,trigger_args) VALUES (?,?,?) ON CONFLICT(job_id) DO UPDATE SET trigger_type=excluded.trigger_type,trigger_args=excluded.trigger_args",
                     (job_id,trigger_type,json.dumps(trigger_args)))
    JOB_DEFINITIONS[job_id]['trigger'] = trigger_type
    JOB_DEFINITIONS[job_id]['trigger_args'] = trigger_args
    if _scheduler and _scheduler.running:
        paused = _scheduler.get_job(job_id).next_run_time is None
        _scheduler.reschedule_job(job_id,trigger=trigger)
        if paused:
            _scheduler.pause_job(job_id)

    return True


def update_job_config(job_id: str, name: str = None, description: str = None) -> bool:
    """更新任务自定义名称和描述"""
    if job_id not in JOB_DEFINITIONS:
        return False
    try:
        with get_db() as conn:
            existing = conn.execute(
                "SELECT job_id FROM job_config WHERE job_id=?", (job_id,)
            ).fetchone()
            if existing:
                if name is not None:
                    conn.execute("UPDATE job_config SET custom_name=? WHERE job_id=?", (name, job_id))
                if description is not None:
                    conn.execute("UPDATE job_config SET custom_description=? WHERE job_id=?", (description, job_id))
            else:
                conn.execute(
                    "INSERT INTO job_config (job_id, custom_name, custom_description, sort_order) VALUES (?,?,?,?)",
                    (job_id, name, description, 0)
                )
        return True
    except Exception as e:
        logger.error(f"更新任务配置失败: {e}")
        return False


def update_jobs_order(job_ids: list) -> bool:
    """根据传入的 job_id 列表更新排序"""
    try:
        with get_db() as conn:
            for idx, job_id in enumerate(job_ids):
                existing = conn.execute(
                    "SELECT job_id FROM job_config WHERE job_id=?", (job_id,)
                ).fetchone()
                if existing:
                    conn.execute("UPDATE job_config SET sort_order=? WHERE job_id=?", (idx, job_id))
                else:
                    conn.execute(
                        "INSERT INTO job_config (job_id, sort_order) VALUES (?,?)",
                        (job_id, idx)
                    )
        return True
    except Exception as e:
        logger.error(f"更新任务排序失败: {e}")
        return False
