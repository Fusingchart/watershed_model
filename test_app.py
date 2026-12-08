import unittest
import numpy as np
import pandas as pd
from multitarget_data import History
from multitarget_data import TARGETS
from app import Forecaster, create_app, limit_check

def forecaster():
    f=object.__new__(Forecaster)
    f.data=pd.DataFrame({'site':['a','a'],'date':pd.to_datetime(['2026-01-01','2026-02-01']),'target':['ph','ph'],'value':[7.,7.2],'waterbody':['X','X'],'replicate_rows':[1,1]})
    f.history=History(f.data);f.models={};f.baseline={};f.names=pd.Series({'a':'X'})
    f.heldout=pd.DataFrame(columns=['site','target','date','actual','predicted','baseline_predicted'])
    f.limits={};f.ranges={};f.yellow=.3;f.limits_source=''
    return f

def U(a):
    return np.linspace(-a,a,2001)

class AppTests(unittest.TestCase):
    def setUp(self):
        self.client=create_app(forecaster()).test_client()
    def post(self,**body):
        return self.client.post('/api/whatif',json={'site':'a','date':'2026-04-20',**body})
    def test_out_of_range_value_rejected(self):
        r=self.post(measurements=[{'target':'ph','sample_date':'2026-03-01','value':20}])
        self.assertEqual(r.status_code,400);self.assertIn('outside',r.get_json()['error'])
    def test_unknown_measurement_and_site(self):
        self.assertEqual(self.post(measurements=[{'target':'lead','sample_date':'2026-03-01','value':1}]).status_code,400)
        self.assertEqual(self.client.post('/api/whatif',json={'site':'zz','date':'2026-04-20'}).status_code,404)
        self.assertEqual(self.client.get('/api/site/zz').status_code,404)
    def test_whatif_returns_before_and_after_for_every_target(self):
        d=self.post(measurements=[{'target':'ph','sample_date':'2026-02-01','value':8}]).get_json()
        self.assertEqual(len(d['before']),len(d['after']))
        self.assertTrue(all(r['status']=='insufficient_training_history' for r in d['after']))
    def test_limit_levels(self):
        temp,oxy=TARGETS['water_temperature'],TARGETS['dissolved_oxygen']
        self.assertEqual(limit_check(16.1,{'max':16},temp,U(2))[0],'red')
        self.assertEqual(limit_check(15.5,{'max':16},temp,U(2))[0],'yellow')
        self.assertIsNone(limit_check(14.5,{'max':16},temp,U(2))[0])
        self.assertEqual(limit_check(7.9,{'min':8},oxy,U(1))[0],'red')
        self.assertEqual(limit_check(8.3,{'min':8},oxy,U(1))[0],'yellow')
        self.assertIsNone(limit_check(8.8,{'min':8},oxy,U(1))[0])
    def test_yellow_needs_the_configured_chance(self):
        temp=TARGETS['water_temperature']
        level,text=limit_check(15.5,{'max':16},temp,U(2),.3)
        self.assertEqual((level,text),('yellow','37% chance of a reading above the 16 limit'))
        self.assertIsNone(limit_check(15.5,{'max':16},temp,U(2),.4)[0])
        self.assertIsNone(limit_check(15.9,{'max':16},temp,None)[0])
    def test_skewed_limits_use_log_errors(self):
        e=TARGETS['ecoli']
        self.assertEqual(limit_check(120,{'max':320},e,U(3))[0],'yellow')
        self.assertIsNone(limit_check(50,{'max':320},e,U(3))[0])
    def test_both_sided_limit(self):
        ph=TARGETS['ph']
        self.assertEqual(limit_check(8.6,{'min':6.5,'max':8.5},ph,U(.3))[0],'red')
        self.assertEqual(limit_check(6.4,{'min':6.5,'max':8.5},ph,U(.3))[0],'red')
        self.assertIsNone(limit_check(7.5,{'min':6.5,'max':8.5},ph,U(.3))[0])
        self.assertIn('above',limit_check(8.45,{'min':6.5,'max':8.5},ph,U(.3))[1])
        self.assertIn('below',limit_check(6.55,{'min':6.5,'max':8.5},ph,U(.3))[1])
    def test_forecast_carries_likely_range(self):
        f=forecaster()
        f.models={'ph':{'selected':'last_observation','median':7.,'features':[],'classifier':None,'prevalence':0.,'alert_cutoff':1.1,'training_end':'2024-12-20'}}
        f.baseline={'ph':'last_observation'};f.ranges={'ph':{'errors':np.linspace(-.5,.5,11)}}
        r=next(r for r in f.rows('2026-02-20') if r['target']=='ph')
        self.assertEqual(r['status'],'eligible')
        self.assertAlmostEqual(r['predicted'],7.2)
        self.assertAlmostEqual(r['low'],6.8);self.assertAlmostEqual(r['high'],7.6)
    def test_forecast_requires_date(self):
        self.assertEqual(self.client.get('/api/forecast?date=soon').status_code,400)

if __name__=='__main__':unittest.main()
