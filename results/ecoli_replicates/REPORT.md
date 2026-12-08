# E. coli: how much of the forecast error is plate-counting noise?

## Conclusion

**Counting noise sets a real floor, but it explains less than a third of the current E. coli error.** Even a perfect model would miss by about 0.64–0.70 on the log scale (about 44–64 per 100 mL) because of the plate counts alone. v2 misses by 1.61 (167 per 100 mL). Counting noise is 27–30% of v2's squared error. So in principle there is room to improve E. coli point forecasts. The rest of the error comes from real changes between visits that the current inputs do not capture, plus field sampling variation, which replicate plates do not measure.

The noise matters most near the 320 per 100 mL limit. For about 1 in 10 samples, counting noise alone gives between a 20% and 80% chance of landing on either side of 320. For these samples, no forecast can reliably say which side of the limit a result will fall on.

## Method

- **Samples:** 2,232 bacteria rows through April 13, 2026 with three numeric E. coli plate counts, a positive sample volume, and a reported average that equals mean(counts) × 100 / volume. Rows that do not match the formula are under review with the data owner and are left out.
- **Noise model:** for each sample, the reported value was simulated 4,000 times from its estimated colony rate per plate ((total colonies + 0.5) / 3; the 0.5 keeps all-zero samples from looking noise-free). Two versions:
  - **Poisson**, the least noise colony counts can have;
  - **overdispersed** (negative binomial), with the extra spread measured between replicate plates (φ = 0.185 in variance = mean + φ·mean²).
- **Floor:** the average distance between the simulated values and their median. No forecast can do better on average, even one that knew the true concentration.
- **Comparison:** the 467 replicate rows in the January 2025–April 2026 test period, against v2's 459 test forecasts. This uses the test period only to describe the noise; nothing was fitted to it.

## Results

| | All samples | Test period |
| --- | ---: | ---: |
| Samples | 2,232 | 467 |
| Floor, log(1 + E. coli), Poisson | 0.71 | 0.64 |
| Floor, log(1 + E. coli), overdispersed | 0.77 | 0.70 |
| Floor, per 100 mL, Poisson | 56 | 44 |
| Floor, per 100 mL, overdispersed | 100 | 64 |
| Noise share of the variation in reported values | 24–26% | 23–26% |
| Samples whose side of 320 is a coin flip from counting alone (20–80% chance) | 11–13% | 9–11% |

| v2 on the test period | Value |
| --- | ---: |
| Error, log(1 + E. coli) | 1.61 |
| Error, per 100 mL | 167 |
| Site-seasonal baseline error, log(1 + E. coli) | 1.88 |
| Counting noise as a share of v2's squared log error | 27% (Poisson) to 30% (overdispersed) |

## Why the floor is high

- **Very few colonies.** The median plate has 1 colony; 42% of plates have none, and 23% of samples have none on all three plates.
- **Small sample volumes.** 72% of samples use 1 mL. Each colony on a 1 mL plate adds 33 per 100 mL to the three-plate average. Going from zero colonies to one changes log(1 + E. coli) from 0 to 3.5. A 3 mL volume would cut that step to 11 per 100 mL.

| Volume | Samples | Per 100 mL added by one colony |
| --- | ---: | ---: |
| 1 mL | 1,616 | 33 |
| 2 mL | 417 | 17 |
| 3 mL | 199 | 11 |

## What this means

- **Better inputs could still help E. coli.** About 70% of the error is not counting noise. Site coordinates, local rain and land use (request item 1) remain the most promising inputs.
- **The log scale overstates low-count noise.** Most of the floor comes from samples with 0–2 colonies, where a single colony moves the log value a lot. Asking for the chance of exceeding an approved limit avoids that problem.
- **Larger volumes would lower the floor.** If the field protocol allows larger sample volumes, measurements would be less noisy at low concentrations. This is a question for the data owner, not a modelling change.

## Limits

- Replicate plates come from one water sample. Variation between grab samples at the same site and time is not measured, so the true floor is higher.
- The noise model assumes plate counts are independent given the sample's concentration.
- Whether 0 is ever reported as 1, and whether counts are capped, is still an open question for the data owner (request item 2).

## Reproduce

```sh
.venv/bin/python ecoli_replicates.py     # writes results/ecoli_replicates/summary.json
```
