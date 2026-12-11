"""Offline full saved OHLCV audit; no provider, model, teacher GT or time qualification."""
import pathlib,json,csv,hashlib
from .contract import freeze_input,evaluate

def audit_full_csv(manifest_path):
    manifest=json.loads(pathlib.Path(manifest_path).read_text());item=manifest['conversions'][0];p=pathlib.Path(item['original_path']);raw=p.read_bytes();actual=hashlib.sha256(raw).hexdigest()
    if actual!=item['original_sha256']:raise ValueError('source_manifest_hash_mismatch')
    table=list(csv.reader(raw.decode('utf-8-sig').splitlines()));assert table[0][1:]==['Open','High','Low','Close','Volume']
    bars=[dict(bar_id=f'b{i}',source_time=z[0],**dict(zip(('open','high','low','close','volume'),map(float,z[1:])))) for i,z in enumerate(table[1:])]
    frozen=freeze_input(request_id='offline-binding-audit',task_id='offline-engineering-only',source=str(p),source_sha256=actual,bars=bars,image_sha256='unknown',cutoff=bars[-1]['source_time'],timezone='unknown',mode='standard',direction='long',stage='daily_pool',branch='ordinary',rule_version='m29-engineering-only')
    answer={k:frozen[k] for k in ('request_id','task_id','input_sha256','image_sha256','decision_cutoff','timezone','mode','direction','evaluation_stage','branch','rule_version')}
    answer.update(evidence={k:dict(status='unknown',reason='No model judgement or teacher qualification supplied',bar_ids=[]) for k in ('DL','PT','LK','SF','TY','DN')},segments=dict(structure=['b0',bars[-1]['bar_id']],squeeze=None,momentum_observation=None,momentum_confirmation=[]),grades={k:None for k in ('DL','PT','LK','SF','TY','DN')})
    result=evaluate(frozen,answer)
    assert result['decision']=='UNKNOWN' and len(bars)==item['rows']
    return dict(source_manifest=str(manifest_path),source_csv=str(p),source_sha256=actual,source_hash_matches_manifest=True,full_rows=len(bars),numbering_first=bars[0]['bar_id'],numbering_last=bars[-1]['bar_id'],cutoff_source_label=bars[-1]['source_time'],market_cutoff_verified=False,timezone_verified=False,image_provided=False,source_teacher_GT_qualification=False,input=frozen,engineering_unknown_answer=answer,result=result,scope='Complete saved real OHLCV verifies packaging/order/hash only; no model generation or real trade GT')
