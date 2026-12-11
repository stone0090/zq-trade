"""Explicit supported scan scope, snapshotted at queue submission."""
import json
from datetime import datetime
from .scan_joint_m29.contract import sha
from core.decision import STANDARD_ANALYSIS_VERSION

PROFILE = 'standard-long-ordinary-v1'
# This names the existing standard worker and bullish SF scorer, not an
# inference that a chart is bullish. Other directions/modes remain unsupported.
SUPPORT = {'profile': PROFILE, 'mode': 'standard', 'direction': 'long',
           'branch': 'ordinary', 'implementation': 'standard_worker_bullish_sf_v1',
           'rule_version': STANDARD_ANALYSIS_VERSION}
NORMAL_SUPPORT={'profile':'standard-auto-ordinary-v1','mode':'standard','direction':'auto',
                'branch':'ordinary','implementation':'observed_DN_rule_worker',
                'rule_version':STANDARD_ANALYSIS_VERSION}


def migrate(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS scan_task_contexts('
                 'task_id TEXT PRIMARY KEY,context_json TEXT NOT NULL)')
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='settings'").fetchone():return
    conn.execute("INSERT OR IGNORE INTO settings(key,value,updated_at) VALUES(?,?,?)",
                 ('scan_strategy_profile', PROFILE, datetime.now().isoformat()))


def snapshot(conn, task_id, run_id):
    row = conn.execute("SELECT value,updated_at FROM settings WHERE key='scan_strategy_profile'").fetchone()
    layer = conn.execute('SELECT layer FROM scan_run_layers WHERE run_id=?', (run_id,)).fetchone()
    if not layer or layer[0] not in ('daily', 'focus','attention'):
        raise ValueError('缺少明确两层扫描范围')
    normal=layer[0]=='attention'
    if not normal and (not row or row[0] != PROFILE):
        raise ValueError('研究扫描策略范围未配置或尚未支持')
    context = {**(NORMAL_SUPPORT if normal else SUPPORT), 'task_id': task_id, 'scan_run_id': run_id,
               'evaluation_stage': 'daily_pool' if layer[0] == 'daily' else 'entry_review',
               'selection_source': 'normal attention rule policy' if normal else 'persisted settings.scan_strategy_profile',
               'setting_updated_at': row[1] if row else None,
               'profile_origin': 'explicit built-in supported-scope migration; not chart inference'}
    context['context_sha256'] = sha(context)
    conn.execute('INSERT INTO scan_task_contexts VALUES(?,?)',
                 (task_id, json.dumps(context, ensure_ascii=False)))
    return context


def load(conn, task_id):
    row = conn.execute('SELECT context_json FROM scan_task_contexts WHERE task_id=?', (task_id,)).fetchone()
    if not row:
        raise ValueError('任务缺少已冻结策略范围，请重新提交扫描')
    context = json.loads(row[0])
    if context.get('context_sha256') != sha({k:v for k,v in context.items() if k != 'context_sha256'}):
        raise ValueError('任务范围 SHA 不一致')
    layer=conn.execute('SELECT layer FROM scan_run_layers WHERE run_id=?',(context.get('scan_run_id'),)).fetchone()
    expected=NORMAL_SUPPORT if layer and layer[0]=='attention' else SUPPORT
    if any(context.get(k) != v for k,v in expected.items()) or context.get('task_id') != task_id:
        raise ValueError('任务策略范围未实现或绑定不一致')
    return context


def describe(conn):
    row=conn.execute("SELECT value,updated_at FROM settings WHERE key='scan_strategy_profile'").fetchone()
    return {'configured_profile':row[0] if row else None,'configured_at':row[1] if row else None,
            'supported':NORMAL_SUPPORT,'research_supported':SUPPORT,'configuration_supported':True,
            'pending':['short','intent:key_level_breakout','intent:key_level_pullback_breakout',
                       'intent:key_level_pullback_reaction','intent:poc_reliance_breakout',
                       'intent:poc_direct_breakout','general_DL_experience','stock_long_low_POC'],
            'quality_verified':False,'notification_eligible':False,
            'meaning':'evaluation scope selection, not a detected market direction'}
