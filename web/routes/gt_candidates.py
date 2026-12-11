"""Read-only review pages for imported local teaching candidates."""
import hashlib
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from web.services import gt_candidates as service

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / 'templates'))
templates.env.globals['style_version'] = hashlib.sha256((Path(__file__).resolve().parents[1] / 'static/css/tailwind.min.css').read_bytes()).hexdigest()[:12]


def checked(fn, *args):
    try:
        return fn(*args)
    except service.CalibrationError as error:
        raise HTTPException(409, '校核资料验证失败：' + str(error))
    except (ValueError, KeyError, OSError, TypeError) as error:
        raise HTTPException(404, str(error))


@router.get('/api/gt-candidates')
def listing():
    packages = checked(service.listing)
    return {'packages': packages, 'formal_GT_approved_count': 0,
            'blind_ready_count': 0, 'ohlc_redrawn': any(p['ohlc_redrawn'] for p in packages)}


@router.get('/api/gt-candidates/{ident}')
def detail(ident: str, scope: Literal['all', 'cn-us'] = 'all'):
    return service.scoped_view(checked(service.detail, ident), scope)


@router.get('/api/gt-candidates/{ident}/cases/{case_id}/assets/{kind}')
def asset(ident: str, case_id: str, kind: str):
    path = checked(service.asset, ident, case_id, kind)
    return FileResponse(path, media_type='image/png' if kind == 'frame' else 'audio/mp4', headers={'X-Content-Type-Options': 'nosniff'})


@router.get('/api/gt-candidates/{ident}/calibration/{runid}/cases/{caseid}/charts/{kind}')
def calibration_chart(ident: str, runid: str, caseid: str, kind: str):
    path = checked(service.calibration_asset, ident, runid, caseid, kind)
    return FileResponse(path, media_type='image/png', headers={'X-Content-Type-Options': 'nosniff'})


@router.get('/annotations/candidates', response_class=HTMLResponse)
def page(request: Request, scope: Literal['all', 'cn-us'] = 'all'):
    return templates.TemplateResponse(request=request, name='gt_candidates.html', context={'active_page': 'stocks', 'packages': checked(service.listing), 'detail': None, 'scope': scope})


@router.get('/annotations/candidates/{ident}', response_class=HTMLResponse)
def package_page(request: Request, ident: str, scope: Literal['all', 'cn-us'] = 'all'):
    result = service.scoped_view(checked(service.detail, ident), scope)
    evaluations = {r['case_id']: r for r in (result.get('evaluation') or {}).get('cases', [])}
    calibrations = {r['case_id']: r for r in result['visible_calibration_cases']}
    return templates.TemplateResponse(request=request, name='gt_candidates.html', context={'active_page': 'stocks', 'packages': [], 'detail': result, 'evaluations': evaluations, 'calibrations': calibrations, 'scope': scope})
