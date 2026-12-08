import csv
import tempfile
import unittest
from pathlib import Path
import pandas as pd
from multitarget_data import TARGETS
from build_site import build, flagged, last_samples, over_limit, overdue

# Header lines of the April 2026 exports (column names only), including their trailing unnamed columns.
BACTERIA = ('globalid,enter_access_code,group_name,sample_date_time,watershed,waterbody,Site_Location,water_color,Other_Water_Color,waterbody_condition,'
            'tide_influenced_streams,air_temperature,water_temperature,sample_volume,incubation_time_12_hour_format,media_expiration_date,'
            'media_expiration_date_expired,incubation_temperature,incubation_period_hours,sample_1_e_coli_count,sample_2_e_coli_count,sample_3_e_coli_count,'
            'sample_1_other_coliform_if_test,sample_2_other_coliform_if_test,sample_3_other_coliform_if_test,Average_e_coli,Average_coliform,comments,'
            'Review_air_temperature,Review_Water_temperature,Review_Sample_Volume,Review_Sample_Incubation_Time,Review_media_expiration_date,'
            'Review_Incubation_temperature,Review_Incubation_period,Review_Sample_1_e_coli_count,Review_Sample_2_e_coli_count,Review_Sample_3_e_coli_count,'
            'Review_Sample_1_coliform_count,Review_Sample_2_coliform_count,Review_Sample_3_coliform_count,Review_Work,Record_Submited_by,CreationDate,Creator,'
            'EditDate,Editor,gww_site_code_double' + ','*2)
CHEMISTRY = ('globalid,enter_access_code,group_name,sample_date_time,watershed,waterbody,Site_Location,water_color,field_7_other,waterbody_condition,'
             'tide_influenced_streams,weather_conditions,weather_other,air_temperature,water_temperature,Altitude,ph_standard_units,rep_1_dissolved_oxygen_do,'
             'rep_2_dissolved_oxygen_do,average_dissolved_oxygen,Average_dissolved_oxygen_dis,Atm_pre,Atmospheres_of_presure,Per_Oxy_Sat_Auto_W_Hight,'
             'total_alkalinity_of_drops,total_alkalinity,total_hardness_of_drops,total_hardness,Turbidity_25_or_50,turbidity_x_5_if_50ml,turbidity_x_5_bc_50ml,'
             'turbidity_if_0_note,secchi_depth,conductivity,Salinity,Specific_Gravity,Nitrate,Phosphate,turbidity_tube_or_meter,turbidity_visible,Turbidity,'
             'turbidity_if_not_visible,TSS,comments,Review_air_temperature,Review_Water_temperature,Review_PH,Review_Rep_1_DO,Review_Rep_2_DO,'
             'Review_Oxygen_Saturation,Review_Total_alk_drops,Review_Total_hardness_drops,Review_turbidity_x_5_if_50ml,Review_Secchi_Depth,Review_conductivity,'
             'REview_Salinity,Review_Specific_Gravity,Review_Nitrate,Review_Phosphate,Review_Turbidity,Review_TSS,Review_Work,Record_Submited_by,CreationDate,'
             'Creator,EditDate,Editor,gww_site_code_double' + ','*37)
MARK = 'PRIVATE'


def write_export(path, header, source, rows):
    """Every column the pipeline may not publish holds a unique marker; measurement columns are blank unless given."""
    cols = header.split(',')
    keep = {'globalid', 'waterbody', 'gww_site_code_double', 'sample_date_time', 'longitude', 'latitude'} | {s['column'] for s in TARGETS.values() if s['source'] == source}
    with open(path, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh); w.writerow(cols)
        for i, r in enumerate(rows):
            def value(j, c):
                if c in r: return r[c]
                if not c: return r.get('extra', '') if j == cols.index('') else ''
                if c == 'CreationDate': return f'4/13/2026 {MARK}-{source}-{i}-created'
                if c in {'Record_Submited_by', 'Creator', 'Editor'}: return f'{MARK}.{source}.{i}.{c}@example.org'
                return '' if c in keep else f'{MARK}-{source}-{i}-{c}'
            w.writerow([value(j, c) for j, c in enumerate(cols)])


