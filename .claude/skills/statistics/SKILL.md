---
name: statistics
description: Sampling, estimators, outlier tests, false discovery control and date-correct dollar thresholds. Load before any statistical detector, sample or ESTIMATED figure.
---

# Statistics

All computation goes through `scripts/stats.py`. Never compute a z-score, FDR cut or estimate by hand.

## When a sample is required
- Full-population scans are fine for deterministic rules (exclusion matches, payments after death or exclusion, exact duplicates, threshold splits) and for screening detectors that only generate hypotheses.
- Any dollar estimate for a whole population needs a **stratified probability sample**. Write the frame, strata, n and seed to `audit/work/<agent>/<task_id>/sample_plan.json` **before** reviewing any record.
- Never extrapolate from records a detector selected.

## Commands
- Sample: `python scripts/stats.py sample --csv frame.csv --strata-col s --n-per-stratum N --seed S --out sample.csv --frame-out frame.json` (or `--allocation alloc.json`). The frame JSON records hashes and seed.
- Estimate: `python scripts/stats.py ratio --strata strata.json` → combined ratio estimator, linearized variance with fpc, 90% CI. Each stratum needs n ≥ 2.
- Outliers: `python scripts/stats.py robust-z --csv f --value-col unit_price --cell-cols psc,naics,fy --min-cell 30 --out z.csv` (robust z of log value, median/MAD; cells under 30 are skipped).
- FDR: `python scripts/stats.py bh --csv z.csv --p-col p_value --q 0.05 --out flagged.csv`, once per detector run.

## ESTIMATED figures need
Estimator name, 90% CI, sample size, frame. Report the point estimate and the lower bound; findings rank by lower bound.

## Other rules
- Every detector README states its expected false positives at the base rate, and its measured precision once verification has scored it.
- Benford digit tests are a weak screening signal only, never evidence.
- Dollar thresholds by action date: `reference/thresholds.json` (micro-purchase, simplified acquisition, TINA). Confirm against the FAR in effect at that date.
