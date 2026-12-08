"""Pull the council's Survey123 feature layers through the ArcGIS REST API into export-format CSVs.

Output columns and value formats match the Survey123 CSV exports in `data/raw/`, so `load_data`
reads `bacteria_latest.csv` and `chemistry_latest.csv` unchanged. Date fields arrive as epoch
milliseconds and are written as `1/29/2025 20:30:00.000` in `--timezone` (default UTC: the exports
show sampling hours like 20:30, which is 12:30 Pacific). Point geometry adds `longitude`/`latitude`.

ASSUMPTION, unverified: the layers' field names and coded-value domains (REST returns codes, the
export may show labels) match the export. Check both against the real layers once access exists.
Required columns are validated so a schema change fails loudly. The token is never written to disk.
"""
import argparse
import csv
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from multitarget_data import ROOT, TARGETS

REQUIRED = ['globalid', 'gww_site_code_double', 'sample_date_time', 'CreationDate', 'waterbody']
LAYER_URL = re.compile(r'https?://\S+/FeatureServer/\d+')
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class ArcGISError(RuntimeError):
    pass


def get_json(url, params):
    """ArcGIS reports failures as HTTP 200 with an `error` object."""
    with urllib.request.urlopen(f'{url}?{urllib.parse.urlencode(params)}', timeout=120) as r:
        body = json.load(r)
    if 'error' in body:
        e = body['error']
        raise ArcGISError(f"ArcGIS error {e.get('code')}: {e.get('message')} {e.get('details') or ''}".strip())
    return body


def fetch_layer(url, token=None, page_size=1000):
    """Return the layer's field definitions and all features in object-id order."""
    auth = {'token': token} if token else {}
    info = get_json(url, {'f': 'json', **auth})
    features = []
    while True:
        page = get_json(url + '/query', {'where': '1=1', 'outFields': '*', 'returnGeometry': 'true', 'outSR': 4326,
            'f': 'json', 'orderByFields': f"{info['objectIdField']} ASC", 'resultOffset': len(features),
            'resultRecordCount': page_size, **auth})
        # Advance by records received: the server may cap a page below page_size.
        features += page['features']
        if not page['features'] or not page.get('exceededTransferLimit'):
            return info['fields'], features


def export_date(ms, tz):
    d = (EPOCH + timedelta(milliseconds=ms)).astimezone(tz)
    return f'{d.month}/{d.day}/{d.year} {d.hour}:{d:%M:%S}.{d.microsecond // 1000:03d}'


def text(v):
    """Export text: nulls blank, whole doubles without `.0` (site codes are stored as doubles)."""
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def check_columns(names, source):
    need = REQUIRED + [s['column'] for s in TARGETS.values() if s['source'] == source]
    missing = [c for c in need if c not in names]
    if missing:
        raise ValueError(f'{source} layer is missing required columns: {", ".join(missing)}')


def table(fields, features, source, tz):
    """Rows of export text in layer field order plus longitude/latitude, and the newest sample time."""
    names = [f['name'] for f in fields]
    check_columns(names, source)
    dates = {f['name'] for f in fields if f['type'] == 'esriFieldTypeDate'}
    rows = []
    for feature in features:
        a, g = feature['attributes'], feature.get('geometry') or {}
        row = {k: export_date(v, tz) if k in dates and v is not None else text(v) for k, v in a.items()}
        row['longitude'], row['latitude'] = text(g.get('x')), text(g.get('y'))
        rows.append(row)
    times = [f['attributes']['sample_date_time'] for f in features if f['attributes'].get('sample_date_time') is not None]
    return names + ['longitude', 'latitude'], rows, export_date(max(times), tz) if times else None


def write_csv(path, columns, rows):
    # BOM and CRLF line endings like the exports; pandas strips the BOM.
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, columns, restval='')
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--bacteria-url', default=os.environ.get('BACTERIA_LAYER_URL'))
    ap.add_argument('--chemistry-url', default=os.environ.get('CHEMISTRY_LAYER_URL'))
    ap.add_argument('--token', default=os.environ.get('ARCGIS_TOKEN'))
    ap.add_argument('--out-dir', default=str(ROOT/'data/raw'))
    ap.add_argument('--timezone', default='UTC', help='Zone the exports use for date fields')
    args = ap.parse_args(argv)
    urls = {'bacteria': (args.bacteria_url, 'BACTERIA_LAYER_URL', '--bacteria-url'),
            'chemistry': (args.chemistry_url, 'CHEMISTRY_LAYER_URL', '--chemistry-url')}
    for url, var, flag in urls.values():
        if not url:
            sys.exit(f'Set {var} (or pass {flag}) to the Survey123 layer URL ending in /FeatureServer/<n>.')
        if not LAYER_URL.fullmatch(url.rstrip('/')):
            sys.exit(f'{var} must be a layer URL ending in /FeatureServer/<n>, without query parameters.')
    tz = ZoneInfo(args.timezone)
    fetched_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    # Fetch and validate both layers before writing either file.
    tables = {s: (u.rstrip('/'), *table(*fetch_layer(u.rstrip('/'), args.token), s, tz)) for s, (u, _, _) in urls.items()}
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {'fetched_at': fetched_at, 'layers': {}}
    for source, (url, columns, rows, newest) in tables.items():
        write_csv(out/f'{source}_latest.csv', columns, rows)
        manifest['layers'][source] = {'url': url, 'file': f'{source}_latest.csv', 'records': len(rows),
                                      'newest_sample_date_time': newest, 'timezone': args.timezone}
    (out/'feed_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f"{out}: " + ', '.join(f"{s} {m['records']} records, newest {m['newest_sample_date_time']}" for s, m in manifest['layers'].items()))


if __name__ == '__main__':main()
