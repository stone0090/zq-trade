"""FastAPI 应用入口"""
import asyncio
import hashlib
import time
import uuid
from contextlib import asynccontextmanager
import sqlite3
import sys
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, Request, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.cors import CORSMiddleware
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

# 确保项目根目录在 sys.path
_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from web import config
from web.routes import gt_workbench
from web.routes import shadow_scans, gt_candidates, gt_rule_versions, gt_holdout, gt_evaluation
from web.database import init_db, get_db, get_connection
from web.routes import (
    tags, stocks, labels, scanner, release_reviews, holding_research, plan_research, intent_research,
    settings as settings_routes,
    scheduler as scheduler_routes,
    universe as universe_routes,
    monitor as monitor_routes,
    trading as trading_routes,
    dashboard as dashboard_routes,
)

@asynccontextmanager
async def lifespan(app):
    from web.services.runtime import acquire_runtime_lock, configure_logging, close_runtime_logging
    from web.services.analysis_tasks import get_task_manager, shutdown_task_manager
    from web.services.export import sync_csv_projection
    from scheduler.engine import start_scheduler, stop_scheduler
    lock = acquire_runtime_lock()
    retry_task = None
    try:
        configure_logging()
        init_db()
        if config.IMPORT_LABELED_CASES:
            from scripts.serve import _import_labeled_cases
            _import_labeled_cases()
        manager = get_task_manager()
        interrupted = manager.recover_interrupted()
        from web.services.shadow_scans import recover_interrupted as recover_shadow
        recover_shadow()
        manager.start()
        from web.services.alert_delivery import recover_delivery
        recover_delivery()
        app.state.started_at = time.monotonic()
        app.state.interrupted_tasks = interrupted
        if config.SCHEDULER_ENABLED:
            start_scheduler()
        async def retry_projection():
            while True:
                try:
                    await asyncio.to_thread(sync_csv_projection)
                    from web.services.opportunities import mark_stale_opportunities
                    await asyncio.to_thread(mark_stale_opportunities)
                except Exception:
                    logging.getLogger(__name__).exception('CSV 投影重试失败')
                await asyncio.sleep(30)
        retry_task = asyncio.create_task(retry_projection())
        async def plan_poll():
            import os
            while True:
                try:
                    await asyncio.to_thread(plan_research.store().tick)
                except Exception:
                    logging.getLogger(__name__).exception('独立计划研究本地评估失败')
                await asyncio.sleep(2)
        import os
        plan_task = (asyncio.create_task(plan_poll()) if os.environ.get('ZQ_PLAN_RESEARCH_ENABLED')=='1'
                     and os.environ.get('ZQ_PLAN_RESEARCH_AUTOPOLL','1')=='1' else None)
        yield
    finally:
        if retry_task:
            retry_task.cancel()
            try:
                await retry_task
            except asyncio.CancelledError:
                pass
        if 'plan_task' in locals() and plan_task:
            plan_task.cancel()
            try:await plan_task
            except asyncio.CancelledError:pass
        try:
            stop_scheduler()
            from web.services.visual_jobs import shutdown as shutdown_visual
            await asyncio.to_thread(shutdown_visual)
            await asyncio.to_thread(shutdown_task_manager)
        finally:
            close_runtime_logging()
            lock.release()


app = FastAPI(title='ZQ-Trade 机会扫描系统',lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)


@app.exception_handler(sqlite3.IntegrityError)
async def database_conflict(request: Request, exc):
    return JSONResponse(status_code=409,content={'detail':'记录冲突，请检查股票代码、截止日期或关联记录'})


@app.exception_handler(sqlite3.OperationalError)
async def database_unavailable(request: Request, exc):
    logging.getLogger(__name__).exception('数据库不可用 request_id=%s',request.state.request_id)
    return JSONResponse(status_code=503,content={'detail':'数据库暂时不可用，请稍后重试','request_id':request.state.request_id})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc):
    request_id = getattr(request.state,'request_id',None)
    logging.getLogger(__name__).exception('请求失败 request_id=%s',request_id)
    return JSONResponse(status_code=500,content={'detail':'操作失败，可使用请求编号查看服务日志','request_id':request_id})


