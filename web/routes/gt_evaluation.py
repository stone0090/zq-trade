"""Read-only GT evaluation page and API."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from web.database import get_db
from web.services.gt_evaluation import evaluate_gt
from web.services.gt_rating import RELEASE_SHA

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / 'templates'))


@router.get('/annotations/evaluation', response_class=HTMLResponse)
def evaluation_page(request: Request, scope: str = 'library', pair: str = 'system_vs_human', market: str = ''):
    return templates.TemplateResponse(request=request, name='gt_evaluation.html', context=dict(
        active_page='stocks', release_short=RELEASE_SHA[:12], initial_scope=scope,
        initial_pair=pair, initial_market=market,
    ))


@router.get('/api/gt/evaluation')
def evaluation(scope: str = Query('library'), market: str = Query(''),
               pair: str = Query('system_vs_human'), dim: str = Query(''),
               only_diff: bool = Query(True), only_complete_human: bool = Query(False),
               search: str = Query('')):
    try:
        with get_db() as conn:
            return evaluate_gt(conn, scope=scope, market=market, pair=pair, dim=dim,
                               only_diff=only_diff, only_complete_human=only_complete_human, search=search)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
