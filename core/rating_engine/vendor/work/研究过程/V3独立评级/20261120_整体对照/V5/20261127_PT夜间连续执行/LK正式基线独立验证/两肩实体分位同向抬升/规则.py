"""Distinguish a strengthening shared price layer from continued deterioration."""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'两侧同层持续/规则.py'
module=runpy.run_path(str(BASE))
DEPENDENCIES=[BASE,*module['DEPENDENCIES']]
INCUMBENT='B'


def nominate(market,pred,trace):
    result=module['nominate'](market,pred,trace)
    if result.get('proposal')!='A':
        return result
    sign=1 if pred['direction']=='long' else -1
    right=sorted(sign*v for v in result['terminal_core'])
    support=[]
    for old in result['prior']:
        left=sorted(sign*v for v in old['central'])
        if all(old_quantile<=new_quantile for old_quantile,new_quantile in zip(left,right)) and right[1]>left[1]:
            support.append(old['span'])
    return {**result,'same_layer_strengthens':support,'proposal':'A' if support else None}