@app.middleware('http')
async def request_context(request: Request, call_next):
    request.state.request_id = uuid.uuid4().hex
    origin = request.headers.get('origin')
    own_origin = f'{request.url.scheme}://{request.url.netloc}'
    allowed = set(config.CORS_ORIGINS) | {own_origin}
    if request.method not in ('GET','HEAD','OPTIONS') and origin and origin not in allowed:
        response = JSONResponse(status_code=403,content={'detail':'请求来源不受信任'})
    else:
        try:
            response = await call_next(request)
        except Exception:
            logging.getLogger(__name__).exception('请求失败 request_id=%s',request.state.request_id)
            response = JSONResponse(status_code=500,content={'detail':'操作失败，可使用请求编号查看服务日志','request_id':request.state.request_id})
    response.headers['X-Request-ID'] = request.state.request_id
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'same-origin'
    if request.method not in ('GET','HEAD','OPTIONS') and response.status_code < 400:
        from web.services.export import projection_status
        try:
            if projection_status()['pending']:
                response.headers['X-CSV-Sync-Pending'] = '1'
        except sqlite3.Error:
            pass
    return response


if config.CORS_ORIGINS:
    app.add_middleware(CORSMiddleware,allow_origins=list(config.CORS_ORIGINS),
                       allow_credentials=False,allow_methods=['GET','POST','PUT','DELETE'],
                       allow_headers=['Content-Type'])


@app.get('/api/health')
def health():
    from web.services.export import projection_status
    from web.services.analysis_contract import get_backend
    from web.services.analysis_tasks import get_task_manager
    from scheduler.engine import get_scheduler
    conn = get_connection()
    try:
        conn.execute('SELECT 1 FROM stocks LIMIT 1').fetchone()
        projection = projection_status()
    finally:
        conn.close()
    manager = get_task_manager()
    scheduler = get_scheduler()
    worker_alive = bool(manager._thread and manager._thread.is_alive())
    scheduler_running = bool(scheduler and scheduler.running)
    ready = worker_alive and (scheduler_running or not config.SCHEDULER_ENABLED)
    return JSONResponse(status_code=200 if ready else 503,content={
        'status':'degraded' if projection['pending'] else ('ok' if ready else 'starting'),
        'database':'ok','csv_projection':projection,
        'analysis':{**manager.progress(),'worker_alive':worker_alive,'engine':get_backend().name},
        'scheduler':{'enabled':config.SCHEDULER_ENABLED,'running':scheduler_running},
        'uptime_seconds':round(time.monotonic()-getattr(app.state,'started_at',time.monotonic()),1),
        'interrupted_on_start':getattr(app.state,'interrupted_tasks',0)})


# Jinja2 模板
_templates_dir = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(_templates_dir))
templates.env.globals["intent_research_enabled"] = config.INTENT_RESEARCH_ENABLED

# 静态文件
_static_dir = Path(__file__).parent / "static"
class CachedStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            response.headers['Cache-Control'] = 'public, max-age=86400'
        return response

templates.env.globals['style_version'] = hashlib.sha256((_static_dir/'css/tailwind.min.css').read_bytes()).hexdigest()[:12]
app.mount("/static", CachedStaticFiles(directory=str(_static_dir)), name="static")

# 注册 API 路由
app.include_router(scanner.router)
app.include_router(shadow_scans.router)
app.include_router(tags.router)
app.include_router(stocks.router)
app.include_router(gt_workbench.router)
app.include_router(gt_rule_versions.router)
app.include_router(release_reviews.router)
app.include_router(holding_research.router)
app.include_router(plan_research.router)
app.include_router(intent_research.router)
app.include_router(labels.router)
app.include_router(gt_candidates.router)
app.include_router(gt_holdout.router)
app.include_router(gt_evaluation.router)
app.include_router(settings_routes.router)
app.include_router(scheduler_routes.router)
app.include_router(universe_routes.router)
app.include_router(monitor_routes.router)
app.include_router(trading_routes.router)
app.include_router(dashboard_routes.router)


# ─── HTML 页面路由 ───

@app.get("/v1", response_class=HTMLResponse)
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    from core.rating_engine.config import RELEASE_SHA

    return templates.TemplateResponse(
        request=request, name="scan_universe.html",
        context={"active_page": "universe", "v1_version": RELEASE_SHA[:12]},
    )

@app.get('/opportunities', response_class=HTMLResponse)
def opportunity_list(request: Request):
    return templates.TemplateResponse(request=request,name='opportunities.html',context={'active_page':'opportunities'})


