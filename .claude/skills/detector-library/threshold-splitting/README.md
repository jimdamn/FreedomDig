# threshold-splitting

- **Type:** deterministic (default prior hit rate 0.5 until verification measures precision)
- **Proposed category:** ABUSE
- **Flags:** Several purchases from one vendor by one office, each just under a threshold, whose sum exceeds it.

## Method
Use `statistics/reference/thresholds.json` for the action date. Flag groups of ≥2 actions within 30 days, same vendor and contracting office, each in [90%, 100%) of the threshold, sum above it.

## Expected false positives
Moderate: legitimate separate requirements. Verification checks requirement documents.

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `threshold-splitting` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "threshold-splitting"`. Save the exact query in `audit/work/detect/<task_id>/threshold-splitting.*`.
