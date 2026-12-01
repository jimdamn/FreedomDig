# recurring-single-audit

- **Type:** deterministic (default prior hit rate 0.5 until verification measures precision)
- **Proposed category:** WASTE or IMPROPER PAYMENT
- **Flags:** Single Audit findings that recur for the same grantee.

## Method
From fac.gov, flag the same finding type for the same auditee in ≥ 2 of the last 3 years, with questioned costs.

## Expected false positives
Low; the findings are already documented, so verification test 4 will cite them.

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `recurring-single-audit` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "recurring-single-audit"`. Save the exact query in `audit/work/detect/<task_id>/recurring-single-audit.*`.
