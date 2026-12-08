import unittest
import numpy as np
import pandas as pd
from trends import kendall_s, seasonal_kendall, qualifies, bh, season_year, trends, network

def table(values_by_season, start=2015):
    return pd.DataFrame([{'season':s, 'year':start+i, 'value':v} for s, vs in values_by_season.items() for i, v in enumerate(vs)])

class TrendTests(unittest.TestCase):
    def test_kendall_matches_hand_count_with_ties(self):
        # pairs: (1,2)+ (1,2)+ (1,3)+ (2,2)0 (2,3)+ (2,3)+ -> S=5; ties: one pair of 2s
        s, var = kendall_s([1, 2, 2, 3])
        self.assertEqual(s, 5.)
        self.assertAlmostEqual(var, (4*3*13 - 2*1*9)/18)
    def test_steady_rise_gives_its_slope_and_small_p(self):
        t = table({s:[10+.2*i+s for i in range(10)] for s in range(4)})
        r = seasonal_kendall(t)
        self.assertAlmostEqual(r['slope'], .2)
        self.assertLess(r['p'], .001)
    def test_season_cycle_alone_is_not_a_trend(self):
        t = table({s:[10*s]*8 for s in range(4)})
        r = seasonal_kendall(t)
        self.assertEqual((r['S'], r['slope'], r['p']), (0., 0., 1.))
    def test_december_belongs_to_next_winter(self):
        sy = season_year(pd.to_datetime(['2020-12-15','2021-01-15','2021-06-15']))
        self.assertEqual(sy.values.tolist(), [[0,2021],[0,2021],[2,2021]])
    def test_qualification_needs_years_span_and_seasons(self):
        self.assertTrue(qualifies(table({s:[1]*5 for s in range(3)}, 2015).assign(year=lambda d:d.year+d.year.sub(2015)//4)))
        self.assertFalse(qualifies(table({s:[1]*5 for s in range(2)})))       # only 2 seasons
        self.assertFalse(qualifies(table({s:[1]*4 for s in range(4)})))       # 4 years, span 3
    def test_short_export_gives_empty_results(self):
        data=pd.DataFrame({'site':['a','a'],'date':pd.to_datetime(['2025-01-01','2025-06-01']),'target':['ph','ph'],'value':[7.,7.1],'waterbody':['X','X'],'replicate_rows':[1,1]})
        sites,anomalies=trends(data)
        summary,yearly=network(sites,anomalies)
        self.assertTrue(sites.empty and anomalies.empty and yearly.empty)
        self.assertEqual(summary,{})
    def test_bh_adjustment(self):
        np.testing.assert_allclose(bh([.01,.04,.03,.2]), [.04,.0533333,.0533333,.2], rtol=1e-5)

if __name__=='__main__':unittest.main()
