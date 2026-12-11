"""Offline, versioned CN/US chart replay; never writes human labels or production stocks.

Input CSVs must use exchange-local bar END timestamps. Teacher material is copied
to the report only and is never supplied to the rule engine. Exploratory and
intrabar diagnostic snapshots are not scored as formal teacher-GT agreement.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import numpy as np
from core.analyzer.scorer import run_full_analysis, validate_analysis_direction
from core.data.fetcher import validate_hourly_data
from core.serializer import scorecard_to_dict, extract_grades
from core.types import ScoreCard


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_hashes():
    paths = ['core/analyzer/' + p for p in
             ('scorer.py', 'structure.py', 'platform.py', 'contour.py', 'release.py', 'squeeze.py', 'momentum.py')]
    paths += ['core/types.py', 'core/decision.py', 'core/serializer.py', 'core/data/fetcher.py',
              'core/report/chart.py', 'web/services/analysis.py',
              'web/services/vision_backend.py',
              'web/services/gt_context.py', 'web/services/gt_replay.py',
              'web/services/gt_inputs.py', 'web/services/gt_cutoff_revisions.py',
              'scripts/replay_gt_calibration.py']
    return {p: sha(ROOT / p) for p in paths}


def load_input(row):
    ref = row['data']
    path = Path(ref['path'])
    if not path.is_absolute() or sha(path) != ref['sha256']:
        raise ValueError('行情CSV路径或SHA不一致')
    if ref.get('time_label') != 'end':
        raise ValueError('必须先将开盘时间标签转换成明确的收盘时间标签')
    if row['market'] not in ('cn', 'us') or ref.get('period') not in ('1h', '15m'):
        raise ValueError('本轮仅支持A股、美股及明确小时/15分钟数据')
    kind = row.get('kind', 'entry')
    if kind not in ('entry', 'holding'):
        raise ValueError('未知案例用途不能绕过开仓周期资格')
    if kind == 'holding' and ref['period'] != '15m':
        raise ValueError('小时内持仓先后次序须用15分钟证据，不能以小时高低价代替')
    expected_zone = 'Asia/Shanghai' if row['market'] == 'cn' else 'America/New_York'
    if ref.get('timezone') != expected_zone:
        raise ValueError('行情时区与市场不符')
    frame = pd.read_csv(path, index_col=0, parse_dates=True)
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.tz is not None:
        raise ValueError('CSV须为已声明时区的交易所本地时间')
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError('行情时间必须唯一且递增')
    original_index = frame.index.copy()
    frame = validate_hourly_data(frame)
    if not frame.index.equals(original_index) or not np.isfinite(frame.to_numpy(dtype=float)).all():
        raise ValueError('原行情有缺失或非有限数值，不能清洗掉K线后冒充相同冻结输入')
    cutoff = pd.Timestamp(row['cutoff'])
    if cutoff.tzinfo is None:
        raise ValueError('校核截止须含时区')
    cutoff_local = cutoff.tz_convert(expected_zone).tz_localize(None)
    bars = row.get('bars', 300)
    if type(bars) is not int or bars <= 0:
        raise ValueError('K线根数须为正整数')
    frame = frame.loc[frame.index <= cutoff_local].tail(bars)
    if frame.empty or frame.index[-1] != cutoff_local:
        raise ValueError('冻结行情没有所指定的实际收盘K线')
    if row.get('kind', 'entry') == 'entry' and ref['period'] != '1h':
        raise ValueError('当前六维引擎仅按小时校核，不将15分钟混入开仓样本')
    return frame


def _reviewed_action(review, label):
    """Use a reviewed actual scenario, never keywords in a conditional verdict."""
    canonical = {'不做':'no_entry', '可做':'allow_entry'}.get(label['verdict'])
    facts = review.get('source_time_facts') or {}
    if facts.get('expected_action') is not None:
        actual_rejections = {'actual_rejected_long_breakout', 'actual_not_triggered_long_plan'}
        if (facts.get('expected_action') != 'no_entry'
                or facts.get('scenario') not in actual_rejections
                or facts.get('scenario') != review.get('scenario')
                or not facts.get('cutoff')
                or pd.Timestamp(facts['cutoff']) != pd.Timestamp(review['teacher_decision_time'])):
            raise ValueError('结构化动作尚未绑定同一所评收线与实际否决场景')
        from web.services.gt_context import _checked_file
        action = review.get('teacher_action_review') or {}
        expected = {'schema':'gt-observed-teacher-action-v1',
                    'action':'no_entry', 'scope':'observed_at_bound_closed_bar',
                    'cutoff':facts['cutoff'], 'scenario':facts['scenario'],
                    'verdict_text':label['verdict']}
        if any(action.get(k) != value for k,value in expected.items()):
            raise ValueError('结构化动作未绑定当前原判断原文，需重新核对来源')
        if action.get('case_id') not in {b['case_id'] for b in review['source_bindings']}:
            raise ValueError('结构化动作与老师原案例不符')
        audit = json.loads(_checked_file(review['source_audit']).read_text())
        if (audit.get('teacher_action_review') != action
                or audit.get('stock_id') != review['stock_id']
                or audit.get('symbol') != review['symbol']):
            raise ValueError('结构化动作与实际来源审计不符')
        if not audit.get('evidence'):
            raise ValueError('结构化动作审计缺少原始证据')
        for evidence in audit['evidence']:
            _checked_file(evidence)
        if canonical not in (None, 'no_entry'):
            raise ValueError('当前原判断与结构化实际场景冲突，不能自动覆盖')
        return 'no_entry', {'source':'reviewed_source_time_facts',
            'scope':'observed_at_bound_closed_bar', 'scenario':facts['scenario'],
            'cutoff':facts['cutoff'], 'hypothetical_permission_not_observed':True,
            'verdict_text_unchanged':True, 'text_keyword_inference':False,
            'action_source_audit':review['source_audit']}
    if canonical is None:
        raise ValueError('原老师动作支持尚未确定')
    return canonical, {'source':'pinned_canonical_verdict', 'verdict_text_unchanged':True,
                       'text_keyword_inference':False}


def comparison_context(row, frame, db_path=None):
    """A manifest assertion is not proof of a teacher's historical input.

    Qualified output is still a source-bound diagnostic, never formal accuracy.
    The engine never receives labels or source answers from this lookup.
    """
    blocked = {'source_context_verified':False, 'formal_teacher_agreement_allowed':False}
    if row.get('comparison_eligibility') != 'closed_bar_target':
        return {**blocked, 'reason':'探索或盘中诊断，不作老师同输入比较'}
    binding = row.get('gt_context_binding')
    if not isinstance(binding, dict) or not all(binding.get(k) for k in
            ('stock_id', 'case_id', 'review_sha256', 'label_sha256', 'input_sha256')):
        return {**blocked, 'reason':'未绑定已核准GT身份、来源修订与冻结输入'}
    if frame is None:
        return {**blocked, 'reason':'未提供本次实际使用的行情，不能核验同一输入'}
    from web.database import get_connection
    from web.services.gt_context import checked_context, digest
    from web.services.gt_replay import frozen_frame
    conn = get_connection(db_path)
    try:
        stock_row = conn.execute('SELECT * FROM stocks WHERE id=? AND is_gt_sample=1',
                                 (binding['stock_id'],)).fetchone()
        label = conn.execute('SELECT * FROM labels WHERE stock_id=?',
                             (binding['stock_id'],)).fetchone()
    finally:
        conn.close()
    if not stock_row or not label:
        return {**blocked, 'reason':'绑定GT或原判断不存在'}
    stock = dict(stock_row)
    try:
        review = checked_context(stock, db_path)
        if review.get('origin') != 'weekly_teacher' or digest(review) != binding['review_sha256']:
            raise ValueError('来源修订已变化或不是老师案例')
        if digest(dict(label)) != binding['label_sha256']:
            raise ValueError('原判断标注已变化，不能用旧清单比较')
        if binding['case_id'] not in {b['case_id'] for b in review['source_bindings']}:
            raise ValueError('案例与原老师来源绑定不符')
        if (row['symbol'], row['market'], row.get('direction'), row.get('entry_mode')) != (
                stock['symbol'], stock['market'], review['direction'], review['teacher_entry_mode']):
            raise ValueError('品种、市场、方向或入口模式与来源不符')
        if pd.Timestamp(row['cutoff']) != pd.Timestamp(review['teacher_decision_time']):
            raise ValueError('校准截止与老师所评历史截止不符')
        frozen, evidence = frozen_frame(stock, db_path)
        if binding['input_sha256'] != evidence['sha256']:
            raise ValueError('绑定的冻结输入已变化')
        candidate = frame[['Open','High','Low','Close','Volume']].astype(float)
        if not candidate.equals(frozen):
            raise ValueError('实际行情不是原GT的相同冻结输入，不能少根、多根或补未来')
        expected, action_basis = _reviewed_action(review, label)
        requested = row.get('expected_action', expected)
        if requested != expected and not (expected == 'allow_entry' and requested == 'allow_half_r'):
            raise ValueError('清单预期动作与既有来源判断冲突')
        return {'source_context_verified':True, 'formal_teacher_agreement_allowed':False,
                'reason':'仅来源绑定收线诊断；非正式老师GT或盲测正确率',
                'expected_action':requested, 'action_basis':action_basis, 'binding':binding}
    except (ValueError, KeyError, TypeError, OSError) as error:
        return {**blocked, 'reason':str(error)}


def compare(row, card, frame=None, *, db_path=None):
    qualification = comparison_context(row, frame, db_path)
    notes = list(row.get('comparison_notes', []))
    notes.append(qualification['reason'])
    if not qualification['source_context_verified']:
        return {'status': '诊断展示，不计正式一致率', 'notes': notes,
                'qualification':qualification}
    if qualification['expected_action'] in ('allow_entry', 'allow_half_r'):
        if card.position_size in ('1R', '0.5R'):
            status = '许可方向同向，风险份额仍需单独核对'
        elif any(extract_grades(scorecard_to_dict(card)).get(d + '_grade') == 'C' for d in ('dl', 'pt', 'lk', 'ty', 'dn')):
            status = '存在形态识别分歧：老师允许，系统拒绝'
        else:
            status = '老师允许、系统等待：需区分形态与证据/执行守卫'
    elif qualification['expected_action'] == 'no_entry':
        status = ('存在错放行分歧' if card.position_size in ('1R', '0.5R')
                  else '不入场动作同向，不能据此认定各维度和理由都一致')
    else:
        status = '已重绘，老师动作资格尚未确定'
    return {'status': status, 'notes': notes, 'qualification':qualification}


def render(frame, card, path, note, *, holding=False, plain=False):
    from core.report.chart import _build_chart, _FONT
    import matplotlib.pyplot as plt
    fig = _build_chart(frame, card, show_summary=not (plain or holding))
    fig.text(.03, .015, note, fontproperties=_FONT, fontsize=11)
    if not plain:
        fig.text(.03, .052, '规则动作：' + card.position_size, fontproperties=_FONT, fontsize=16)
    if holding:
        segment = frame[frame.index.date == frame.index[-1].date()]
        high_time, low_time = segment['High'].idxmax(), segment['Low'].idxmin()
        for stamp, column, label, offset in [
            (high_time, 'High', '高点 ' + str(segment['High'].max()), (20, 28)),
            (low_time, 'Low', '低点 ' + str(segment['Low'].min()), (-95, -30)),
        ]:
            fig.axes[0].annotate(label, xy=(frame.index.get_loc(stamp), frame.loc[stamp, column]),
                                 xytext=offset, textcoords='offset points',
                                 fontproperties=_FONT, arrowprops={'arrowstyle':'->'})
    try:
        fig.savefig(path, dpi=120, bbox_inches='tight', facecolor='white')
    finally:
        plt.close(fig)


def replay(manifest_path, output_dir, *, db_path=None):
    manifest_path, output_dir = Path(manifest_path), Path(output_dir)
    spec = json.loads(manifest_path.read_text())
    if spec.get('schema') != 'cn-us-gt-replay-input-v1' or spec.get('scope') != 'cn-us':
        raise ValueError('只接受本轮A股/美股回放清单')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', spec['id']):
        raise ValueError('运行ID无效')
    rows = spec['cases']
    ids = [r['case_id'] for r in rows]
    if len(set(ids)) != len(ids) or any(not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', i) for i in ids):
        raise ValueError('案例ID无效或重复')
    if any(r['market'] not in ('cn', 'us') for r in rows):
        raise ValueError('其他市场本轮不参与')
    for row in rows:
        kind = row.get('kind', 'entry')
        if kind not in ('entry', 'holding'):
            raise ValueError('未知案例用途不能绕过开仓资格')
        data = row.get('data')
        if data is not None and not isinstance(data, dict):
            raise ValueError('行情证据须为明确文件引用')
        if data is not None and kind == 'holding' and data.get('period') != '15m':
            raise ValueError('持仓小时内次序须用15分钟证据')
        if data is not None and kind == 'entry':
            validate_analysis_direction(row.get('direction'))
            if row.get('entry_mode') != 'standard':
                raise ValueError('当前完整校准只实现显式standard入口；经验或未知模式不能默认套用')
            if data.get('period') != '1h':
                raise ValueError('当前开仓校准仅支持明确的一小时证据')
    output_dir.mkdir(parents=True, exist_ok=False)
    before = code_hashes()
    result = {'schema':'gt-calibration-run-v1', 'id':spec['id'], 'scope':'cn-us',
              'source_package_sha256':spec['source_package_sha256'],
              'created_at':datetime.now(timezone.utc).isoformat(),
              'code_hashes':before, 'input_manifest_sha256':sha(manifest_path),
              'network_requests':0, 'model_calls':0, 'human_labels_written':0,
              'formal_teacher_accuracy_claimed':False,
              'summary':spec['summary'], 'cases':[]}
    engine_calls = 0
    for row in rows:
        report = {k:row.get(k) for k in ('case_id','symbol','market','direction','entry_mode','comparison_status','cutoff','time_basis','teacher_advice','blockers')}
        if row.get('data') is None:
            report.update(system=None, comparison={'status':'资料不足，暂不比较',
                'notes':row.get('comparison_notes',[]),
                'qualification':{'source_context_verified':False,'formal_teacher_agreement_allowed':False}})
            result['cases'].append(report)
            continue
        frame = load_input(row)
        holding = row.get('kind') == 'holding'
        name = row.get('symbol_name', row['symbol'])
        source_check = None
        if not holding and (row.get('gt_context_binding') is not None
                            or row.get('comparison_eligibility') == 'closed_bar_target'):
            source_check = comparison_context(row, frame, db_path)
            if not source_check['source_context_verified']:
                report.update(system=None,
                    execution={'state':'blocked_before_engine','rule_engine_calls':0,'charts_rendered':0},
                    comparison={'status':'来源资格未通过，未运行评分器',
                        'notes':list(row.get('comparison_notes',[])) + [source_check['reason']],
                        'qualification':source_check})
                result['cases'].append(report)
                continue
        if holding:
            card = ScoreCard(symbol=row['symbol'], symbol_name=name, market=row['market'],
                             data_start=frame.index[0], data_end=frame.index[-1], total_klines=len(frame))
            grades = {}
            segment = frame[frame.index.date == frame.index[-1].date()]
            ordered = segment['High'].idxmax() < segment['Low'].idxmin()
            card.position_size = '持仓事实核对，不生成开仓建议'
            card.position_reason = (('15分钟样本高点所在K早于低点所在K' if ordered
                                     else '15分钟样本未证明高点先于低点，同根内部次序未知')
                                    + '；不自动确认完整W结构或执行移动止损')
            comparison = {'status':'持仓数据先后事实诊断，不计老师一致率',
                          'notes':list(row.get('comparison_notes',[])) + ['high_before_low=' + str(ordered)],
                          'qualification':{'source_context_verified':False,
                              'formal_teacher_agreement_allowed':False,
                              'reason':'未核原老师所指日期及局部小时，单日高低次序不等于完整持仓结构'}}
        else:
            engine_calls += 1
            card = run_full_analysis(frame, symbol=row['symbol'], market=row['market'], direction=row['direction'])
            card.symbol_name = name
            grades = {k.split('_')[0].upper():v for k,v in extract_grades(scorecard_to_dict(card)).items()}
            comparison = compare(row, card, frame, db_path=db_path)
            if source_check is not None and comparison['qualification'] != source_check:
                raise ValueError('评分期间GT来源、标注或输入资格已变化，拒绝发布混合依据结果')
        encoded = frame.to_csv(index_label='bar_end_exchange_local').encode()
        (output_dir / (row['case_id'] + '_input.csv')).write_bytes(encoded)
        full = scorecard_to_dict(card)
        (output_dir / (row['case_id'] + '_result.json')).write_text(json.dumps(full,ensure_ascii=False,indent=2))
        system = {'engine':'holding-chronology' if holding else 'rules', 'grades':grades,
                  'position_size':card.position_size, 'decision_reason':card.position_reason,
                  'input_sha256':hashlib.sha256(encoded).hexdigest(), 'source_csv':row['data'],
                  'input_first':str(frame.index[0]), 'input_last':str(frame.index[-1]), 'bars':len(frame)}
        plain = ScoreCard(symbol=row['symbol'], symbol_name=name, market=row['market'],
                          data_start=frame.index[0], data_end=frame.index[-1], total_klines=len(frame))
        note = '收盘标签 · 截止 ' + row['cutoff'] + ' · ' + row['comparison_status']
        for kind, plotted in [('system',card),('plain',plain)]:
            path = output_dir / (row['case_id'] + '_' + kind + '.png')
            render(frame, plotted, path, note, holding=holding and kind == 'system', plain=kind == 'plain')
            system['chart' if kind == 'system' else 'plain_chart'] = {'name':path.name,'sha256':sha(path)}
        report.update(system=system,comparison=comparison,
                      execution={'state':'completed_diagnostic', 'rule_engine_calls':0 if holding else 1,
                                 'charts_rendered':2})
        result['cases'].append(report)
    if code_hashes() != before:
        raise ValueError('运行期间分析代码发生变化，不能发布混合版本结果')
    result['execution_summary'] = {'rule_engine_calls':engine_calls,
        'blocked_before_engine':sum(c.get('execution',{}).get('state') == 'blocked_before_engine' for c in result['cases']),
        'completed_diagnostics':sum(c.get('execution',{}).get('state') == 'completed_diagnostic' for c in result['cases'])}
    (output_dir/'replay-input.json').write_bytes(manifest_path.read_bytes())
    (output_dir/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    value = replay(args.manifest,args.output)
    print(json.dumps({'id':value['id'],'cases':len(value['cases']),
        'redrawn':sum(bool(c['system']) for c in value['cases']),**value['execution_summary']}))
