"""Develop water temperature and dissolved oxygen models with issue-time regional air temperature.

Decision rule, fixed before any result was computed:
- Targets: water temperature and dissolved oxygen, decided separately.
- Development uses samples dated before 2025 only. 2025-01-01 onward is never loaded into scoring.
- Two development years, each scored after training on data ending ten days before it:
  2023 (training before 2022-12-22) and 2024 (training before 2023-12-22).
- Variants use the frozen v2 random forest settings and v2 feature list: `v2`, `air` (v2 plus the
  issue-time air temperature features in weather.AIR_FEATURES), and `oracle_diagnostic` (air plus mean
  air temperature on the sample day and three days before, unknown at issue time; never a candidate).
- For a target, the air model becomes a v3 candidate only if its mean absolute error is lower than v2
  in BOTH years. Otherwise v2 stays for that target and the result is reported as negative.
- A v3 candidate is refit on exactly the rows v2 used (before 2023-12-22, plus 2024-01-01 to 2024-12-21)
  and saved with its SHA-256. It does not replace v2 in the app or in PROSPECTIVE_PROTOCOL.md. Its only
  further test is a secondary comparison with v2 on the same post-April 13, 2026 samples.
"""
import hashlib
import joblib
import numpy as np
import pandas as pd
from multitarget_data import ROOT, TARGETS, History, load_data, build_target_dataset
from multitarget_model import pipeline, cluster_gain, save_json
from ecoli_weather import forest
from weather import AIR_FEATURES, air_daily, air_features_at, add_weather, oracle_air

OUT = ROOT/'results/air_temperature'
DEVELOPMENT_END = pd.Timestamp('2025-01-01')
YEARS = [2023, 2024]
AIR_TARGETS = ['water_temperature', 'dissolved_oxygen']


def development_rows(data, history, table, target):
    d = build_target_dataset(data, history, target)
    d = d.loc[d.date < DEVELOPMENT_END].reset_index(drop=True)
    assert d.date.max() < DEVELOPMENT_END
    d = add_weather(d, table, air_features_at)
    d['oracle_air_0_3'] = oracle_air(d, table)
    return d


def compare(d, year, base_cols):
    train = d.date < pd.Timestamp(f'{year-1}-12-22')
    test = d.date.between(f'{year}-01-01', f'{year}-12-31')
    y = d.actual.to_numpy(dtype=float)  # both targets use the identity transform
    variants = {'v2':base_cols, 'air':base_cols+AIR_FEATURES, 'oracle_diagnostic':base_cols+AIR_FEATURES+['oracle_air_0_3']}
    predictions, result = {}, {'train':int(train.sum()), 'test':int(test.sum()), 'test_sites':int(d.loc[test,'site'].nunique())}
    for name, cols in variants.items():
        p = pipeline(d[cols], forest()).fit(d.loc[train,cols], y[train]).predict(d.loc[test,cols])
        predictions[name] = p
        result[name] = {'MAE':float(np.mean(np.abs(y[test]-p)))}
    sites = d.loc[test,'site'].to_numpy()
    for name in ['air','oracle_diagnostic']:
        result[name]['gain_vs_v2'] = cluster_gain(y[test], predictions[name], predictions['v2'], sites)
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data,_,_,_ = load_data(ROOT/'data/raw/MasterBactSurvey4_13_26.csv', ROOT/'data/raw/MasterChemSurvey4_13_26.csv', '2026-04-13')
    history, table = History(data), air_daily()
    frozen = joblib.load(ROOT/'results/multitarget/models.joblib')
    summary = {'development_end':str(DEVELOPMENT_END.date()), 'targets':{}}
    for target in AIR_TARGETS:
        assert TARGETS[target]['transform'] == 'identity' and frozen[target]['selected'] == 'forest'
        d = development_rows(data, history, table, target)
        base_cols = frozen[target]['features']
        years = {str(year):compare(d, year, base_cols) for year in YEARS}
        adopt = all(years[str(y)]['air']['MAE'] < years[str(y)]['v2']['MAE'] for y in YEARS)
        item = {'decision':'air_model_is_v3_candidate' if adopt else 'keep_v2',
                'air_missing_rate':float(d[AIR_FEATURES].isna().any(axis=1).mean()), 'years':years}
        if adopt:
            fitted = (d.date < pd.Timestamp('2023-12-22')) | d.date.between('2024-01-01','2024-12-21')
            cols = base_cols+AIR_FEATURES
            model = pipeline(d[cols], forest()).fit(d.loc[fitted,cols], d.loc[fitted,'actual'].to_numpy(dtype=float))
            path = OUT/f'model_v3_{target}.joblib'
            joblib.dump({'target':target,'features':cols,'regressor':model,'training_end':str(d.loc[fitted,'date'].max().date())}, path)
            item['model_v3_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
            item['fitted_rows'] = int(fitted.sum())
        summary['targets'][target] = item
        print(target, item['decision'])
        for year, r in years.items():
            print(' ', year, {k:(round(v['MAE'],4) if isinstance(v,dict) else v) for k,v in r.items()})
    save_json(OUT/'development.json', summary)


if __name__ == '__main__':main()
