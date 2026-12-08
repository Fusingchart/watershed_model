"""Long-term trends per site and across the network: seasonal Kendall test with Sen's slope.

Rules, fixed before any trend was computed:
- Seasons: winter (Dec-Feb, December counted with the following year), spring, summer, autumn.
  Each site/measurement is reduced to one median per year and season, so frequent sampling in one
  year does not outweigh other years.
- A site/measurement is tested only with at least 5 distinct years, a first-to-last span of at least
  5 years, and at least 3 seasons that each have data in 3 or more years.
- Test: seasonal Kendall (Hirsch, Slack & Smith 1982) with the tie-corrected variance, seasons treated
  as independent. Slope: seasonal Sen slope, the median of all within-season pairwise slopes, per year.
  Skewed measurements (log transform in targets.json) are tested on log(1 + value), and their slope is
  reported as percent change per year.
- Many site/measurement pairs are tested, so p-values are adjusted with Benjamini-Hochberg across all of
  them. A "clear" trend has adjusted q < 0.1; anything else is "no clear trend".
- Network view: (a) how many qualifying sites trend up or down, with a two-sided sign test on the
  slope directions; (b) a yearly anomaly at the same long-record sites: each reading minus its
  site/season median, then the median anomaly per year. The anomaly removes most of the effect of
  which sites happened to be sampled in a given year.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm, binomtest
from multitarget_data import ROOT, TARGETS, load_data, transform
from multitarget_model import save_json

OUT = ROOT/'results/trends'
# name -> (measurement, censor values below this to 0 before testing)
# E. coli sample volumes rose from 1 mL to 2-3 mL over the years, which turns many former zero counts into small
# nonzero values. Values below one colony on a 1 mL plate averaged over three plates (33.3 per 100 mL) are therefore
# treated as one tied "below detection" value. This rule was added after the first run showed the volume change;
# the uncensored result is kept as `ecoli_uncensored` for comparison and is not part of the main results.
VARIANTS = {**{t:(t, None) for t in ['water_temperature', 'dissolved_oxygen', 'oxygen_saturation', 'ph', 'conductivity',
                                      'alkalinity', 'hardness', 'turbidity_legacy']},
            'ecoli':('ecoli', 100/3), 'ecoli_uncensored':('ecoli', None)}
SENSITIVITY = {'ecoli_uncensored':'ecoli'}
MIN_YEARS, MIN_SPAN, MIN_SEASONS, MIN_SEASON_YEARS = 5, 5, 3, 3
CLEAR_Q = .1
LIMITS = {k:v for k, v in json.loads((ROOT/'limits.json').read_text()).items() if not k.startswith('_')}
SEASON_NAMES = ['winter', 'spring', 'summer', 'autumn']


def season_year(dates):
    d = pd.DatetimeIndex(dates)
    return pd.DataFrame({'season':(d.month % 12) // 3, 'year':d.year + (d.month == 12)})


def kendall_s(x):
    """Mann-Kendall S and tie-corrected variance for values in time order."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    s = float(np.sign(x[None, :] - x[:, None])[np.triu_indices(n, 1)].sum())
    ties = np.unique(x, return_counts=True)[1]
    var = (n*(n-1)*(2*n+5) - (ties*(ties-1)*(2*ties+5)).sum()) / 18
    return s, float(var)


def seasonal_kendall(table):
    """table: one row per (season, year) with `value`. Returns S, variance, two-sided p and Sen slope per year."""
    s = var = 0.
    slopes = []
    for _, g in table.sort_values('year').groupby('season'):
        if len(g) < 2: continue
        gs, gv = kendall_s(g.value)
        s += gs; var += gv
        i, j = np.triu_indices(len(g), 1)
        y, v = g.year.to_numpy(float), g.value.to_numpy(float)
        slopes.append((v[j]-v[i])/(y[j]-y[i]))
    z = (s - np.sign(s))/np.sqrt(var) if var > 0 else 0.
    return {'S':s, 'variance':var, 'p':float(2*norm.sf(abs(z))), 'slope':float(np.median(np.concatenate(slopes))) if slopes else 0.}


def qualifies(table):
    years = table.year.unique()
    per_season = table.groupby('season').year.nunique()
    return len(years) >= MIN_YEARS and years.max()-years.min() >= MIN_SPAN and (per_season >= MIN_SEASON_YEARS).sum() >= MIN_SEASONS


