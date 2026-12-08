# Air temperature for water temperature and dissolved oxygen

## Conclusion

- **Water temperature: no improvement. v2 stays.** Adding air temperature made the model worse in 2023 and only slightly better in 2024. The rule needed a gain in both years.
- **Dissolved oxygen: a small, consistent gain. A v3 candidate is frozen.** Error fell by about 0.015 mg/L (about 2%) in both development years. The site-bootstrap intervals for that gain include zero in both years, so it may be noise. The candidate does not replace v2. It will be compared with v2 on samples taken after April 13, 2026, as a secondary result (`PROSPECTIVE_PROTOCOL.md`).

The decision rule was committed before any result was computed (`air_temperature.py` docstring, commit `04adf89`).

## What was tested

- **Data:** forecasts with sample dates before January 1, 2025 only. The 2025–April 2026 test period was not used.
- **Air temperature inputs (known at issue time):** regional daily air temperature from the four NOAA stations already used for rain (Sea-Tac, Paine Field, Sand Point, Boeing Field). Inputs were the mean of the daily average over 1, 3, 7, 14 and 30 days, the mean daily high over 7 days, and the 7-day mean minus the 30-day mean. All end the day before the forecast is issued, a week before sampling. No forecast was missing these inputs.
- **Oracle diagnostic:** the same inputs, plus the mean air temperature on the sample day and the three days before. This is unknown when a forecast is issued. It shows the most a perfect weather forecast could add.
- **Model:** the v2 random forest settings and inputs, unchanged. Each year is scored after training on data ending ten days before it.

## Results

Mean absolute error; lower is better.

| Measurement | Year | Test samples | Sites | v2 | v2 + air | v2 + air + oracle |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Water temperature (°C) | 2023 | 303 | 47 | 1.911 | 1.975 | 1.757 |
| Water temperature (°C) | 2024 | 312 | 46 | 1.539 | 1.511 | 1.170 |
| Dissolved oxygen (mg/L) | 2023 | 306 | 47 | 0.891 | 0.875 | 0.813 |
| Dissolved oxygen (mg/L) | 2024 | 312 | 46 | 0.797 | 0.782 | 0.762 |

Site-bootstrap 95% intervals for the change in error versus v2. Positive means better.

| Measurement | Year | Air | Oracle |
| --- | --- | --- | --- |
| Water temperature | 2023 | −0.151 to +0.011 | +0.030 to +0.274 |
| Water temperature | 2024 | −0.088 to +0.157 | +0.259 to +0.490 |
| Dissolved oxygen | 2023 | −0.015 to +0.054 | +0.033 to +0.129 |
| Dissolved oxygen | 2024 | −0.020 to +0.053 | −0.001 to +0.077 |

## What this means

- **The weather during the visit week matters; the weather a week before does not add much.** For water temperature, knowing the air temperature around the sample day would cut the error by 0.15–0.37 °C. In 2024 that is a quarter of the error. Air temperature known at issue time carries almost none of that, because the month and site-seasonal inputs already capture the season. What is left is the weather in the following week.
- **A weather forecast could be the next test.** A 7-day air temperature forecast, issued with the water forecast, could recover part of the oracle gain. Testing it needs archived historical forecasts for 2022–2024 (for example NOAA's National Digital Forecast Database archive), not observed temperatures. Observed temperatures would leak future information.
- **The oxygen gain is small.** 0.015 mg/L is about 2% of the error. It matters only if it holds up on new samples.

## Candidate model

| Item | Value |
| --- | --- |
| File | `results/air_temperature/model_v3_dissolved_oxygen.joblib` |
| SHA-256 | `ccdfa8e6de47c25d9b107b3b9070e835ace460e0e9c3c56af8d546c528b4b8f7` |
| Training rows | 2,070: the same rows as v2, through December 20, 2024 |
| Inputs | the 40 v2 inputs plus the 7 air temperature inputs |

## Limits

- Air temperature is a regional mean. The export has no site coordinates.
- Archived NOAA values include later quality control. Values available in real time are provisional.
- Two years of retrospective development, not a prospective result.

## Reproduce

```sh
.venv/bin/python -c "import weather; weather.fetch_air()"   # optional: refresh data/external/noaa_tmax_tmin.csv
.venv/bin/python air_temperature.py                          # writes development.json and the candidate; refuses post-2024 samples
```
