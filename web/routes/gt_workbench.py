"""Read-only GT comparison and preview."""
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from web import config
from web.services.gt_workbench import build_workbench

router = APIRouter()


def _render(request, mode, sample, q, market, release, ai_version):
    from web.app import templates

    page = build_workbench(config.DB_PATH, mode=mode, sample=sample, q=q,
                           market=market, release=release, ai_version=ai_version)
    active = 'v2' if mode == 'v2' else 'compare'

    def link(target=mode, **changes):
        params = {key: page[key] for key in ('sample', 'q', 'market', 'release', 'ai_version')}
        params.update(changes)
        if target == 'self':
            params['mode'] = 'self'
        path = '/v2' if target == 'v2' else '/compare'
        query = urlencode({k: v for k, v in params.items() if v})
        return path + ('?' + query if query else '')

    return templates.TemplateResponse(
        request=request, name='gt_workbench.html',
        context=dict(w=page, active_page=active, readonly_workbench=True,
                     link=link, v2_url=link('v2'), compare_url=link('compare')))


@router.get('/compare', response_class=HTMLResponse)
def compare(request: Request, mode: str = '', sample: str = '', q: str = '',
            market: str = '', release: str = '', ai_version: str = ''):
    return _render(request, 'self' if mode == 'self' else 'compare', sample, q, market, release, ai_version)


@router.get('/v2', response_class=HTMLResponse)
def preview(request: Request, sample: str = '', q: str = '', market: str = '', release: str = '', ai_version: str = ''):
    return _render(request, 'v2', sample, q, market, release, ai_version)


@router.get('/api/gt/compare/ai')
def compare_ai(request: Request, sample: str = Query(..., min_length=1),
               ai_version: str = Query(..., min_length=1),
               release: str | None = Query(None, pattern='^[0-9a-f]{64}$')):
    params = request.query_params
    if (not sample.strip() or not ai_version.strip()
            or any(k not in ('sample', 'ai_version', 'release') or len(params.getlist(k)) != 1
                   for k in params)):
        raise HTTPException(422, '样本和 AI 版本必填，参数不可重复或超出范围')
    page = build_workbench(config.DB_PATH, sample=sample, ai_version=ai_version, release=release or '')
    if not page['selected']:
        raise HTTPException(404, '未找到样本')
    return dict(sample=sample, ai_version=ai_version, input_sha=(page['snapshot'] or {}).get('sha256'),
                cutoff=page['selected']['kline_end_time'], release=page['release'],
                legacy=page['legacy'], v1=page['v1'], v2=page['v2'])
