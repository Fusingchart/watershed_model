# Long-term trends, 2015–April 2026

## Summary

- **E. coli has risen at most long-record sites.** At the 20 sites with long records, 11 of the 12 sites whose trend could be measured moved upward. The usual rate was about 8% a year (sign test p = 0.006). Most single sites are too noisy to show it on their own. Three sites do: Lyon Creek (5303318, up about 22% a year) and Horse Creek (5303320, up about 24% a year) rose; Little Swamp Creek (5306103, down about 15% a year) fell. Year to year it is not a steady climb. The share of readings over 320 per 100 mL at these sites was about 9% in 2019–2020, 42% in 2022 and 16% in 2025.
- **Swamp Creek (5303321) is losing oxygen.** Dissolved oxygen fell about 0.38 mg/L a year from 2016 to 2026, and oxygen saturation about 3.3 points a year. It is the strongest trend in the data, and two separate measurements agree. It deserves a closer look.
- **No clear water-temperature trend at any site.** Ten years of grab samples are too few and too noisy to detect warming of a few tenths of a degree per decade. This does not show that the creeks are not warming.
- **Other measurements:** a few single-site trends, and no consistent direction across the network.

| Measurement | Sites tested | Clear up | Clear down | Sites with slope up / down | Typical site slope |
| --- | ---: | ---: | ---: | --- | --- |
| Water temperature | 27 | 0 | 0 | 8 / 13 | 0 °C per year |
| Dissolved oxygen | 27 | 1 | 2 | 13 / 12 | 0 mg/L per year |
| Oxygen saturation | 27 | 3 | 4 | 15 / 12 | +0.2 points per year |
| pH | 27 | 1 | 0 | 3 / 5 | 0 per year |
| E. coli | 20 | 2 | 1 | 11 / 1 | +8% per year |
| Conductivity | 6 | 0 | 0 | 4 / 2 | +1.6% per year |
| Alkalinity | 21 | 1 | 1 | 13 / 4 | +0.7% per year |
| Hardness | 21 | 0 | 1 | 3 / 8 | 0% per year |
| Turbidity (legacy field) | 21 | 0 | 1 | 2 / 1 | 0% per year |

"Clear" means the trend holds after allowing for the 197 tests run (adjusted q < 0.1). The remaining sites have slopes of exactly zero. That is common when readings are recorded coarsely, for example whole degrees.

## Clear site trends

| Site | Measurement | Years | Change per year | Direction |
| --- | --- | --- | ---: | --- |
| Swamp Creek (5303321) | Dissolved oxygen | 2016–2026 | −0.38 mg/L | down |
| Swamp Creek (5303321) | Oxygen saturation | 2016–2026 | −3.3 points | down |
| Stream 0056 (5303306) | Dissolved oxygen | 2016–2026 | −0.09 mg/L | down |
| Mill Creek River Mile 0.8 (251221150008) | Dissolved oxygen | 2019–2025 | +0.37 mg/L | up |
| Mill Creek River Mile 0.8 (251221150008) | Oxygen saturation | 2019–2025 | +2.9 points | up |
| Mill Creek River Mile 5.3 (251221150232) | Oxygen saturation | 2019–2025 | −1.4 points | down |
| Springbrook Creek River Mile 5.0 (251221145854) | Oxygen saturation | 2019–2025 | −1.5 points | down |
| McSorley Creek (5303346) | Oxygen saturation | 2020–2026 | −2.1 points | down |
| Lyon Creek (5303319) | Oxygen saturation | 2016–2025 | +0.7 points | up |
| North Creek (5306101) | Oxygen saturation | 2015–2026 | +0.7 points | up |
| Lyon Creek (5303318) | E. coli | 2015–2025 | +22% | up |
| Horse Creek (5303320) | E. coli | 2016–2026 | +24% | up |
| Little Swamp Creek (5306103) | E. coli | 2015–2026 | −15% | down |
| Little Bear Creek (5303301) | pH | 2015–2024 | +0.08 | up |
| Little Bear Creek (5303301) | Hardness | 2015–2024 | −2.9% | down |
| Juanita Creek Kingsgate Trib (5303354) | Alkalinity | 2021–2026 | −6.8% | down |
| Little Swamp Creek (5306103) | Alkalinity | 2015–2026 | +1.5% | up |
| Lyon Creek (5303318) | Turbidity (legacy) | 2015–2025 | slope too small to measure | down |

