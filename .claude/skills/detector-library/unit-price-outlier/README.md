# unit-price-outlier

- **Type:** statistical (default prior hit rate 0.1 until verification measures precision)
- **Proposed category:** WASTE
- **Flags:** Unit prices far above comparable awards.

## Method
`stats.py robust-z` on log unit price within PSC × NAICS × FY cells of ≥30 awards; `bh` at q = 0.05 per run; keep only positive z.

## Expected false positives
At q = 0.05, about 5% of flags are expected false discoveries before verification; unit mismatches add more.

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `unit-price-outlier` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "unit-price-outlier"`. Save the exact query in `audit/work/detect/<task_id>/unit-price-outlier.*`.
