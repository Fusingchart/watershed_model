import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo
import pandas as pd
import feed
from multitarget_data import TARGETS, load_data

UTC = ZoneInfo('UTC')
TOKEN = 'secret-token-123'
PASSWORD = 'secret-password-456'
GENERATED = 'generated-token-789'
ARCGIS_ENV = {k: '' for k in ['ARCGIS_TOKEN', 'ARCGIS_USERNAME', 'ARCGIS_PASSWORD', 'ARCGIS_PORTAL', 'BACTERIA_LAYER_URL', 'CHEMISTRY_LAYER_URL']}


def ms(*args):
    return int(datetime(*args, tzinfo=timezone.utc).timestamp()*1000)


def fields(source, drop=(), extra=()):
    names = feed.REQUIRED + [s['column'] for s in TARGETS.values() if s['source'] == source] + list(extra)
    types = {'sample_date_time': 'esriFieldTypeDate', 'CreationDate': 'esriFieldTypeDate', 'gww_site_code_double': 'esriFieldTypeDouble'}
    return [{'name': 'objectid', 'type': 'esriFieldTypeOID'}] + [{'name': n, 'type': types.get(n, 'esriFieldTypeString')} for n in names if n not in drop]


def feature(oid, site, sample, values, xy=(-122.3, 47.7)):
    a = {'objectid': oid, 'globalid': f'{{g-{oid}}}', 'gww_site_code_double': site, 'sample_date_time': sample,
         'CreationDate': ms(2026, 4, 13, 22, 5, 2) + 818, 'waterbody': 'Test Creek', **values}
    return {'attributes': a, **({'geometry': {'x': xy[0], 'y': xy[1]}} if xy else {})}


