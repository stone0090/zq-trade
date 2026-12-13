"""Confirm duration through finished reactions inside an unreleased price range."""
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent/'20261201_DL价区接续'
sys.path.insert(0,str(PRIOR))
from 提前收线的低沿证据 import witness as raw_witness


def witness(bars,end,side):
    r=raw_witness(bars,end,side)
    if not r or r['returns'][-1]-r['first']+1<90:
        return None
    sign=1 if side=='long' else -1
    paid=np.array([sign*(b['Open']+b['Close'])/2 for b in bars[:end+1]])
    edge=max(paid[k] for k in r['crests'])
    newest=paid[r['returns'][-1]:]
    if max(newest)>edge+r['unit']:
        return None
    return dict(r,upper=sign*float(edge),maximum_recent=sign*float(max(newest)),
                completed_duration=r['returns'][-1]-r['first']+1)


if __name__=='__main__':
    from unittest.mock import patch
    import 提前收线的低沿证据 as contrast
    with patch.object(contrast,'HERE',HERE), patch.object(contrast,'witness',witness):
        contrast.main()
