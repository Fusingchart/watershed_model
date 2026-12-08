"""Likely ranges and limit-crossing chances for the frozen forecasts, from out-of-sample errors.

The frozen models were fit on data through December 2024, so their own errors on that data are
optimistic. Instead, each target's frozen specification (same estimator and settings, or the same
baseline) is refit on data before 2023-12-22 and scored on 2024. Those 2024 errors, in the scale the
model works in, are the error distribution added to every forecast. Coverage is then checked on the
January 2025-April 2026 test forecasts, which played no part in building the ranges.
"""
import hashlib
import json
import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from multitarget_data import ROOT, TARGETS, History, load_data, build_target_dataset, transform
from multitarget_model import BASELINES, forecast, save_json

FROZEN = ROOT/'results/multitarget'
OUT = ROOT/'results/intervals'
FIT_END, SCORE_START, SCORE_END = '2023-12-22', '2024-01-01', '2024-12-31'
LEVEL = .8
MIN_ERRORS = 30


def errors_2024(d, bundle, target):
    y = transform(d.actual, TARGETS[target])
    fit, scored = (d.date < pd.Timestamp(FIT_END)).to_numpy(), d.date.between(SCORE_START, SCORE_END).to_numpy()
    if bundle['selected'] in BASELINES:
        p = forecast({'selected':bundle['selected'], 'median':float(np.median(y[fit]))}, d.loc[scored])
    else:
        cols = bundle['features']
        p = clone(bundle['regressor']).fit(d.loc[fit, cols], y[fit]).predict(d.loc[scored, cols])
    return np.sort(y[scored]-p)


def interval(predicted, errors, level=LEVEL):
    """Range in model scale: the forecast plus the central `level` share of past errors."""
    low, high = np.quantile(errors, [(1-level)/2, (1+level)/2])
    return np.asarray(predicted)+low, np.asarray(predicted)+high


def crossing_chance(predicted, errors, bound, side):
    """Share of past errors that would put the actual value past `bound` (model scale)."""
    actual = np.asarray(predicted, dtype=float)[:, None]+errors[None, :]
    return (actual > bound if side == 'max' else actual < bound).mean(axis=1)


def load(path=OUT/'errors.json'):
    """Per-target records from errors.json, with `errors` as a sorted array in model scale."""
    targets = json.loads(path.read_text())['targets']
    return {t:{**v, 'errors':np.asarray(v['errors'])} for t, v in targets.items()}


def coverage(held, errors, target):
    spec = TARGETS[target]
    rows = held[held.target.eq(target)]
    low, high = interval(transform(rows.predicted, spec), errors)
    y = transform(rows.actual, spec)
    inside = (y >= low) & (y <= high)
    summer = rows.date.dt.month.between(6, 9).to_numpy()
    return {'forecasts':len(rows), 'all':float(inside.mean()), 'june_to_september':float(inside[summer].mean()) if summer.any() else None,
            'october_to_may':float(inside[~summer].mean()) if (~summer).any() else None}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data,_,_,_ = load_data(ROOT/'data/raw/MasterBactSurvey4_13_26.csv', ROOT/'data/raw/MasterChemSurvey4_13_26.csv', '2026-04-13')
    history, models = History(data), joblib.load(FROZEN/'models.joblib')
    held = pd.read_csv(FROZEN/'heldout_predictions.csv', dtype={'site':str}, parse_dates=['date'])
    result = {}
    for target, bundle in models.items():
        e = errors_2024(build_target_dataset(data, history, target), bundle, target)
        if len(e) < MIN_ERRORS:
            print(target, f'only {len(e)} errors in 2024; no range')
            continue
        result[target] = {'model':bundle['selected'], 'errors_2024':len(e), 'coverage_2025_to_april_2026':coverage(held, e, target),
                          'errors':[round(float(x), 5) for x in e]}
        print(target, len(e), {k:(round(v, 3) if isinstance(v, float) else v) for k, v in result[target]['coverage_2025_to_april_2026'].items()})
    save_json(OUT/'errors.json', {'level':LEVEL, 'fit_end':FIT_END, 'scored':f'{SCORE_START} to {SCORE_END}',
              'models_sha256':hashlib.sha256((FROZEN/'models.joblib').read_bytes()).hexdigest(), 'targets':result})


if __name__ == '__main__':main()
