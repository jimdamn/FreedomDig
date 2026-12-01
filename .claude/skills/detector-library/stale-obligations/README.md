# stale-obligations

- **Type:** deterministic (default prior hit rate 0.5 until verification measures precision)
- **Proposed category:** WASTE
- **Flags:** Unliquidated or expired obligations held more than 2 years with no activity.

## Method
From USAspending award transactions, flag obligations with no outlay or modification for > 730 days and a positive unliquidated balance. Check the appropriation's period of availability.

## Expected false positives
Moderate: multi-year and no-year funds, closeout lag.

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `stale-obligations` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "stale-obligations"`. Save the exact query in `audit/work/detect/<task_id>/stale-obligations.*`.
