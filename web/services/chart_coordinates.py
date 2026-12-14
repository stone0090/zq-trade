"""Presentation-only price and bar coordinates bound to the rating and input."""
import hashlib
import json
import subprocess
import sys
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile


def path_for(root,snapshot,prediction,release,*,gt=False):
    payload=json.dumps([snapshot['sha256'],release,prediction],sort_keys=True,
                       ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    library='gt' if gt else 'instruments'
    return Path(root)/'rating-chart-coordinates'/library/(hashlib.sha256(payload).hexdigest()+'.json')


def read(root,snapshot,prediction,release,*,gt=False):
    try:
        result=json.loads(path_for(root,snapshot,prediction,release,gt=gt).read_bytes())
        if not isinstance(result, dict):
            return None
        if gt and ("marks" in result or "checksum" in result):
            from web.services.gt_rating_display import market_digest
            marks = result["marks"]
            checksum = result.pop("checksum")
            if (checksum != market_digest(result)
                    or checksum != _bound(snapshot, prediction, release, marks)["checksum"]
                    or not _eligible(snapshot, prediction, release)):
                return None
            _formal(marks, prediction)
            return sanitize(marks, prediction)
        if gt and prediction["grades"]["pt"] in ("S", "A", "B"):
            result.pop("pt", None)  # Legacy files do not establish provenance.
        return sanitize(result, prediction)
    except (OSError, ValueError, TypeError, LookupError, AttributeError, OverflowError, RecursionError):
        return None


def sanitize(marks,prediction):
    output={}
    for name,raw in marks.items():
        if name not in ('dl','dl_review','dl_window','dl_backup','pt','pt_candidate','ty','dn') or not isinstance(raw,(tuple,list)):
            continue
        width=4 if name in ('pt','pt_candidate') else 2
        if len(raw)!=width or any(type(i) is not int for i in raw[:2]):
            continue
        if not 0<=raw[0]<=raw[1]<=prediction['bar']:
            continue
        if name in ('pt','pt_candidate') and (prediction['grades']['pt'] not in ('S','A','B','C')
                           or any(type(x) not in (int,float) or not isfinite(x) for x in raw[2:])
                           or raw[2]>raw[3]):
            continue
        if name in ('dl','dl_review','dl_window','dl_backup'):
            grade = prediction['grades']['dl']
            count = raw[1] - raw[0] + 1
            if name == 'dl_review':
                if not ((grade == 'S' and count >= 90) or (grade == 'C' and count < 90)):
                    continue
            elif grade != 'S':
                continue
        if name=='dn' and prediction['grades']['dn'] not in ('S','A','B','C'):
            continue
        output[name]=list(raw)
    if 'pt' in output:
        output.pop('pt_candidate',None)
    if 'dl_review' in output:
        output.pop('dl',None)
        output.pop('dl_window',None)
        output.pop('dl_backup',None)
    elif 'dl' in output:
        output.pop('dl_window',None)
        output.pop('dl_backup',None)
    elif 'dl_window' in output:
        output.pop('dl_backup',None)
    return output


def write(root,snapshot,prediction,release,marks,*,gt=False):
    _atomic(path_for(root,snapshot,prediction,release,gt=gt), sanitize(marks,prediction))


def _atomic(path, payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf-8',delete=False) as f:
        temp=Path(f.name)
        try:
            json.dump(payload,f,ensure_ascii=False,allow_nan=False)
            f.flush()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def window(snapshot,rating,evidence):
    if not evidence:
        return None
    pred=rating['prediction']
    if ((evidence.get('input_sha'),evidence.get('entry_sha'),evidence.get('release'))
            != (snapshot['sha256'],pred['entry_sha'],rating['release'])):
        return None
    return from_windows(pred,evidence['windows'])


def from_windows(prediction,windows):
    selected=windows.get('selected_structure')
    kind='dl_window'
    if not selected:
        kind='dl_backup'
        selected=next((windows[f'balance_envelope_{width}'] for width in (32,64,96)
                       if windows.get(f'balance_envelope_{width}',{}).get('count',0)>=90),None)
    if selected and selected['count']==selected['end']-selected['start']+1:
        return sanitize({kind:[selected['start'],selected['end']]},prediction)
    return {}


def record_window(root,snapshot,rating,evidence):
    verified=window(snapshot,rating,evidence)
    if verified:
        pred,release=rating['prediction'],rating['release']
        previous=read(root,snapshot,pred,release) or {}
        updated=sanitize({**previous,**verified},pred)
        if updated!=previous:
            write(root,snapshot,pred,release,updated)


def merge(root,snapshot,prediction,release,marks,*,gt=False):
    stored=read(root,snapshot,prediction,release,gt=gt)
    if stored is None:
        # Preserve the render key of existing cached charts until there is new evidence.
        return marks
    combined = {**stored, **(marks or {})}
    if gt and "pt" in stored and prediction["grades"]["pt"] in ("S", "A", "B"):
        if (marks and "pt" in marks
                and sanitize({"pt": marks["pt"]}, prediction).get("pt") != stored["pt"]):
            combined.pop("pt")
            combined.pop("pt_candidate", None)
    output = sanitize(combined, prediction)
    if gt and marks:
        output.update({key: marks[key] for key in ("lk", "sf") if key in marks})
    return output


def gt_urls(stock_id,snapshot,rating,root):
    from web.services.gt_chart import GT_CHART_MAX_BARS, GT_CHART_WINDOW_REVISION, annotated_chart_key
    from web.services.gt_rating_display import dn_evidence

    base=f"/api/stocks/{stock_id}/rating/chart?input_sha={snapshot['sha256']}"
    bare = base+'&view=blind'
    if len(snapshot['dataset']['bars']) > GT_CHART_MAX_BARS:
        bare += '&rev=' + GT_CHART_WINDOW_REVISION
    if not rating:
        return bare,''
    prediction,release=rating['prediction'],rating['release']
    coordinates=read(root,snapshot,prediction,release,gt=True)
    if coordinates is None:
        return bare,base
    if rating.get('dn_reason'):
        coordinates['dn'],_=dn_evidence(prediction,rating.get('ty_observation'),rating['dn_reason'])
    revision=annotated_chart_key(snapshot,prediction,release,marks=sanitize(coordinates,prediction),
                                 sf_observation=rating.get('sf_observation'),ty_observation=rating.get('ty_observation'))
    return bare,base+'&basis=false&rev='+revision


def _eligible(snapshot, prediction, release):
    from core.rating_engine.config import RELEASE_SHA
    from web.services.gt_rating_display import DIMS, PASSING, entry, market_digest

    dataset, grades = snapshot['dataset'], prediction['grades']
    if (release != RELEASE_SHA or dataset['period'] != '1h'
            or market_digest(dataset) != snapshot['sha256'] or set(grades) != set(DIMS)
            or grades['dl'] != 'S' or grades['pt'] not in PASSING):
        return False
    entry(dataset, prediction)
    return True


def _bound(snapshot, prediction, release, marks):
    from web.services.gt_rating_display import market_digest

    payload = dict(input_sha=snapshot['sha256'], release=release, prediction=prediction, marks=marks)
    return dict(payload, checksum=market_digest(payload))


def _formal(marks, prediction):
    pt = sanitize(marks, prediction).get('pt')
    if not pt or pt[2] <= 0 or 'pt_candidate' in marks:
        raise ValueError('缺少可信正式平台价带')
    return pt


def _retained(dataset, prediction):
    program = Path(__file__).resolve().with_name('chart_coordinates_worker.py')
    response = subprocess.run([sys.executable, '-I', '-B', str(program)], text=True,
                              input=json.dumps(dict(dataset=dataset, prediction=prediction), allow_nan=False),
                              capture_output=True, check=True, timeout=120)
    return json.loads(response.stdout)


def prepare_gt(root, snapshot, rating):
    """Verify passing PT outside the write transaction, then publish chart coordinates."""
    from web.services.gt_rating_basis import _SPECIAL_BASIS_SPECS, saved
    from web.services.gt_rating_display import market_digest

    try:
        pred, release = rating['prediction'], rating['release']
        if (not _eligible(snapshot, pred, release) or rating['record'] != pred['entry_sha']
                or rating.get('input_sha', snapshot['sha256']) != snapshot['sha256']
                or rating['grades'] != {k + '_grade': v for k, v in pred['grades'].items()}):
            return None
        expected = dict(input_sha=snapshot['sha256'], release=release, prediction=pred)
        prior = read(root, snapshot, pred, release, gt=True) or {}
        # Only the bound format can supply passing PT on read. Never promote
        # other overlays from a legacy file into a newly checksummed record.
        if 'pt' not in prior:
            prior = {}
        special = any(rating.get(spec[0]) for spec in _SPECIAL_BASIS_SPECS)
        basis = saved(root, snapshot, rating)
        if basis is None and not special:
            basis = {'marks': {}}
        if (not isinstance(basis.get('marks'), dict)
                or any(k in basis and market_digest(basis[k]) != market_digest(v)
                       for k, v in expected.items())
                or ('receipt' in basis and market_digest(basis['receipt']) != market_digest(expected))):
            return None
        marks = basis['marks']
        if 'pt_candidate' in marks:
            return None
        claimed = _formal(marks, pred) if 'pt' in marks else None
        pt = prior.get('pt')
        if pt is None:
            if special and claimed:
                pt = claimed
            elif pred['grades']['pt'] in ('A', 'B'):
                result = _retained(snapshot['dataset'], pred)
                if market_digest(result['receipt']) != market_digest(expected):
                    return None
                pt = _formal(result['marks'], pred)
            else:
                return None
        if claimed and claimed != pt:
            return None
        verified = sanitize(marks, pred) if special else {}
        merged = sanitize({**prior, **verified, 'pt': pt}, pred)
        if merged != prior:
            _atomic(path_for(root, snapshot, pred, release, gt=True), _bound(snapshot, pred, release, merged))
        return merged
    except (OSError, ValueError, TypeError, LookupError, AttributeError,
            ArithmeticError, RuntimeError, subprocess.SubprocessError):
        return None
