"""Manual replay of installed rule versions on an existing frozen GT snapshot."""

from concurrent.futures import ThreadPoolExecutor
import json
from subprocess import SubprocessError, TimeoutExpired
from threading import Lock
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from web import config
from web.services import gt_rule_versions as service

router = APIRouter()
templates = Jinja2Templates(directory=str(config.ROOT_DIR / 'web' / 'templates'))
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='gt-replay')
active = {}
queue_lock = Lock()


def installed():
    root = config.GT_RULE_REPLAY_ROOT
    return all((root / path).is_file() for path in (
        'scripts/version_score.py', 'web/services/version_scan.py', 'scan_engine_v1/manifest.json',
    ))


def output_dir():
    return config.DATA_DIR / 'gt_rule_replays'


def current_snapshot(stock_id):
    if not installed():
        raise HTTPException(404, '规则版本回放未安装')
    try:
        return service.read_snapshot(config.DB_PATH, str(stock_id))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get('/api/stocks/{stock_id}/rating')
def current_gt_rating(stock_id: UUID):
    from web.services.gt_rating import saved
    snapshot = rating_snapshot(stock_id)
    key = (str(stock_id), snapshot['sha256'], 'current')
    with queue_lock:
        future = active.get(key)
        busy = future is not None and not future.done()
        error = str(future.exception()) if future and future.done() and future.exception() else None
    current = saved(config.DB_PATH, key[0], key[1])
    if current:
        from web.services.gt_rating_display import describe, entry_context
        try:
            current['entry_context'] = entry_context(snapshot, current['prediction'])
            reasons = describe(snapshot['dataset'], current['prediction'], current.get('sf_observation'),
                               current.get('ty_observation'), current.get('ty_reason'), current.get('dn_reason'))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        for dim, reason in reasons.items():
            current['score_card'][dim+'_result']['reasoning'] = reason
        current['score_card']['rating_evidence_note'] = '上表为已保存评级的入口与资格。展开可用同一冻结行情核对实际判据。'
    return {'busy': busy, 'error': error, 'input_sha': key[1], 'current': current}


def bound_rating(stock_id, input_sha):
    from web.services.gt_rating import saved
    snapshot = rating_snapshot(stock_id)
    if snapshot['sha256'] != input_sha:
        raise HTTPException(409, '冻结行情已更新，请刷新')
    rated = saved(config.DB_PATH, str(stock_id), input_sha)
    if not rated:
        raise HTTPException(404, '本次冻结行情暂无系统评级')
    return snapshot, rated


@router.get('/api/stocks/{stock_id}/rating/chart')
def current_gt_rating_chart(stock_id: UUID, input_sha: str, basis: bool = True,
                            view: Literal['rating', 'blind'] = 'rating'):
    from web.services.gt_chart import annotated_chart
    from web.services.gt_rating_basis import replay
    snapshot, rated = bound_rating(stock_id, input_sha)
    details = None
    if basis and view == 'rating':
        try:
            details = replay(config.CHARTS_DIR, snapshot, rated)
        except (OSError, SubprocessError, ValueError):
            # The verified evaluation bar is still available when internal evidence cannot be read.
            pass
    marks = (details or {}).get('marks', {}).copy()
    try:
        if view == 'rating' and rated.get('dn_reason'):
            from web.services.gt_rating_display import dn_evidence
            marks['dn'], _ = dn_evidence(rated['prediction'], rated.get('ty_observation'), rated['dn_reason'])
        path = annotated_chart(snapshot, rated['prediction'], rated['release'], config.CHARTS_DIR,
                               marks=marks if view == 'rating' else None,
                               show_annotations=view == 'rating', sf_observation=rated.get('sf_observation'),
                               ty_observation=rated.get('ty_observation'))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return FileResponse(path, media_type='image/png')


@router.get('/api/stocks/{stock_id}/rating/basis')
def current_gt_rating_basis(stock_id: UUID, input_sha: str):
    from web.services.gt_rating_basis import replay
    snapshot, rated = bound_rating(stock_id, input_sha)
    try:
        return replay(config.CHARTS_DIR, snapshot, rated)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (OSError, SubprocessError) as exc:
        raise HTTPException(503, '系统判据暂不可用，请稍后重试') from exc