def row(n, site, date, name='Test Creek', **values):
    return {'globalid':f'{{00000000-0000-4000-8000-{n:012d}}}', 'gww_site_code_double':site, 'waterbody':name,
            'sample_date_time':f'{date} 10:00:00.000', **values}


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); d = Path(cls.tmp.name)
        chem = [row(1, '1234567', '1/5/2026', water_temperature='9', ph_standard_units='7.2', Average_dissolved_oxygen_dis='11'),
                row(2, '1234567', '2/2/2026', water_temperature='10', ph_standard_units='7.3', Average_dissolved_oxygen_dis='10.5'),
                row(3, '1234567', '3/2/2026', water_temperature='18', ph_standard_units='20', Average_dissolved_oxygen_dis='10'),
                row(4, '1234567', '1/20/2026', name='Test Crk', water_temperature=f'{MARK} call me', Average_dissolved_oxygen_dis='10.8'),
                row(5, '7654321', '6/1/2025', name='Other Creek', water_temperature='14'),
                {**row(6, f'{MARK}-site', '2/1/2026'), 'globalid':f'{MARK}-gid'},
                row(7, '1234567', '2/9/2026', extra=f'{MARK}-shifted')]
        # A long record warming steadily in winter, spring and summer: enough years and seasons for a trend test.
        chem += [row(100+3*i+k, '5550001', f'{m}/15/{2019+i}', name='Long Creek', water_temperature=str(4*k+4+.3*i))
                 for i in range(7) for k, m in enumerate([1, 4, 7])] + [row(130, '5550001', '3/1/2026', name='Long Creek', water_temperature='10.5')]
        bact = [row(11, '1234567', '1/5/2026', Average_e_coli='50'), row(12, '1234567', '2/2/2026', Average_e_coli='400'),
                row(13, '1234567', '3/2/2026', Average_e_coli='120')]
        write_export(d/'b.csv', BACTERIA, 'bacteria', bact); write_export(d/'c.csv', CHEMISTRY, 'chemistry', chem)
        # The live feed appends point coordinates. A blank, a (0, 0), an out-of-region point and two excluded records
        # (rows 6 and 7) must not move any site; the rest give medians of (47.71, -122.31) and (47.8, -122.2).
        chem_xy = [('47.70', '-122.30'), ('47.72', '-122.32'), ('0', '0'), ('', ''), ('40.0', '-100.0'), ('47.5', '-122.0'), ('48.5', '-121.0')]
        chem_xy += [('47.8', '-122.2')]*(len(chem)-len(chem_xy))
        xy = lambda rows, pts: [{**r, 'latitude':lat, 'longitude':lon} for r, (lat, lon) in zip(rows, pts)]
        write_export(d/'b2.csv', BACTERIA+',longitude,latitude', 'bacteria', xy(bact, [('47.71', '-122.31'), ('', ''), ('', '')]))
        write_export(d/'c2.csv', CHEMISTRY+',longitude,latitude', 'chemistry', xy(chem, chem_xy))
        built = pd.Timestamp('2026-03-20 15:04', tz='UTC')
        cls.site, cls.mapped = d/'site', d/'mapped'
        cls.data = build(d/'b.csv', d/'c.csv', '2026-04-13', '2026-03-20', cls.site, built)
        cls.again = build(d/'b.csv', d/'c.csv', '2026-04-13', '2026-03-20', d/'again', built)
        cls.map_data = build(d/'b2.csv', d/'c2.csv', '2026-04-13', '2026-03-20', cls.mapped, built, demo=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_markers_reach_the_build_inputs_but_no_output(self):
        self.assertIn(MARK, (Path(self.tmp.name)/'c.csv').read_text())
        for site in (self.site, self.mapped):
            files = list(site.iterdir())
            self.assertEqual({p.name for p in files}, {'index.html', 'style.css', 'site.js', 'data.js'})
            for p in files:
                text = p.read_text()
                self.assertNotIn(MARK, text, p.name); self.assertNotIn('example.org', text, p.name)

    def test_rebuild_is_identical(self):
        self.assertEqual((self.site/'data.js').read_text(), (Path(self.tmp.name)/'again/data.js').read_text())

    def test_page_data(self):
        d = self.data
        self.assertEqual((d['as_of'], d['visit'], d['newest']), ('2026-03-20', '2026-03-27', '2026-03-02'))
        self.assertEqual([(r['date'], r['target'], r['value']) for r in d['over_limit']],
                         [('2026-03-02', 'water_temperature', 18.0), ('2026-02-02', 'ecoli', 400.0)])
        self.assertEqual(d['overdue'], [{'site':'7654321', 'days':292}])
        self.assertEqual(d['name_conflicts'], [{'site':'1234567', 'names':[['Test Creek', 3], ['Test Crk', 1]]}])
        self.assertEqual(sorted((c['target'], c['value'], c['globalid'][-2:]) for c in d['invalid']), [('Water temperature', None, '4}'), ('pH', '20', '3}')])
        self.assertEqual(sorted(r['globalid'] for r in d['excluded']), ['', '{00000000-0000-4000-8000-000000000007}'])
        for r in d['forecasts']: self.assertTrue(r['ok'] or r['reason'])

    def test_trends(self):
        d = self.data
        self.assertEqual([(r['site'], r['measurement'], r['first'], r['last'], r['trend']) for r in d['trends']],
                         [('5550001', 'water_temperature', 2019, 2026, 'up')])
        self.assertEqual(list(d['trend_summary']), ['water_temperature'])
        # The snapshot is in April, so 2026 is a part year and stays off the year-by-year chart.
        self.assertEqual([y['year'] for y in d['trend_yearly']['water_temperature']], list(range(2019, 2026)))

    def test_locations_need_coordinates_and_ignore_bad_points(self):
        self.assertNotIn('locations', self.data)
        self.assertNotIn('"locations"', (self.site/'data.js').read_text())
        self.assertEqual(self.map_data['locations'], {'1234567':[47.71, -122.31], '5550001':[47.8, -122.2]})

    def test_demo_banner_noindex_and_build_time(self):
        plain, demo = (self.site/'index.html').read_text(), (self.mapped/'index.html').read_text()
        self.assertNotIn('noindex', plain); self.assertNotIn('class="demo"', plain); self.assertNotIn('<!--', plain)
        self.assertIn('<meta name="robots" content="noindex">', demo)
        self.assertIn('<div class="demo">Demonstration built from the April 13, 2026 data export. Forecasts are shown as of March 20, 2026.</div>', demo)
        self.assertEqual(self.data['built_at'], '2026-03-20 15:04')


class SelectionTests(unittest.TestCase):
    as_of = pd.Timestamp('2026-06-30')

    def test_overdue_needs_a_sample_within_a_year_but_none_in_60_days(self):
        days = {'recent':10, 'edge_recent':60, 'overdue':61, 'year':365, 'lapsed':366}
        last = pd.Series({s:self.as_of-pd.Timedelta(days=n) for s, n in days.items()})
        self.assertEqual(overdue(last, self.as_of), [('year', 365), ('overdue', 61)])

    def test_last_sample_ignores_later_samples(self):
        data = pd.DataFrame({'site':['a', 'a'], 'date':pd.to_datetime(['2026-05-01', '2026-07-05'])})
        self.assertEqual(last_samples(data, self.as_of)['a'], pd.Timestamp('2026-05-01'))

    def test_prioritize_red_then_yellow_key_measurements_only(self):
        rows = [{'site':'b', 'target':'ecoli', 'limit_level':'yellow'}, {'site':'b', 'target':'ph', 'limit_level':None},
                {'site':'c', 'target':'water_temperature', 'limit_level':'red'}, {'site':'a', 'target':'conductivity', 'limit_level':'red'},
                {'site':'a', 'target':'dissolved_oxygen', 'limit_level':'yellow'}, {'site':'z', 'target':'ph', 'status':'target_history_older_than_120_days'}]
        self.assertEqual([(r['site'], r['target']) for r in flagged(rows)], [('c', 'water_temperature'), ('a', 'dissolved_oxygen'), ('b', 'ecoli')])

    def test_recent_over_limit_window_and_sides(self):
        limits = {'water_temperature':{'max':16}, 'dissolved_oxygen':{'min':8}, 'ph':{'min':6.5, 'max':8.5}}
        d = lambda n: self.as_of-pd.Timedelta(days=n)
        data = pd.DataFrame([('a', d(90), 'water_temperature', 17), ('a', d(91), 'water_temperature', 17), ('a', d(-1), 'water_temperature', 17),
                             ('a', d(5), 'water_temperature', 16), ('a', d(5), 'dissolved_oxygen', 7.9), ('b', d(5), 'ph', 8.6), ('b', d(0), 'ph', 6.4),
                             ('b', d(1), 'ph', 7), ('b', d(1), 'conductivity', 9999)], columns=['site', 'date', 'target', 'value'])
        got = over_limit(data, limits, self.as_of)
        self.assertEqual(list(zip(got.site, (self.as_of-got.date).dt.days, got.target)),
                         [('b', 0, 'ph'), ('a', 5, 'dissolved_oxygen'), ('b', 5, 'ph'), ('a', 90, 'water_temperature')])


if __name__ == '__main__':unittest.main()
