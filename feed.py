"""Pull the council's Survey123 feature layers through the ArcGIS REST API into export-format CSVs.

Output columns and value formats match the Survey123 CSV exports in `data/raw/`, so `load_data`
reads `bacteria_latest.csv` and `chemistry_latest.csv` unchanged. Date fields arrive as epoch
milliseconds and are written as `1/29/2025 20:30:00.000` in `--timezone` (default UTC: the exports
show sampling hours like 20:30, which is 12:30 Pacific). Point geometry adds `longitude`/`latitude`.

Credentials: `ARCGIS_TOKEN` (token or API key), or `ARCGIS_USERNAME` + `ARCGIS_PASSWORD`, exchanged
at `ARCGIS_PORTAL` (default ArcGIS Online) for a 60-minute token bound to the REFERER header that
every request sends. Neither password nor token is ever printed or written to disk.
`--check` fetches both layers and prints a plain-language readiness report without writing files.

ASSUMPTION, unverified: the layers' field names and coded-value domains (REST returns codes, the
export may show labels) match the export. Check both against the real layers once access exists.
Required columns are validated so a schema change fails loudly.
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
PERSONAL = re.compile(r'access_code|email|submit|creator|editor|name', re.I)
PORTAL = REFERER = 'https://www.arcgis.com'
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class ArcGISError(RuntimeError):
    pass


def arcgis_json(url, params, post=False):
    """ArcGIS reports failures as HTTP 200 with an `error` object."""
    data = urllib.parse.urlencode(params)
    request = urllib.request.Request(url if post else f'{url}?{data}', data.encode() if post else None, {'Referer': REFERER})
    with urllib.request.urlopen(request, timeout=120) as r:
        body = json.load(r)
    if 'error' in body:
        e = body['error']
        raise ArcGISError(f"ArcGIS error {e.get('code')}: {e.get('message')} {' '.join(e.get('details') or [])}".strip())
    return body


def generate_token(username, password, portal=PORTAL):
    """POST keeps the password out of URLs and server logs."""
    try:
        return arcgis_json(portal.rstrip('/') + '/sharing/rest/generateToken', {'username': username, 'password': password,
            'client': 'referer', 'referer': REFERER, 'expiration': 60, 'f': 'json'}, post=True)['token']
    except ArcGISError as e:
        raise ArcGISError(f'ArcGIS rejected the username or password ({e}).') from None


def fetch_layer(url, token=None, page_size=1000):
    """Return the layer's field definitions and all features in object-id order."""
    auth = {'token': token} if token else {}
    info = arcgis_json(url, {'f': 'json', **auth})
    features = []
    while True:
        page = arcgis_json(url + '/query', {'where': '1=1', 'outFields': '*', 'returnGeometry': 'true', 'outSR': 4326,
            'f': 'json', 'orderByFields': f"{info['objectIdField']} ASC", 'resultOffset': len(features),
            'resultRecordCount': page_size, **auth})
        # Advance by records received: the server may cap a page below page_size.
        features += page['features']
        if not page['features'] or not page.get('exceededTransferLimit'):
            return info['fields'], features


def local_time(ms, tz):
    return (EPOCH + timedelta(milliseconds=ms)).astimezone(tz)


def export_date(ms, tz):
    d = local_time(ms, tz)
    return f'{d.month}/{d.day}/{d.year} {d.hour}:{d:%M:%S}.{d.microsecond // 1000:03d}'


def text(v):
    """Export text: nulls blank, whole doubles without `.0` (site codes are stored as doubles)."""
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def missing_columns(names, source):
    need = REQUIRED + [s['column'] for s in TARGETS.values() if s['source'] == source]
    return [c for c in need if c not in names]


def table(fields, features, source, tz):
    """Rows of export text in layer field order plus longitude/latitude, and the newest sample time."""
    names = [f['name'] for f in fields]
    if missing := missing_columns(names, source):
        raise ValueError(f'{source} layer is missing required columns: {", ".join(missing)}')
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


def plain_date(ms, tz):
    d = local_time(ms, tz)
    return f'{d:%B} {d.day}, {d.year}'


