"""Presentation-only price and bar coordinates bound to the rating and input."""
import hashlib
import json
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
    except (OSError,ValueError):
        return None
    return sanitize(result,prediction) if isinstance(result,dict) else None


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
    path=path_for(root,snapshot,prediction,release,gt=gt)
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf-8',delete=False) as f:
        temp=Path(f.name)
        try:
            json.dump(sanitize(marks,prediction),f,ensure_ascii=False,allow_nan=False)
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
    return sanitize({**stored,**(marks or {})},prediction)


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


def prepare_gt(root,snapshot,rating):
    import logging
    import subprocess
    import sys
    from web.services.gt_rating_basis import saved as legacy_basis

    pred,release=rating['prediction'],rating['release']
    if read(root,snapshot,pred,release,gt=True) is not None:
        return
    prior=(legacy_basis(root,snapshot,rating) or {}).get('marks',{})
    if pred['grades']['dl']!='S':
        write(root,snapshot,pred,release,prior,gt=True)
        return
    need=[]
    if 'dl' not in prior:
        need.append('dl_window')
    if pred['grades']['pt'] in ('S','A','B','C') and 'pt' not in prior:
        need.append('pt')
    if need:
        try:
            program=Path(__file__).with_name('chart_coordinates_worker.py')
            response=subprocess.run([sys.executable,'-I','-B',str(program)],text=True,
                       input=json.dumps({'snapshot':snapshot,'rating':rating,'need':need},allow_nan=False),
                       capture_output=True,check=True,timeout=120)
            prior={**json.loads(response.stdout),**prior}
        except (OSError,ValueError,subprocess.SubprocessError):
            logging.getLogger(__name__).exception('GT 标注坐标暂未能核验')
            return
    write(root,snapshot,pred,release,prior,gt=True)