def rating_snapshot(stock_id):
    try:
        return service.read_snapshot(config.DB_PATH, str(stock_id))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post('/api/stocks/{stock_id}/rating', status_code=202)
def queue_current_gt_rating(stock_id: UUID):
    from web.services.gt_rating import rate
    snapshot = rating_snapshot(stock_id)
    key = (str(stock_id), snapshot['sha256'], 'current')
    with queue_lock:
        future = active.get(key)
        if future is None or future.done():
            active[key] = executor.submit(rate, config.DB_PATH, *key[:2])
    return {'input_sha': key[1]}


@router.get('/api/stocks/{stock_id}/rule-versions')
def get_gt_rule_results(stock_id: UUID):
    snapshot = current_snapshot(stock_id)
    key = (str(stock_id), snapshot['sha256'])
    with queue_lock:
        future = active.get(key)
        busy = future is not None and not future.done()
        error = '版本回放未能完成' if future is not None and future.done() and future.exception() else None
    return {
        'busy': busy, 'error': error, 'input_sha': key[1],
        'legacy_us_inferred': (snapshot.get('historical_source') or {}).get('time_label_verification')
        == 'us_legacy_start_inferred_from_session',
        'versions': service.latest_results(output_dir(), *key),
    }


@router.post('/api/stocks/{stock_id}/rule-versions', status_code=202)
def queue_gt_rule_results(stock_id: UUID):
    snapshot = current_snapshot(stock_id)
    key = (str(stock_id), snapshot['sha256'])
    with queue_lock:
        future = active.get(key)
        if future is None or future.done():
            active[key] = executor.submit(service.replay_all, config.DB_PATH,
                                          config.GT_RULE_REPLAY_ROOT, output_dir(), *key)
    return {'input_sha': key[1]}


@router.get('/api/stocks/{stock_id}/rule-versions/{version}/{record_id}/chart')
def get_gt_rule_chart(stock_id: UUID, version: Literal['V1', 'V2', 'V3'], record_id: UUID):
    from web.services.gt_chart import frozen_chart

    snapshot = current_snapshot(stock_id)
    folder = output_dir() / str(stock_id) / snapshot['sha256'] / version
    path = folder / (record_id.hex + '.json')
    if not path.is_file():
        raise HTTPException(404, '没有对应版本图表')
    record = json.loads(path.read_bytes())
    if record['input']['sha256'] != snapshot['sha256'] or record['version'] != version:
        raise HTTPException(409, '回放记录与当前冻结行情不一致')
    chart = frozen_chart(snapshot, config.CHARTS_DIR)
    return FileResponse(chart, media_type='image/png')


@router.get('/stocks/{stock_id}/rule-versions', response_class=HTMLResponse)
def page_gt_rule_versions(request: Request, stock_id: UUID):
    if not installed():
        raise HTTPException(404, '规则版本回放未安装')
    key = str(stock_id)
    try:
        evidence = service.read_snapshot(config.DB_PATH, key)
        history = service.history(output_dir(), key, evidence['sha256'])
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(409, str(exc)) from exc
    return templates.TemplateResponse(request=request, name='gt_rule_versions.html', context={
        'active_page': 'stocks', 'stock_id': key, 'dataset': evidence['dataset'],
        'input_sha': evidence['sha256'], 'history': history,
    })


@router.post('/stocks/{stock_id}/rule-versions')
def submit_gt_rule_version(
    stock_id: UUID,
    version: Literal['V1', 'V2', 'V3'] = Form(...),
    input_sha: str = Form(..., min_length=64, max_length=64),
):
    if not installed():
        raise HTTPException(404, '规则版本回放未安装')
    try:
        service.replay(config.DB_PATH, config.GT_RULE_REPLAY_ROOT, output_dir(),
                       str(stock_id), version, expected_sha=input_sha)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except TimeoutExpired as exc:
        raise HTTPException(504, '规则回放超时') from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(409, str(exc)) from exc
    except (OSError, SubprocessError) as exc:
        raise HTTPException(503, '规则回放暂不可用') from exc
    return RedirectResponse(f'/stocks/{stock_id}/rule-versions', status_code=303)
