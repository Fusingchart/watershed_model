"""Build the public static report: the forecast for one issue date plus recent readings, long-term trends, a site map,
site histories and data checks.

Privacy invariant: the output holds only site codes, waterbody names, dates, measurement values, numbers derived
from them, record `globalid`s and per-site sampling locations. Everything is taken from `load_data` outputs and
`Forecaster` rows; the only raw columns read are `RAW_COLUMNS`, and coordinates leave only as parsed numbers.
"""
from pathlib import Path
import argparse
import datetime as dt
import json
import re
import shutil
import pandas as pd
from multitarget_data import ROOT, TARGETS, LEAD_DAYS, RESULT_DELAY_DAYS, MAX_AGE_DAYS, load_data
from app import Forecaster, UNITS
import intervals
import trends

TEMPLATE = ROOT/'site_template'
KEY = ['water_temperature', 'dissolved_oxygen', 'ph', 'ecoli']
ACTIVE_DAYS, OVERDUE_DAYS, RECENT_DAYS, LATEST_READINGS = 365, 60, 90, 10
YEARLY = ['water_temperature', 'dissolved_oxygen', 'ecoli']
RAW_COLUMNS = {'globalid', 'gww_site_code_double', 'longitude', 'latitude'}
# Sampling sites lie in western Washington; anything outside is a typo or an unset (0, 0) location.
LAT_RANGE, LON_RANGE = (46, 49.5), (-124, -120)
BASELINE_TEXT = {'site_seasonal':'the site’s usual reading for that month', 'last_observation':'the site’s last reading',
                 'site_median':'the site’s middle reading', 'global_median':'the middle reading across all sites'}
REASON_TEXT = {'nonempty_extra_columns':'values in unnamed extra columns', 'invalid_site_identifier':'site code is missing or is not 7–12 digits',
               'invalid_or_shifted_metadata':'record creation date is unreadable', 'invalid_date':'sample date is missing or unreadable',
               'sample_after_snapshot':'sample date is after the date of the export'}
SHIFTED = {'nonempty_extra_columns', 'invalid_or_shifted_metadata'}
GUID = re.compile(r'\{?[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}?')
# A cell that failed to parse is shown only if it looks like a number gone wrong; free text could hold anything.
NUMBERISH = re.compile(r'[\d\s.,+\-<>~%eE]{1,24}')


def num(v):
    """Four significant figures, so rebuilds from the same inputs are byte-identical."""
    return None if v is None or pd.isna(v) else float(f'{v:.4g}')


def day(d):
    return str(pd.Timestamp(d).date())


def last_samples(data, as_of):
    """Latest sample date per site, counting only samples dated on or before `as_of`."""
    return data[data.date <= as_of].groupby('site').date.max()


def overdue(last, as_of, active_days=ACTIVE_DAYS, overdue_days=OVERDUE_DAYS):
    """Sites last sampled within `active_days` of `as_of` but more than `overdue_days` before it, longest wait first."""
    days = (pd.Timestamp(as_of)-last).dt.days
    pick = days[(days <= active_days) & (days > overdue_days)]
    return sorted(((s, int(n)) for s, n in pick.items()), key=lambda x:(-x[1], x[0]))


def flagged(rows):
    """Red, then yellow, forecasts of the key measurements."""
    rank = {'red':0, 'yellow':1}
    return sorted((r for r in rows if r['target'] in KEY and r.get('limit_level')),
                  key=lambda r:(rank[r['limit_level']], r['site'], KEY.index(r['target'])))


def over_limit(data, limits, as_of, days=RECENT_DAYS):
    """Readings dated from `days` before `as_of` through `as_of` that are outside a limit, newest first."""
    as_of = pd.Timestamp(as_of)
    d = data[data.date.between(as_of-pd.Timedelta(days=days), as_of) & data.target.isin(list(limits))]
    low = d.target.map(lambda t: limits[t].get('min', float('-inf')))
    high = d.target.map(lambda t: limits[t].get('max', float('inf')))
    return d[(d.value < low) | (d.value > high)].sort_values(['date', 'site', 'target'], ascending=[False, True, True])


def limit_words(limit, target):
    u = f' {UNITS[target]}' if UNITS.get(target) else ''
    if 'min' in limit and 'max' in limit: return f'{limit["min"]:g} to {limit["max"]:g}{u}'
    return f'at least {limit["min"]:g}{u}' if 'min' in limit else f'at most {limit["max"]:g}{u}'


