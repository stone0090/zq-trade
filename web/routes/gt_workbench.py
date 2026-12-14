"""Read-only GT comparison and preview."""
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from web import config
from web.services.gt_workbench import build_workbench

router = APIRouter()


def _render(request, mode, sample, q, market, release):
    from web.app import templates

    page = build_workbench(config.DB_PATH, mode=mode, sample=sample, q=q,
                           market=market, release=release)
    active = 'v2' if mode == 'v2' else 'compare'

    def link(target=mode, **changes):
        params = {key: page[key] for key in ('sample', 'q', 'market', 'release')}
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
            market: str = '', release: str = ''):
    return _render(request, 'self' if mode == 'self' else 'compare', sample, q, market, release)


@router.get('/v2', response_class=HTMLResponse)
def preview(request: Request, sample: str = '', q: str = '', market: str = '', release: str = ''):
    return _render(request, 'v2', sample, q, market, release)
