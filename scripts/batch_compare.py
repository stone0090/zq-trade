"""
批量对比脚本：人工标注 vs 算法输出

旧CSV批量入口已停用：CSV不含可验证的原始方向和历史输入绑定。
run_one仅保留通用长向诊断函数，不作为老师GT比较或正式正确率依据。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import fetch_kline, detect_market, run_full_analysis, AnalyzerConfig, GradeScore, ReleaseLevel
from core.analyzer.scorer import validate_analysis_direction


def grade_str(score) -> str:
    if isinstance(score, GradeScore):
        return str(score).split('.')[-1]
    if isinstance(score, ReleaseLevel):
        mapping = {ReleaseLevel.FIRST: '1st', ReleaseLevel.SECOND: '2nd', ReleaseLevel.THIRD: '3rd'}
        return mapping.get(score, '?')
    return str(score)


def run_one(symbol: str, end_date: str, *, direction='long'):
    """运行单个案例，返回各维度结果字典"""
    validate_analysis_direction(direction)
    market = detect_market(symbol)
    try:
        df = fetch_kline(symbol=symbol, end_date=end_date, bars=300)
    except Exception as e:
        return {'error': str(e)}

    if df.empty:
        return {'error': '数据为空'}

    config = AnalyzerConfig()
    card = run_full_analysis(df, symbol=symbol, config=config, market=market,
                             direction=direction)
    card.market = market

    result = {
        'DL': grade_str(card.dl_result.score) if card.dl_result else 'F',
        'PT': '?',
        'PT_detail': '',
        'LK': '?',
        'LK_detail': '',
        'SF': '?',
        'TY': '?',
        'TY_detail': '',
        'DN': '?',
        'DN_detail': '',
        'verdict': '',
        'klines': len(df),
    }

    if card.early_terminated:
        result['verdict'] = '不做(DLF)'
        return result

    # PT
    if card.pt_result:
        pt = card.pt_result
        result['PT'] = grade_str(pt.score)
        details = []
        if pt.resistance_price > 0:
            details.append(f"阻力{pt.resistance_zone_low:.2f}~{pt.resistance_zone_high:.2f}"
                           f"({grade_str(pt.resistance_score)},触{pt.resistance_touch_count}次"
                           f"/透{pt.resistance_penetrations}次)")
        if pt.support_price > 0:
            details.append(f"支撑{pt.support_zone_low:.2f}~{pt.support_zone_high:.2f}"
                           f"({grade_str(pt.support_score)},触{pt.support_touch_count}次"
                           f"/透{pt.support_penetrations}次)")
        result['PT_detail'] = ' | '.join(details)

    # LK
    if card.lk_result:
        lk = card.lk_result
        result['LK'] = grade_str(lk.score)
        result['LK_detail'] = (f"质量{lk.quality_score:.2f} CV{lk.range_cv:.3f} "
                                f"异常{lk.abnormal_count}根({lk.abnormal_ratio*100:.1f}%)")

    # SF
    if card.sf_result:
        result['SF'] = grade_str(card.sf_result.score)
        sf = card.sf_result
        result['SF_detail'] = (f"尾部偏移{sf.tail_drift_pct:.2f}% "
                                f"尾长{sf.tail_length}根")
        if sf.reasoning:
            result['SF_detail'] += f" [{sf.reasoning[0]}]"

    # TY
    if card.ty_result:
        ty = card.ty_result
        result['TY'] = grade_str(ty.score)
        result['TY_detail'] = (f"长{ty.squeeze_length}根 range/ATR={ty.avg_range_ratio*100:.1f}% "
                                f"斜率{ty.slope_pct:.4f}%")

    # DN
    if card.dn_result:
        dn = card.dn_result
        if dn.pending:
            result['DN'] = '待定'
            result['DN_detail'] = '待定'
        else:
            result['DN'] = grade_str(dn.score)
            result['DN_detail'] = (f"方向={dn.direction} 力度={dn.force_ratio:.1f}x "
                                    f"破平台={dn.broke_platform}")

    # verdict
    if card.conclusion_lines:
        result['verdict'] = card.conclusion_lines[0]
    else:
        result['verdict'] = card.action_recommendation

    return result


def main(*, direction='long'):
    validate_analysis_direction(direction)
    raise ValueError(
        '旧CSV投影缺少逐例来源、方向和决策截止证据，禁止重新取数计算GT一致率；'
        '请使用现有GT冻结输入与来源资格核验路径')


if __name__ == '__main__':
    main()
