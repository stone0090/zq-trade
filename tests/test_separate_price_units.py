"""Distinguish repeated inner price units from one deep head, on frozen inputs."""
import json
from pathlib import Path
import unittest
import numpy as np
import pandas as pd
from core.analyzer.scorer import run_full_analysis
from core.analyzer.structure_cycles import _separate_inner_range


class SeparatePriceUnitsTests(unittest.TestCase):
    def test_one_deep_head_is_not_a_separate_repeated_unit(self):
        f=pd.DataFrame({'Close':[50,45,47,45,50]});atr=np.repeat(.5,len(f));p=[(1,'low',2),(2,'high',3),(3,'low',4)]
        self.assertEqual(_separate_inner_range(f,p,atr,0,5,49,'resistance'),[])

    def test_repeated_inner_unit_is_symmetric_and_uses_confirmed_cycles(self):
        f=pd.DataFrame({'Close':[50,45,47,45,47,45,50]});atr=np.repeat(.5,len(f));p=[(i,'low' if i%2 else 'high',i+1) for i in range(1,6)]
        cycles=_separate_inner_range(f,p,atr,0,7,49,'resistance');self.assertEqual(len(cycles),2)
        mirror=pd.DataFrame({'Close':100-f.Close});q=[(i,'high' if k=='low' else 'low',c) for i,k,c in p]
        self.assertEqual(_separate_inner_range(mirror,q,atr,0,7,51,'support'),cycles)
        self.assertEqual(_separate_inner_range(f,p,atr,0,5,49,'resistance'),[])

    def test_IRDM_old_august_contact_is_not_joined_to_september_unit(self):
        cases=json.loads((Path(__file__).parent/'fixtures/separate_price_units.json').read_text())['cases']
        for case in cases:
            f=pd.DataFrame(case['bars']).set_index('time');f.index=pd.to_datetime(f.index)
            card=run_full_analysis(f,market=case['market'],direction='auto');d=card.dl_result
            if case['symbol']=='IRDM':
                self.assertGreater(d.structure_start_idx,206)
                self.assertLessEqual(d.structure_start_idx,246)
                self.assertTrue(all(d.structure_start_idx+t[0]>206 for t in card.pt_result.touch_points))
                # Price units and calendar dates must not pick this split.
                f.loc[:,['Open','High','Low','Close']]*=10;f.index+=pd.Timedelta(days=800)
                changed=run_full_analysis(f,market=case['market'],direction='auto')
                self.assertEqual(changed.dl_result.structure_start_idx,d.structure_start_idx)
            else:
                self.assertEqual(d.structure_start_idx,233)
                self.assertEqual(d.kline_count,67)


if __name__=='__main__':unittest.main()
