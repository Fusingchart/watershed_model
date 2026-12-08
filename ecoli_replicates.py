"""How well could any model forecast E. coli? Error floor from the three replicate plate counts.

Each reported E. coli value is mean(three plate counts) x 100 / sample volume. Counting noise in those
plates is in every reported value, so no forecast can beat it on average. For each sample this script
simulates the reported value many times from its estimated colony rate and measures how far the
simulated values fall from their median (the best any forecast could do if it knew the true rate).
The rate is (total colonies + 0.5) / 3, the Jeffreys estimate, so all-zero samples are not treated as
noise-free. Two noise models: Poisson (the least noise colony counts can have) and negative binomial with
the overdispersion seen between replicates. Replicates come from one water sample, so field sampling
variation is not included: both floors are lower bounds.
"""
import json
import numpy as np
import pandas as pd
from multitarget_data import ROOT
from multitarget_model import save_json

OUT = ROOT/'results/ecoli_replicates'
BACTERIA = ROOT/'data/raw/MasterBactSurvey4_13_26.csv'
SNAPSHOT = pd.Timestamp('2026-04-13')
COUNTS = [f'sample_{i}_e_coli_count' for i in [1, 2, 3]]
LIMIT = 320
DRAWS = 4000


def replicate_rows(path=BACTERIA):
    """Rows whose reported average equals the count/volume formula, so the counts explain the value."""
    raw = pd.read_csv(path, dtype=str).fillna('')
    date = pd.to_datetime(raw.sample_date_time, format='%m/%d/%Y %H:%M:%S.%f', errors='coerce').dt.normalize()
    counts = raw[COUNTS].apply(pd.to_numeric, errors='coerce')
    volume = pd.to_numeric(raw.sample_volume, errors='coerce')
    reported = pd.to_numeric(raw.Average_e_coli, errors='coerce')
    ok = (raw.gww_site_code_double.str.fullmatch(r'\d{7,12}') & date.notna() & (date <= SNAPSHOT)
          & counts.notna().all(axis=1) & counts.ge(0).all(axis=1) & volume.gt(0)
          & np.isclose(reported, counts.mean(axis=1)*100/volume, rtol=.001, atol=.02))
    return pd.DataFrame({'site':raw.gww_site_code_double, 'date':date, 'c1':counts.iloc[:,0], 'c2':counts.iloc[:,1], 'c3':counts.iloc[:,2],
                         'volume':volume, 'reported':reported}).loc[ok].reset_index(drop=True)


def dispersion(counts):
    """Method-of-moments overdispersion phi in var = mean + phi * mean^2, pooled over samples."""
    m, s2 = counts.mean(axis=1), counts.var(axis=1, ddof=1)
    return max(0., float((s2-m).sum() / (m**2 - s2/counts.shape[1]).sum()))


def simulate(rate, volume, phi, rng, draws=DRAWS):
    """Reported values (per 100 mL) from three plates with mean colony count `rate`."""
    lam = np.broadcast_to(rate[:,None,None], (len(rate), draws, 3))
    if phi > 0:
        lam = rng.gamma(1/phi, lam*phi)  # gamma-Poisson mixture is the negative binomial
    return rng.poisson(lam).mean(axis=2)*100/volume[:,None]


def floor(sim):
    """Per-sample mean absolute distance from the median: the least error any forecast can have."""
    def mad(x):
        return np.abs(x - np.median(x, axis=1, keepdims=True)).mean(axis=1)
    log = np.log1p(sim)
    return {'log_MAE':mad(log), 'MAE':mad(sim), 'log_var':log.var(axis=1), 'p_over_limit':(sim > LIMIT).mean(axis=1)}


def summarize(rows, sims, mask, model_log_mse=None):
    out = {'samples':int(mask.sum()), 'reported_log_variance':float(np.log1p(rows.reported[mask]).var())}
    for name, f in sims.items():
        noise = float(f['log_var'][mask].mean())
        p = f['p_over_limit'][mask]
        out[name] = {'log_MAE_floor':float(f['log_MAE'][mask].mean()), 'MAE_floor_per_100mL':float(f['MAE'][mask].mean()),
                     'noise_share_of_variance':noise/out['reported_log_variance'],
                     'uncertain_exceedance_share':float(((p >= .2) & (p <= .8)).mean())}
        if model_log_mse is not None:
            out[name]['noise_share_of_v2_squared_log_error'] = noise/model_log_mse
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = replicate_rows()
    counts = rows[['c1','c2','c3']].to_numpy(dtype=float)
    phi = dispersion(counts)
    rng = np.random.default_rng(42)
    rate, volume = (counts.sum(axis=1)+.5)/3, rows.volume.to_numpy()
    sims = {'poisson':floor(simulate(rate, volume, 0., rng)), 'overdispersed':floor(simulate(rate, volume, phi, rng))}
    held = pd.read_csv(ROOT/'results/multitarget/heldout_predictions.csv', dtype={'site':str}, parse_dates=['date']).query('target=="ecoli"')
    test = rows.set_index(['site','date']).index.isin(held.set_index(['site','date']).index)
    model_log = np.log1p(held.actual)-np.log1p(held.predicted)
    base_log = np.abs(np.log1p(held.actual)-np.log1p(held.baseline_predicted))
    volumes = rows.volume.value_counts()
    summary = {'overdispersion_phi':phi, 'replicate_rows':len(rows),
               'colonies_per_plate':{'median':float(np.median(counts)), 'share_zero':float((counts == 0).mean()),
                                     'share_samples_all_zero':float((counts.sum(axis=1) == 0).mean())},
               'per_100mL_step_by_volume':{f'{v:g} mL':{'samples':int(n), 'step':100/v/3} for v, n in volumes.items()},
               'all_samples':summarize(rows, sims, np.ones(len(rows), bool)),
               'test_period':summarize(rows, sims, test, float((model_log**2).mean())),
               'v2_test_period':{'forecasts':len(held), 'log_MAE':float(np.abs(model_log).mean()), 'log_MSE':float((model_log**2).mean()),
                                 'MAE_per_100mL':float(np.abs(held.actual-held.predicted).mean()),
                                 'baseline_log_MAE':float(base_log.mean())}}
    save_json(OUT/'summary.json', summary)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':main()