def check_layer(source, url, token, tz):
    """Plain-language report lines for one layer, and whether the feed can use it."""
    lines = [f'{source.capitalize()} layer: {url}']
    try:
        fields, features = fetch_layer(url, token)
    except (ArcGISError, OSError, ValueError) as e:
        return lines + [f'  Reachable: NO ({e})'], False
    names = [f['name'] for f in fields]
    attributes = [f['attributes'] for f in features]
    times = [a['sample_date_time'] for a in attributes if a.get('sample_date_time') is not None]
    sites = {a['gww_site_code_double'] for a in attributes if a.get('gww_site_code_double') is not None}
    located = sum((f.get('geometry') or {}).get('x') is not None for f in features)
    missing = missing_columns(names, source)
    personal = [n for n in names if PERSONAL.search(n)]
    lines += ['  Reachable: yes', f'  Records: {len(features)}',
              f'  Sample dates: {plain_date(min(times), tz)} to {plain_date(max(times), tz)}' if times else '  Sample dates: none recorded',
              f'  Distinct sites: {len(sites)}', f'  Records with map coordinates: {located} of {len(features)}',
              f'  Required columns: MISSING {", ".join(missing)}' if missing else '  Required columns: all present']
    if personal:
        lines.append(f'  Personal-detail columns: {", ".join(personal)}. They stay in the local data folder and are never published.')
    return lines, not missing


def credentials(args):
    """Token or API key as given, else one generated from username and password, else none (public layers)."""
    if args.token:
        return args.token
    if bool(args.username) != bool(args.password):
        sys.exit('Set both ARCGIS_USERNAME and ARCGIS_PASSWORD (or --username and --password), or neither.')
    if not args.username:
        return None
    try:
        return generate_token(args.username, args.password, args.portal)
    except ArcGISError as e:
        sys.exit(str(e))
    except OSError as e:
        sys.exit(f'Could not reach the ArcGIS portal {args.portal}: {e}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--bacteria-url', default=os.environ.get('BACTERIA_LAYER_URL'))
    ap.add_argument('--chemistry-url', default=os.environ.get('CHEMISTRY_LAYER_URL'))
    ap.add_argument('--token', default=os.environ.get('ARCGIS_TOKEN'), help='Token or API key')
    ap.add_argument('--username', default=os.environ.get('ARCGIS_USERNAME'))
    ap.add_argument('--password', default=os.environ.get('ARCGIS_PASSWORD'))
    ap.add_argument('--portal', default=os.environ.get('ARCGIS_PORTAL') or PORTAL, help='ArcGIS Enterprise portal URL')
    ap.add_argument('--out-dir', default=str(ROOT/'data/raw'))
    ap.add_argument('--timezone', default='UTC', help='Zone the exports use for date fields')
    ap.add_argument('--check', action='store_true', help='Fetch both layers, print a readiness report, write nothing')
    args = ap.parse_args(argv)
    urls = {'bacteria': (args.bacteria_url, 'BACTERIA_LAYER_URL', '--bacteria-url'),
            'chemistry': (args.chemistry_url, 'CHEMISTRY_LAYER_URL', '--chemistry-url')}
    for url, var, flag in urls.values():
        if not url:
            sys.exit(f'Set {var} (or pass {flag}) to the Survey123 layer URL ending in /FeatureServer/<n>.')
        if not LAYER_URL.fullmatch(url.rstrip('/')):
            sys.exit(f'{var} must be a layer URL ending in /FeatureServer/<n>, without query parameters.')
    urls = {s: u.rstrip('/') for s, (u, _, _) in urls.items()}
    tz, token = ZoneInfo(args.timezone), credentials(args)
    if args.check:
        reports = [check_layer(s, u, token, tz) for s, u in urls.items()]
        ok = all(passed for _, passed in reports)
        print('\n\n'.join('\n'.join(lines) for lines, _ in reports))
        print('\nResult: ' + ('both layers are ready for the feed.' if ok else 'fix the problems marked above before using the feed.'))
        sys.exit(0 if ok else 1)
    fetched_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    # Fetch and validate both layers before writing either file.
    tables = {s: (u, *table(*fetch_layer(u, token), s, tz)) for s, u in urls.items()}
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