def name_conflicts(data):
    """Site codes recorded under more than one waterbody name, with the number of sample dates under each."""
    d = data.assign(name=data.waterbody.str.strip()).query('name != ""').drop_duplicates(['site', 'date', 'name'])
    counts = d.groupby(['site', 'name']).size()
    return [{'site':s, 'names':[[n, int(c)] for n, c in g.droplevel(0).items()]}
            for s, g in counts.groupby(level=0) if len(g) > 1]


def reason_words(reason):
    """`load_data` reason codes ('a;b;') as one sentence; shifted columns are named once, up front."""
    codes = [c for c in reason.split(';') if c]
    text = '; '.join(REASON_TEXT[c] for c in codes)
    return ('The columns look shifted: ' + text) if SHIFTED & set(codes) else text[0].upper() + text[1:]


def checks(excluded, invalid, globalids):
    """Plain-language list of records and cells the pipeline set aside; `globalids` maps (source, csv_line) to globalid."""
    gid = lambda g: g if GUID.fullmatch(g or '') else ''
    rows = [{'source':r.source, 'line':int(r.csv_line), 'globalid':gid(r.globalid),
             'reason':reason_words(r.reason)} for r in excluded.itertuples()]
    cells = []
    for r in invalid.itertuples():
        spec = TARGETS[r.target]
        bounds = ' to '.join(f'{spec[k]:g}' for k in ('min', 'max') if k in spec)
        cells.append({'source':r.source, 'line':int(r.csv_line), 'globalid':gid(globalids[r.source].get(r.csv_line, '')),
                      'target':spec['label'], 'value':r.value if NUMBERISH.fullmatch(r.value) else None,
                      'reason':f'Not a number, or outside the allowed range ({bounds})' if 'max' in spec else 'Not a number, or below zero'})
    key = lambda x:(x['source'], x['line'])
    return sorted(rows, key=key), sorted(cells, key=key)


def trend_data(data, snapshot):
    """Site trends, per-measurement summaries and yearly shares over a limit, without the comparison-only variants.

    Slope units: '%' for skewed measurements, otherwise the measurement's unit (saturation changes in points).
    Yearly shares cover complete years only: a trend year runs December to November, so a part year would over-weight
    the seasons it has.
    """
    snapshot = pd.Timestamp(snapshot)
    last_full = snapshot.year if snapshot >= pd.Timestamp(snapshot.year, 11, 30) else snapshot.year-1
    sites, anomalies = trends.trends(data)
    summary, yearly = trends.network(sites, anomalies)
    order = [m for m in dict.fromkeys([*KEY, *trends.VARIANTS]) if m in summary and not summary[m]['comparison_only']]
    unit = lambda m: '%' if summary[m]['slope_unit'].startswith('%') else 'points' if m == 'oxygen_saturation' else UNITS.get(m, '')
    rank = {m:i for i, m in enumerate(order)}
    tested = sites[sites.measurement.isin(order)].sort_values(['measurement', 'site'], key=lambda c: c.map(rank) if c.name == 'measurement' else c)
    rows = [{'site':r.site, 'measurement':r.measurement, 'first':int(r.first_year), 'last':int(r.last_year), 'slope':num(r.slope_per_year), 'trend':r.trend}
            for r in tested.itertuples()]
    out = {m:{'label':summary[m]['label'], 'unit':unit(m), 'sites':summary[m]['sites'], 'clear_up':summary[m]['clear_up'],
              'clear_down':summary[m]['clear_down'], 'slope_up':summary[m]['slope_up'], 'slope_down':summary[m]['slope_down'],
              'median_slope':num(summary[m]['median_slope_per_year']), 'sign_p':num(summary[m]['direction_sign_test_p'])} for m in order}
    years = {m:[{'year':int(r.year), 'share':num(r.share_over_limit), 'readings':int(r.readings), 'sites':int(r.sites)}
                for r in yearly[yearly.measurement.eq(m) & yearly.year.le(last_full)].sort_values('year').itertuples()] for m in YEARLY if m in out}
    return rows, out, years, len(tested)


def locations(points):
    """Site -> [lat, lon]: the median of the site's coordinates, ignoring blanks, zeros and points outside the region.

    `points` has site, longitude and latitude columns as text; only parsed numbers reach the output.
    """
    lon, lat = (pd.to_numeric(points[c], errors='coerce') for c in ('longitude', 'latitude'))
    ok = lat.between(*LAT_RANGE) & lon.between(*LON_RANGE)
    med = pd.DataFrame({'site':points.site, 'lat':lat, 'lon':lon})[ok].groupby('site')[['lat', 'lon']].median()
    return {s: [round(float(r.lat), 5), round(float(r.lon), 5)] for s, r in med.iterrows()}