class Fake(BaseHTTPRequestHandler):
    """Layers by path, optionally requiring a token; serves at most `cap` features per query page, like
    maxRecordCount. POST to .../sharing/rest/generateToken checks `accounts`."""
    layers, requests, cap, accounts = {}, [], 1000, {}

    def do_POST(self):
        params = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers['Content-Length'])).decode()))
        Fake.requests.append((self.path, params, self.headers['Referer']))
        if self.path.endswith('/sharing/rest/generateToken') and Fake.accounts.get(params['username']) == params['password']:
            self.reply({'token': GENERATED, 'expires': 0, 'ssl': True})
        else:
            self.reply({'error': {'code': 400, 'message': 'Unable to generate token.', 'details': ['Invalid username or password.']}})

    def do_GET(self):
        path, _, q = self.path.partition('?')
        params = dict(urllib.parse.parse_qsl(q))
        Fake.requests.append((path, params, self.headers['Referer']))
        layer = Fake.layers[path.removesuffix('/query')]
        if 'error' in layer:
            body = {'error': layer['error']}
        elif layer.get('token') and params.get('token') != layer['token']:
            body = {'error': {'code': 499, 'message': 'Token Required'}}
        elif not path.endswith('/query'):
            body = {'objectIdField': 'objectid', 'fields': layer['fields']}
        else:
            start, n = int(params['resultOffset']), min(int(params['resultRecordCount']), Fake.cap)
            body = {'fields': layer['fields'], 'features': layer['features'][start:start+n]}
            if start+n < len(layer['features']) or layer.get('always_exceeded'):
                body['exceededTransferLimit'] = True
        self.reply(body)

    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class FeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Fake.layers, Fake.requests, Fake.cap, Fake.accounts = {}, [], 1000, {'volunteer': PASSWORD}

    def layer(self, name, **layer):
        Fake.layers[f'/arcgis/rest/services/{name}/FeatureServer/0'] = layer
        return f'{self.base}/arcgis/rest/services/{name}/FeatureServer/0'

    def test_pages_until_transfer_limit_clears(self):
        url = self.layer('Paged', fields=fields('bacteria'), features=[feature(i, 5303391., None, {}) for i in range(1, 6)])
        _, got = feed.fetch_layer(url, TOKEN, page_size=2)
        self.assertEqual([f['attributes']['objectid'] for f in got], [1, 2, 3, 4, 5])
        queries = [p for path, p, _ in Fake.requests if path.endswith('/query')]
        self.assertEqual([q['resultOffset'] for q in queries], ['0', '2', '4'])
        self.assertTrue(all(q['orderByFields'] == 'objectid ASC' and q['outSR'] == '4326' and q['token'] == TOKEN for q in queries))
        self.assertEqual(Fake.requests[0][1]['token'], TOKEN)

    def test_server_cap_below_page_size_skips_nothing_and_empty_page_stops(self):
        Fake.cap = 2
        url = self.layer('Capped', fields=fields('bacteria'), always_exceeded=True,
                         features=[feature(i, 5303391., None, {}) for i in range(1, 6)])
        _, got = feed.fetch_layer(url, page_size=1000)
        self.assertEqual([f['attributes']['objectid'] for f in got], [1, 2, 3, 4, 5])
        self.assertNotIn('token', Fake.requests[-1][1])

    def test_error_json_raises(self):
        url = self.layer('Denied', error={'code': 498, 'message': 'Invalid token.', 'details': []})
        with self.assertRaisesRegex(feed.ArcGISError, '498: Invalid token'):
            feed.fetch_layer(url, TOKEN)

    def test_values_match_export_text(self):
        f = feature(1, 5303391., ms(2025, 1, 29, 20, 30), {'Average_e_coli': 33.5, 'Average_coliform': None})
        _, rows, newest = feed.table(fields('bacteria'), [f, feature(2, 53033100., ms(2025, 3, 4, 7, 5), {}, xy=None)], 'bacteria', UTC)
        self.assertEqual(rows[0]['sample_date_time'], '1/29/2025 20:30:00.000')
        self.assertEqual(rows[0]['CreationDate'], '4/13/2026 22:05:02.818')
        self.assertEqual(rows[1]['sample_date_time'], '3/4/2025 7:05:00.000')
        self.assertEqual(newest, '3/4/2025 7:05:00.000')
        self.assertEqual((rows[0]['gww_site_code_double'], rows[1]['gww_site_code_double']), ('5303391', '53033100'))
        self.assertEqual((rows[0]['Average_e_coli'], rows[0]['Average_coliform']), ('33.5', ''))
        self.assertEqual((rows[0]['longitude'], rows[0]['latitude']), ('-122.3', '47.7'))
        self.assertEqual((rows[1]['longitude'], rows[1]['latitude']), ('', ''))
        _, local, _ = feed.table(fields('bacteria'), [f], 'bacteria', ZoneInfo('America/Los_Angeles'))
        self.assertEqual(local[0]['sample_date_time'], '1/29/2025 12:30:00.000')

    def test_missing_required_column_raises(self):
        with self.assertRaisesRegex(ValueError, 'missing required columns: gww_site_code_double, Nitrate'):
            feed.table(fields('chemistry', drop=('gww_site_code_double', 'Nitrate')), [], 'chemistry', UTC)

    def test_missing_layer_url_exits_naming_variable(self):
        with mock.patch.dict(os.environ, ARCGIS_ENV), \
             self.assertRaisesRegex(SystemExit, 'BACTERIA_LAYER_URL'):
            feed.main([])

    def test_cli_output_loads_without_token_on_disk(self):
        bact = self.layer('Bact', fields=fields('bacteria'), token=TOKEN, features=[
            feature(1, 5303391., ms(2025, 1, 29, 20, 30), {'Average_e_coli': '12', 'Average_coliform': '40'}),
            feature(2, 5303391., ms(2025, 2, 26, 19, 0), {'Average_e_coli': 7.0, 'Average_coliform': None})])
        chem = self.layer('Chem', fields=fields('chemistry'), token=TOKEN, features=[
            feature(1, 53033100., ms(2025, 1, 22, 0, 3), {'water_temperature': 6.5, 'ph_standard_units': 7.1}),
            feature(2, 53033100., ms(2025, 2, 20, 18, 0), {'water_temperature': 7.25}),
            feature(3, 53033100., None, {'water_temperature': 8.0})])
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {**ARCGIS_ENV, 'ARCGIS_TOKEN': TOKEN}), \
             contextlib.redirect_stdout(io.StringIO()):
            feed.main(['--bacteria-url', bact, '--chemistry-url', chem, '--out-dir', d])
            out = Path(d)
            for f in out.iterdir():
                self.assertNotIn(TOKEN, f.read_text(encoding='utf-8-sig'))
            data, excluded, invalid, _ = load_data(out/'bacteria_latest.csv', out/'chemistry_latest.csv', '2026-04-13')
            manifest = json.loads((out/'feed_manifest.json').read_text())
        self.assertEqual(len(data), 6)
        self.assertEqual(set(data.site), {'5303391', '53033100'})
        self.assertEqual((len(excluded), len(invalid)), (1, 0))
        self.assertEqual(data.loc[data.target.eq('water_temperature')].date.tolist(), list(pd.to_datetime(['2025-01-22', '2025-02-20'])))
        layers = manifest['layers']
        self.assertEqual((layers['bacteria']['records'], layers['chemistry']['records']), (2, 3))
        self.assertEqual(layers['chemistry']['newest_sample_date_time'], '2/20/2025 18:00:00.000')
        self.assertEqual((layers['bacteria']['url'], layers['bacteria']['timezone']), (bact, 'UTC'))
        self.assertTrue(manifest['fetched_at'].endswith('+00:00'))

    def run_main(self, args, **env):
        """Exit code (or exit message) and printed output of a CLI run that ends in sys.exit."""
        out = io.StringIO()
        with mock.patch.dict(os.environ, {**ARCGIS_ENV, **env}), contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            feed.main(args)
        return stop.exception.code, out.getvalue()

    def check_layers(self, token=None, chemistry_drop=()):
        bact = self.layer('CheckBact', token=token, fields=fields('bacteria', extra=['enter_access_code', 'Record_Submited_by', 'Creator']), features=[
            feature(1, 5303391., ms(2025, 1, 29, 20, 30), {}), feature(2, 5303391., ms(2025, 6, 3, 18, 0), {}),
            feature(3, 53033100., None, {}, xy=None)])
        chem = self.layer('CheckChem', token=token, fields=fields('chemistry', drop=chemistry_drop), features=[feature(1, 53033100., ms(2025, 2, 20, 18, 0), {})])
        return ['--check', '--bacteria-url', bact, '--chemistry-url', chem]

    def test_username_and_password_become_a_token_sent_with_every_request(self):
        portal = f'{self.base}/portal/'
        self.assertEqual(feed.generate_token('volunteer', PASSWORD, portal), GENERATED)
        path, params, referer = Fake.requests[-1]
        self.assertEqual(path, '/portal/sharing/rest/generateToken')
        self.assertEqual({k: params[k] for k in ['client', 'referer', 'expiration', 'f']},
                         {'client': 'referer', 'referer': feed.REFERER, 'expiration': '60', 'f': 'json'})
        Fake.requests.clear()
        code, out = self.run_main(self.check_layers(token=GENERATED), ARCGIS_USERNAME='volunteer', ARCGIS_PASSWORD=PASSWORD, ARCGIS_PORTAL=portal)
        self.assertEqual(code, 0)
        gets = [(p, r) for path, p, r in Fake.requests if 'FeatureServer' in path]
        self.assertTrue(gets and all(p['token'] == GENERATED and r == feed.REFERER for p, r in gets))
        self.assertNotIn(PASSWORD, json.dumps(gets))
        self.assertNotIn(GENERATED, out)
        self.assertNotIn(PASSWORD, out)

    def test_rejected_password_gives_clear_message(self):
        with self.assertRaisesRegex(feed.ArcGISError, 'ArcGIS rejected the username or password'):
            feed.generate_token('volunteer', 'wrong-pass', self.base)
        code, _ = self.run_main(self.check_layers(), ARCGIS_USERNAME='volunteer', ARCGIS_PASSWORD='wrong-pass', ARCGIS_PORTAL=self.base)
        self.assertIn('ArcGIS rejected the username or password', code)
        self.assertNotIn('wrong-pass', code)
        self.assertEqual(self.run_main(self.check_layers(), ARCGIS_USERNAME='volunteer')[0][:40], 'Set both ARCGIS_USERNAME and ARCGIS_PASS')

    def test_check_reports_ready_layers_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = self.run_main(self.check_layers() + ['--out-dir', d])
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(code, 0)
        bacteria = out.split('\n\n')[0]
        for line in ['Reachable: yes', 'Records: 3', 'Sample dates: January 29, 2025 to June 3, 2025', 'Distinct sites: 2',
                     'Records with map coordinates: 2 of 3', 'Required columns: all present',
                     'Personal-detail columns: enter_access_code, Record_Submited_by, Creator. They stay in the local data folder and are never published.']:
            self.assertIn(line, bacteria)
        self.assertIn('Sample dates: February 20, 2025 to February 20, 2025', out)
        self.assertIn('Result: both layers are ready', out)

    def test_check_fails_on_unreachable_layer_or_missing_columns(self):
        args = self.check_layers(chemistry_drop=('Nitrate',))
        Fake.layers['/arcgis/rest/services/CheckBact/FeatureServer/0'] = {'error': {'code': 498, 'message': 'Invalid token.'}}
        code, out = self.run_main(args, ARCGIS_TOKEN=TOKEN)
        self.assertEqual(code, 1)
        self.assertIn('Reachable: NO (ArcGIS error 498: Invalid token.)', out)
        self.assertIn('Required columns: MISSING Nitrate', out)
        self.assertIn('Result: fix the problems marked above', out)
        self.assertNotIn(TOKEN, out)


if __name__ == '__main__':
    unittest.main()