All site results are in `site_trends.csv`.

## Year by year at the long-record sites

Share of readings past the reference limits in `limits.json`, at sites with long records:

| Year | Temperature over 16 °C | Oxygen under 8 mg/L | E. coli over 320 |
| --- | ---: | ---: | ---: |
| 2015 | 0% | 19% | 24% |
| 2016 | 7% | 19% | 17% |
| 2017 | 7% | 8% | 16% |
| 2018 | 5% | 18% | 11% |
| 2019 | 7% | 25% | 9% |
| 2020 | 14% | 27% | 9% |
| 2021 | 10% | 24% | 27% |
| 2022 | 11% | 23% | 42% |
| 2023 | 7% | 27% | 26% |
| 2024 | 7% | 19% | 21% |
| 2025 | 8% | 20% | 16% |

2015 has 10–11 sites; later years have 13–25. These shares also depend on how many visits fell in summer each year, so read them as context, not as trends. `yearly_anomalies.csv` also has each year's median difference from each site's usual value for that season, which removes the seasonal mix.

## Method

- **Test:** the seasonal Kendall test with Sen's slope, the standard method for water-quality trends (Hirsch, Slack & Smith 1982; widely used by USGS).
- **Seasons:** winter (Dec–Feb), spring, summer and autumn. Each site and measurement is reduced to one median per season and year, so a heavily sampled year does not dominate.
- **Which sites are tested:** at least 5 years of data, at least 5 years from first to last, and 3 or more seasons each sampled in at least 3 years. 27 sites qualify for temperature, oxygen and pH, and 20 for E. coli.
- **Skewed measurements** (E. coli, conductivity, alkalinity, hardness, turbidity) are tested on a log scale. Their slope is reported as a percent change per year.
- **Multiple tests:** p-values are adjusted for running 197 tests (Benjamini–Hochberg). An adjusted q below 0.1 counts as "clear".
- **Network direction:** a sign test asks whether more sites slope up than down. Sites react to the same weather, so this overstates the independent evidence somewhat.

### E. coli and the change in sample volume

Volunteers used 1 mL samples almost exclusively until 2017. 2 mL samples began in 2018, and since 2024 about half use 2–3 mL. Larger volumes turn many former zero counts into small positive values: samples with zero colonies on all three plates fell from about a third (2015–2018) to about a sixth (2022–2025). Without a correction, that change alone could produce upward trends.

The main E. coli results therefore treat every value below 33 per 100 mL (one colony on a 1 mL plate) as a single "below detection" value. This rule was added after the first run showed the volume change. The uncensored results are kept as `ecoli_uncensored` for comparison:
- 4 clear upward trends instead of 2;
- a typical rise of 17% a year instead of 8%;
- Japanese Gulch at +142% a year;
- Stream 0056 at +53% a year.

The censored version is the cautious one. Lyon Creek used 1 mL throughout, so its upward trend is not caused by the volume change.

## Limits

- **Time of day:** most sample times are recorded as 00:00, so it is unknown. A shift toward afternoon visits would raise temperature and lower oxygen readings without any real change.
- **Methods:**
  - Kits, incubation and volunteer teams changed over time; the data owner should confirm anything that changed in a given year.
  - The turbidity method (tube or meter) is mixed.
  - Nine site codes appear under more than one name, so a few site histories may combine different places.
- **Seasons treated as independent:** seasons are treated as independent, and serial correlation is not modelled. With roughly 10 years of data, the correction (Hirsch & Slack 1984) is unreliable.
- **What a trend can show:** a trend says that readings changed, not why. Development, restoration, beaver activity or a moved sampling spot can each produce one.

## Reproduce

```sh
.venv/bin/python trends.py     # writes site_trends.csv, yearly_anomalies.csv, network.json
```