@app.get("/stocks/{stock_id}", response_class=HTMLResponse)
def page_stock_detail(request: Request, stock_id: str, from_page: Optional[str] = None):
    with get_db() as conn:
        stock = conn.execute("SELECT * FROM stocks WHERE id=?", (stock_id,)).fetchone()
        from web.services.security_status import state as security_state
        security_status=security_state(conn,stock_id)
    if not stock:
        return HTMLResponse("<h1>股票不存在</h1>", status_code=404)
    active_page = "stocks" if stock["is_gt_sample"] else "universe" if stock["monitoring_state"] is not None else ("universe" if from_page == "universe" else "stocks")
    instrument_chart_sha = gt_rating_chart_sha = None
    if stock["is_gt_sample"]:
        from web.services.gt_rating import saved
        from web.services.gt_rule_versions import read_snapshot
        try:
            snapshot = read_snapshot(config.DB_PATH, stock_id)
            if saved(config.DB_PATH, stock_id, snapshot['sha256']):
                gt_rating_chart_sha = snapshot['sha256']
        except (LookupError, ValueError, KeyError, TypeError):
            pass
    if active_page == "universe" and not stock["is_gt_sample"] and stock["monitoring_state"] is not None:
        from web.services.analysis_chart import saved_instrument_chart_input
        try:
            bound = saved_instrument_chart_input(stock)
            if bound is not None:
                instrument_chart_sha = bound[0]['sha256']
        except (ValueError, KeyError, TypeError):
            # The saved chart remains accessible for legacy or incomplete results.
            pass
    return templates.TemplateResponse(request=request, name="stock_detail.html", context={
        "request": request, "active_page": active_page,
        "stock": dict(stock), "security_status": security_status,
        "instrument_chart_sha": instrument_chart_sha,
        "gt_rating_chart_sha": gt_rating_chart_sha,
        "gt_rule_versions_available": gt_rule_versions.installed(),
        "now": int(datetime.now().timestamp()),
    })


@app.get("/dashboard", response_class=HTMLResponse)
def page_dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="dashboard.html", context={
        "request": request, "active_page": "dashboard",
    })


@app.get("/universe", response_class=HTMLResponse)
def page_universe(request: Request):
    return templates.TemplateResponse(request=request, name="scan_universe.html", context={
        "request": request, "active_page": "universe",
    })


@app.get("/monitor", response_class=HTMLResponse)
def page_monitor(request: Request):
    return RedirectResponse(url="/universe", status_code=302)


@app.get("/trading", response_class=HTMLResponse)
def page_trading(request: Request):
    return templates.TemplateResponse(request=request, name="trading.html", context={
        "request": request, "active_page": "trading",
    })


@app.get("/scheduler", response_class=HTMLResponse)
def page_scheduler(request: Request):
    return templates.TemplateResponse(request=request, name="scheduler.html", context={
        "request": request, "active_page": "scheduler",
    })


@app.get("/settings", response_class=HTMLResponse)
def page_settings(request: Request):
    return templates.TemplateResponse(request=request, name="settings.html", context={
        "request": request, "active_page": "settings",
    })


@app.get('/annotations', response_class=HTMLResponse)
def annotations_page(request: Request):
    with get_db() as conn:
        library_count = conn.execute('SELECT COUNT(*) FROM stocks WHERE is_gt_sample = 1').fetchone()[0]
    gt_test_count = len(gt_holdout.store.membership())
    gt_all_count = library_count + gt_test_count
    return templates.TemplateResponse(request=request, name='stock_list.html', context={
        'active_page': 'stocks',
        'gt_test_count': gt_test_count,
        'gt_all_count': gt_all_count,
    })


@app.get('/scan', response_class=HTMLResponse)
def scan_page(request: Request):
    return templates.TemplateResponse(request=request,name='scan_status.html',context={'active_page':'scan'})


@app.get('/opportunities/{oid}', response_class=HTMLResponse)
def opportunity_page(request: Request,oid: str):
    with get_db() as conn:
        row=conn.execute('SELECT id FROM opportunities WHERE id=?',(oid,)).fetchone()
    if not row:return HTMLResponse('机会不存在',status_code=404)
    return templates.TemplateResponse(request=request,name='opportunity_detail.html',context={'active_page':'opportunities','oid':oid})


from web.routes import qualification
app.include_router(qualification.router)
