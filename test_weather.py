import unittest
import numpy as np
import pandas as pd
from weather import features_at, add_weather, oracle_rain, air_features_at, oracle_air

def table(days=60, rain=0., flow=10.):
    idx=pd.date_range('2024-01-01',periods=days)
    return pd.DataFrame({'rain':np.full(days,rain),'flow':np.full(days,flow)},index=idx)

def air(days=60, tavg=10.):
    idx=pd.date_range('2024-01-01',periods=days)
    return pd.DataFrame({'tavg':np.full(days,tavg),'tmax':np.full(days,tavg+5)},index=idx)

class WeatherTests(unittest.TestCase):
    def test_issue_time_features_ignore_later_days(self):
        t=table();before=features_at(t,pd.Timestamp('2024-02-10'))
        t.loc['2024-02-11':,'rain']=100.;t.loc['2024-02-11':,'flow']=1000.
        self.assertEqual(features_at(t,pd.Timestamp('2024-02-10')),before)
    def test_cutoff_is_day_before_issue(self):
        t=table();t.loc['2024-02-10','rain']=20.
        d=pd.DataFrame({'issue_date':pd.to_datetime(['2024-02-10','2024-02-11']),'date':pd.to_datetime(['2024-02-17','2024-02-18'])})
        self.assertEqual(add_weather(d,t).rain_1.tolist(),[0.,20.])
    def test_missing_rain_is_not_treated_as_dry(self):
        t=table();t.loc['2024-02-05','rain']=np.nan
        self.assertTrue(np.isnan(features_at(t,pd.Timestamp('2024-02-10'))['rain_30']))
        d=pd.DataFrame({'date':pd.to_datetime(['2024-02-06'])})
        self.assertTrue(np.isnan(oracle_rain(d,t)[0]))
    def test_air_features_ignore_later_days_and_missing_days(self):
        t=air();cutoff=pd.Timestamp('2024-02-10');before=air_features_at(t,cutoff)
        t.loc['2024-02-11':,'tavg']=30.
        self.assertEqual(air_features_at(t,cutoff),before)
        self.assertEqual(before['air_change_7'],0.)
        t.loc['2024-02-01','tavg']=np.nan
        self.assertTrue(np.isnan(air_features_at(t,cutoff)['air_30']))
        self.assertTrue(np.isnan(oracle_air(pd.DataFrame({'date':pd.to_datetime(['2024-02-02'])}),t)[0]))
    def test_air_cutoff_is_day_before_issue(self):
        t=air();t.loc['2024-02-10','tavg']=20.
        d=pd.DataFrame({'issue_date':pd.to_datetime(['2024-02-10','2024-02-11']),'date':pd.to_datetime(['2024-02-17','2024-02-18'])})
        self.assertEqual(add_weather(d,t,air_features_at).air_1.tolist(),[10.,20.])

if __name__=='__main__':unittest.main()
