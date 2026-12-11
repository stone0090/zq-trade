"""旧CSV批量重算入口已停用；历史显示图必须用冻结输入和已存ScoreCard恢复。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.analyzer.scorer import validate_analysis_direction


def main(*, direction='long'):
    validate_analysis_direction(direction)
    raise ValueError(
        '禁止按旧CSV重新取数并评分来覆盖历史图；'
        '请用scripts/repair_analysis_charts.py从原冻结输入和已存ScoreCard恢复')


if __name__ == '__main__':
    main()
