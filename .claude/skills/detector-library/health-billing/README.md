# health-billing

- **Type:** deterministic (default prior hit rate 0.5 until verification measures precision)
- **Proposed category:** IMPROPER PAYMENT or FRAUD INDICATOR
- **Flags:** Medicare/Medicaid: physically impossible services per beneficiary or provider per day; billing after death or exclusion; peer-group outliers.

## Method
Deterministic: > 24 service-hours per provider-day; service date after date of death or exclusion. Peer outliers: robust z within specialty × state × year, FDR-controlled. Works on public PUFs or on suppressed aggregates the human exports; raw claims only inside `restricted/`.

## Expected false positives
Low for death/exclusion joins; moderate for time-based impossibility (group billing under one NPI).

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `health-billing` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "health-billing"`. Save the exact query in `audit/work/detect/<task_id>/health-billing.*`.
