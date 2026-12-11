"""Only the measured unit is a platform; old same-price wicks do not extend it."""
import copy,unittest
from unittest.mock import Mock,patch
import pandas as pd
from core.types import StructureResult,PlatformResult
from core.report.chart import _draw_pt
class PTDisplayTests(unittest.TestCase):
    def test_prior_same_level_wicks_do_not_imply_the_same_platform(self):
        for side,column in [('support','Low'),('resistance','High')]:
            f=pd.DataFrame({'Low':[8.]*20,'High':[12.]*20});f.loc[3,column]=10.
            dl=StructureResult(kline_count=10,structure_start_idx=10,structure_end_idx=19)
            pt=PlatformResult(platform_type=side,**{side+'_price':10.,side+'_zone_low':9.9,side+'_zone_high':10.1,side+'_touches':[(2,10.,side)]})
            before=copy.deepcopy((pt,dl));ax=Mock()
            with patch('core.report.chart._draw_one_platform') as draw:
                _draw_pt(ax,pt,dl,df=f)
            ax.plot.assert_not_called()
            self.assertEqual(draw.call_args.args[1:3],(10,19))
            self.assertEqual(draw.call_args.args[6],[(2,10.,side)])
            self.assertEqual((pt,dl),before)
    def test_empty_structure_does_not_draw_a_platform(self):
        ax=Mock()
        with patch('core.report.chart._draw_one_platform') as draw:
            _draw_pt(ax,PlatformResult(),StructureResult())
        draw.assert_not_called();ax.plot.assert_not_called()
if __name__=='__main__':unittest.main()
