# Likely ranges and a narrower yellow band

## What changed in the app

- **Every forecast has a likely range.** The range is built to hold 8 in 10 readings, for example "11.2 °C, likely 9.0–13.5". The forecast table, the scenario table and the cell tooltips show it.
- **Yellow now means a real chance of crossing a limit.** A row is yellow when the forecast is inside the acceptable range but there is at least a 30% chance that the reading crosses a limit. Before, yellow meant within one typical error of a limit. Red is unchanged: the forecast itself is past a limit. The 30% threshold is `_yellow_chance` in `limits.json`.

The frozen models are unchanged (`models.joblib` SHA-256 `dbf87e6b…`).

## How the ranges are built

The frozen models were fit on data through December 2024, so their errors on that data are too small. Instead, each measurement's frozen setup was refit on data before December 22, 2023 and scored on 2024. That is the same estimator and settings, or the same baseline. The 2024 errors are added to each new forecast, in the scale the model works in (log scale for E. coli and other skewed measurements). The middle 80% of the shifted values is the likely range. The share of shifted values past a limit is the chance of crossing it. `errors.json` stores the errors; `intervals.py` rebuilds them.

## Did the ranges hold?

Share of January 2025–April 2026 test readings inside their likely range. These samples played no part in building the ranges. Target: 80%.

| Measurement | Forecasts | All | June–Sept. | Oct.–May |
| --- | ---: | ---: | ---: | ---: |
| Water temperature | 634 | 78% | 87% | 75% |
| Dissolved oxygen | 612 | 81% | 79% | 81% |
| E. coli | 459 | 73% | 76% | 71% |
| Oxygen saturation | 612 | 78% | 81% | 78% |
| pH | 631 | 90% | 92% | 90% |
| Other coliform | 164 | 77% | 65% | 82% |
| Conductivity | 523 | 69% | 85% | 62% |
| Nitrate | 187 | 81% | 92% | 77% |
| Turbidity (reported) | 310 | 72% | 72% | 72% |
| Turbidity (legacy) | 412 | 79% | 82% | 78% |
| Alkalinity | 435 | 73% | 80% | 71% |
| Hardness | 428 | 75% | 84% | 71% |
| Salinity | 33 | 42% | 63% | 14% |

- **Temperature and oxygen ranges are about right.** Temperature ranges are a little wide in summer and a little narrow in the rest of the year.
- **E. coli, conductivity, alkalinity and turbidity ranges are somewhat too narrow,** holding 69–73% of readings instead of 80%.
- **pH ranges are too wide (90%).** pH uses the last measurement, and 2024 errors were larger than later ones.
- **Salinity ranges are unreliable.** There were 40 errors to build from and 33 test readings. Salinity units are also unconfirmed.
- The "In likely range" column in **Model results** shows these figures. Prospective scoring reports the same share for new samples (`likely_range_coverage`).

## Effect on the flags

| Visit date | Red forecasts | Yellow before | Yellow now | Sites flagged before | Sites flagged now |
| --- | ---: | ---: | ---: | ---: | ---: |
| April 20, 2026 | 9 | 13 (10 E. coli) | 5 (4 E. coli) | 19 of 48 | 12 of 48 |
| July 15, 2026 | 7 | 9 | 7 | 9 of 14 | 9 of 14 |

- Most of the drop is E. coli. A forecast near 64 per 100 mL used to be yellow; now an E. coli forecast is yellow only when its own error history gives a 30% chance of a reading above 320.
- The July flags barely change. They are mostly real summer problems: water above 16 °C and low oxygen.
- At 20%, the band would be about as wide as before. At 40%, it would hide some temperature forecasts with a real chance of passing 16 °C. 30% sits between the two, and you can change it in `limits.json`.

## Limits

- One error distribution per measurement. It does not depend on site, season, or how old the latest sample is, although errors are larger for unusual readings and stale history.
- The chance of crossing a limit is only as good as the ranges. For measurements whose ranges are too narrow, the chance is understated.

## Reproduce

```sh
.venv/bin/python intervals.py     # rewrites results/intervals/errors.json
```
