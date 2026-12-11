"""旧CSV正确率脚本停用；原CSV日期不能代替已核老师截止与冻结输入。

保留同名入口以给旧调用者明确错误。合成工程回归用 scripts/test.py；
老师案例诊断通过现有GT来源资格和冻结输入路径，用户手工GT另行复核。
"""

def run_analysis(symbol, end_date=None):
    raise ValueError('旧CSV回归缺少GT来源、方向、模式及冻结输入绑定，禁止重新取行情比较老师正确率')


def main():
    raise ValueError('旧CSV回归入口已停用；请使用现有GT来源与历史冻结输入核验路径')


if __name__ == '__main__':
    main()