def long_date(d):
    d = pd.Timestamp(d)
    return f'{d:%B} {d.day}, {d.year}'


def build(bacteria, chemistry, snapshot, as_of, output, built_at, demo=False):
    """`built_at` is the UTC build time shown in the footer; it is an input so rebuilds stay byte-identical."""
    as_of = pd.Timestamp(as_of).normalize(); visit = as_of+pd.Timedelta(days=LEAD_DAYS)
    f = Forecaster(bacteria, chemistry, snapshot)
    data, excluded, invalid, _ = load_data(bacteria, chemistry, snapshot)
    # Only these raw columns are read: globalids name the records whose cells failed to parse, and coordinates of the
    # records load_data kept place the sites on the map.
    raw = {s: pd.read_csv(p, usecols=lambda c: c in RAW_COLUMNS, dtype=str).fillna('') for s, p in [('bacteria', bacteria), ('chemistry', chemistry)]}
    globalids = {s: dict(zip(r.index+2, r.globalid)) for s, r in raw.items()}
    kept = [r[~(r.index+2).isin(excluded.csv_line[excluded.source.eq(s)])].rename(columns={'gww_site_code_double':'site'})
            for s, r in raw.items() if {'longitude', 'latitude'} <= set(r)]
    where = locations(pd.concat(kept)[lambda d: d.site.isin(set(data.site))]) if kept else {}
    rows = [r for r in f.rows(visit) if r['target'] in KEY]
    name = lambda s: f.names.get(s, '')

    known = data[data.date <= as_of]
    newest = known.date.max()
    by_site = {}
    for r in rows: by_site.setdefault(r['site'], []).append(r)
    stale = sum(1 for rs in by_site.values() if not any(r['status'] == 'eligible' for r in rs)
                and any(r['status'] == 'target_history_older_than_120_days' for r in rs))

    def forecast(r):
        out = {'site':r['site'], 'target':r['target'], 'ok':r['status'] == 'eligible'}
        if out['ok']:
            out.update(value=num(r['predicted']), low=num(r.get('low')), high=num(r.get('high')), baseline=num(r['baseline']),
                       last=num(r['last_value']), age=r['age_days'], level=r.get('limit_level'), text=r.get('limit_text'))
        else: out['reason'] = r['reason']
        return out

    sites = []
    for s, g in data.groupby('site'):
        sites.append({'id':s, 'name':name(s), 'samples':int(g.date.nunique()), 'first':day(g.date.min()), 'last':day(g.date.max())})
    series = {s: {t: [[day(d), num(v)] for d, v in zip(g.date, g.value)] for t, g in sg.groupby('target')}
              for s, sg in data[data.target.isin(KEY)].groupby('site')}
    recent = over_limit(data, f.limits, as_of)
    bad_rows, bad_cells = checks(excluded, invalid, globalids)
    trend_rows, trend_summary, trend_yearly, trend_tests = trend_data(data, snapshot)
    targets = []
    for t in KEY:
        r = f.evaluation[t]['2025']
        targets.append({'id':t, 'label':TARGETS[t]['label'], 'unit':UNITS.get(t, ''), 'log':TARGETS[t]['transform'] == 'log1p',
                        'limit':{**f.limits[t], 'text':limit_words(f.limits[t], t)} if t in f.limits else None,
                        'status':r['status'], 'improvement':num(r.get('improvement_percent')), 'baseline':BASELINE_TEXT[r['selected_baseline']],
                        'miss':num(r['test']['source_MAE']), 'baseline_miss':num(r['baselines'][r['selected_baseline']]['source_MAE']),
                        'tested':r['counts']['test'], 'coverage':num(f.ranges.get(t, {}).get('coverage_2025_to_april_2026', {}).get('all'))})

    site_data = {
        'as_of':day(as_of), 'visit':day(visit), 'snapshot':day(snapshot), 'built_at':f'{built_at:%Y-%m-%d %H:%M}',
        'lead_days':LEAD_DAYS, 'delay_days':RESULT_DELAY_DAYS,
        'max_age_days':MAX_AGE_DAYS, 'active_days':ACTIVE_DAYS, 'overdue_days':OVERDUE_DAYS, 'recent_days':RECENT_DAYS,
        'latest_readings':LATEST_READINGS, 'newest':day(newest) if pd.notna(newest) else None,
        'newest_age':int((as_of-newest).days) if pd.notna(newest) else None,
        'all_stale':bool(pd.isna(newest) or (visit-newest).days > MAX_AGE_DAYS), 'stale_sites':stale,
        'range_level':intervals.LEVEL, 'yellow_chance':f.yellow,
        # limits.json addresses whoever edits it; that sentence means nothing on the public page.
        'limits_source':' '.join(s for s in re.split(r'(?<=\.)\s+', f.limits_source) if 'this file' not in s),
        'limits':{t:{**v, 'text':limit_words(v, t), 'label':TARGETS[t]['label']} for t, v in f.limits.items()},
        'targets':targets,
        'sites':sites,
        'forecasts':[forecast(r) for r in sorted(rows, key=lambda r:(r['site'], KEY.index(r['target'])))],
        'flagged':[{'site':r['site'], 'target':r['target']} for r in flagged(rows)],
        'overdue':[{'site':s, 'days':n} for s, n in overdue(last_samples(data, as_of), as_of)],
        'over_limit':[{'site':r.site, 'date':day(r.date), 'target':r.target, 'value':num(r.value)} for r in recent.itertuples()],
        'excluded':bad_rows, 'invalid':bad_cells, 'name_conflicts':name_conflicts(data),
        'trend_rules':{'min_years':trends.MIN_YEARS, 'min_span':trends.MIN_SPAN, 'min_seasons':trends.MIN_SEASONS,
                       'min_season_years':trends.MIN_SEASON_YEARS, 'clear_q':trends.CLEAR_Q, 'tests':trend_tests,
                       'ecoli_detection':num(trends.VARIANTS['ecoli'][1])},
        'trend_summary':trend_summary, 'trend_yearly':trend_yearly, 'trends':trend_rows,
        'series':series,
        **({'locations':where} if where else {})}
    output = Path(output); output.mkdir(parents=True, exist_ok=True)
    for p in sorted(TEMPLATE.iterdir()): shutil.copyfile(p, output/p.name)
    banner = (f'<div class="demo">Demonstration built from the {long_date(snapshot)} data export. '
              f'Forecasts are shown as of {long_date(as_of)}.</div>') if demo else ''
    page = (TEMPLATE/'index.html').read_text()
    (output/'index.html').write_text(page.replace('<!--robots-->', '<meta name="robots" content="noindex">' if demo else '')
                                         .replace('<!--banner-->', banner))
    (output/'data.js').write_text(dump(site_data))
    return site_data