def bh(p):
    """Benjamini-Hochberg adjusted p-values."""
    p = np.asarray(p, dtype=float)
    order = np.argsort(p)
    q = p[order]*len(p)/np.arange(1, len(p)+1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty_like(q); out[order] = np.minimum(q, 1)
    return out


def site_tables(data, target, censor=None):
    d = data[data.target.eq(target)]
    d = pd.concat([d.reset_index(drop=True), season_year(d.date)], axis=1)
    value = d.value.where(d.value >= censor, 0.) if censor else d.value
    d['value_t'] = transform(value, TARGETS[target])
    return d


def trends(data):
    rows, anomalies = [], []
    for name, (target, censor) in VARIANTS.items():
        spec = TARGETS[target]
        d = site_tables(data, target, censor)
        for site, g in d.groupby('site'):
            table = g.groupby(['season','year'], as_index=False).value_t.median().rename(columns={'value_t':'value'})
            if not qualifies(table): continue
            r = seasonal_kendall(table)
            log = spec['transform'] == 'log1p'
            rows.append({'site':site, 'waterbody':g.waterbody.str.strip().mode().iloc[0], 'measurement':name, 'label':spec['label'],
                         'first_year':int(table.year.min()), 'last_year':int(table.year.max()), 'years':int(table.year.nunique()),
                         'samples':len(g), 'S':r['S'], 'p':r['p'], 'slope_per_year':float(np.expm1(r['slope'])*100) if log else r['slope'],
                         'slope_unit':'% per year' if log else 'per year'})
            # Anomaly against the site's own season median, in the scale the test used.
            med = g.groupby('season').value_t.transform('median')
            lim = LIMITS.get(target, {})
            over = (g.value > lim.get('max', np.inf)) | (g.value < lim.get('min', -np.inf))
            anomalies.append(pd.DataFrame({'measurement':name, 'site':site, 'year':g.year, 'anomaly':g.value_t-med, 'over_limit':over}))
    sites = pd.DataFrame(rows, columns=['site','waterbody','measurement','label','first_year','last_year','years','samples','S','p','slope_per_year','slope_unit'])
    main = ~sites.measurement.isin(list(SENSITIVITY))
    sites.loc[main, 'q'] = bh(sites.p[main])
    for alt, primary in SENSITIVITY.items():
        # The comparison run is adjusted as if it had replaced its primary measurement in the family of tests.
        family = main & sites.measurement.ne(primary) | sites.measurement.eq(alt)
        sites.loc[sites.measurement.eq(alt), 'q'] = bh(sites.p[family])[sites.measurement[family].eq(alt).to_numpy()]
    # Direction follows the test statistic; with heavily tied data the Sen slope can be exactly zero.
    sites['trend'] = np.where(sites.q >= CLEAR_Q, 'no clear trend', np.where(sites.S > 0, 'up', 'down'))
    anomalies = pd.concat(anomalies, ignore_index=True) if anomalies else pd.DataFrame(columns=['measurement','site','year','anomaly','over_limit'])
    return sites.sort_values(['measurement','site']).reset_index(drop=True), anomalies


def network(sites, anomalies):
    summary, yearly = {}, []
    for target, g in sites.groupby('measurement', sort=False):
        up, down = int((g.slope_per_year > 0).sum()), int((g.slope_per_year < 0).sum())
        summary[target] = {'label':TARGETS[VARIANTS[target][0]]['label'], 'comparison_only':target in SENSITIVITY, 'sites':len(g),
                           'clear_up':int(g.trend.eq('up').sum()), 'clear_down':int(g.trend.eq('down').sum()),
                           'slope_up':up, 'slope_down':down, 'median_slope_per_year':float(g.slope_per_year.median()), 'slope_unit':g.slope_unit.iloc[0],
                           'direction_sign_test_p':float(binomtest(up, up+down).pvalue) if up+down else None}
        a = anomalies[anomalies.measurement.eq(target)]
        y = a.groupby('year').agg(median_anomaly=('anomaly','median'), share_over_limit=('over_limit','mean'),
                                  readings=('anomaly','size'), sites=('site','nunique')).reset_index()
        if VARIANTS[target][0] not in LIMITS: y['share_over_limit'] = np.nan
        yearly.append(y.assign(measurement=target))
    columns = ['year','median_anomaly','share_over_limit','readings','sites','measurement']
    return summary, pd.concat(yearly, ignore_index=True) if yearly else pd.DataFrame(columns=columns)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--bacteria', default=str(ROOT/'data/raw/MasterBactSurvey4_13_26.csv'))
    ap.add_argument('--chemistry', default=str(ROOT/'data/raw/MasterChemSurvey4_13_26.csv'))
    ap.add_argument('--snapshot-date', default='2026-04-13')
    ap.add_argument('--output-dir', default=str(OUT))
    args = ap.parse_args()
    out = Path(args.output_dir); out.mkdir(parents=True, exist_ok=True)
    data,_,_,_ = load_data(args.bacteria, args.chemistry, args.snapshot_date)
    sites, anomalies = trends(data)
    summary, yearly = network(sites, anomalies)
    sites.round({'p':5,'q':5,'slope_per_year':4}).to_csv(out/'site_trends.csv', index=False)
    yearly.round({'median_anomaly':4,'share_over_limit':4}).to_csv(out/'yearly_anomalies.csv', index=False)
    save_json(out/'network.json', {'snapshot_date':args.snapshot_date, 'rules':{'min_years':MIN_YEARS,'min_span_years':MIN_SPAN,'min_seasons':MIN_SEASONS,
              'min_years_per_season':MIN_SEASON_YEARS,'clear_q':CLEAR_Q}, 'measurements':summary})
    for t, s in summary.items():
        print(f"{t:20s} sites {s['sites']:3d} clear up {s['clear_up']:2d} down {s['clear_down']:2d} | slopes +{s['slope_up']}/-{s['slope_down']} "
              f"sign p {s['direction_sign_test_p']:.3f} median {s['median_slope_per_year']:+.3f} {s['slope_unit']}")


if __name__ == '__main__':main()