def dump(d):
    """`window.SITE_DATA` with one list item or mapping entry per line, so weekly rebuilds diff line by line."""
    j = lambda v: json.dumps(v, sort_keys=True)
    def block(v):
        if isinstance(v, list): return '[' + ''.join(f'\n {j(x)},' for x in v).rstrip(',') + '\n]' if v else '[]'
        if isinstance(v, dict) and v: return '{' + ''.join(f'\n {j(k)}: {j(x)},' for k, x in v.items()).rstrip(',') + '\n}'
        return j(v)
    return 'window.SITE_DATA = {\n' + ',\n'.join(f'{j(k)}: {block(v)}' for k, v in d.items()) + '\n};\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--bacteria', default=str(ROOT/'data/raw/MasterBactSurvey4_13_26.csv'))
    ap.add_argument('--chemistry', default=str(ROOT/'data/raw/MasterChemSurvey4_13_26.csv'))
    ap.add_argument('--snapshot-date', default='2026-04-13')
    ap.add_argument('--as-of', default=str(dt.date.today()), help='forecast issue date; the visit date is seven days later')
    ap.add_argument('--output', default=str(ROOT/'site'))
    ap.add_argument('--built-at', default=None, help='build time shown in the footer (UTC unless it names a zone); default now')
    ap.add_argument('--demo', action='store_true', help='mark every page as a demonstration and ask search engines not to index it')
    a = ap.parse_args()
    built = pd.Timestamp(a.built_at) if a.built_at else pd.Timestamp.now(tz='UTC')
    built = built.tz_localize('UTC') if built.tzinfo is None else built.tz_convert('UTC')
    d = build(a.bacteria, a.chemistry, a.snapshot_date, a.as_of, a.output, built, a.demo)
    ok = sum(r['ok'] for r in d['forecasts'])
    print(f'Wrote {a.output}: {ok} forecasts for visits on {d["visit"]}, newest sample {d["newest"]}, '
          f'{len(d["flagged"])} red or yellow, {len(d["overdue"])} overdue, {len(d["over_limit"])} recent readings over a limit.')


if __name__ == '__main__':main()
