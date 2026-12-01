# excluded-entity

- **Type:** deterministic (default prior hit rate 0.5 until verification measures precision)
- **Proposed category:** IMPROPER PAYMENT or FRAUD INDICATOR
- **Flags:** Payments or awards to entities excluded, debarred or revoked on the action date (SAM exclusions, LEIE, CMS revocations).

## Method
Join on UEI/NPI token with the exclusion active on the action date (start ≤ action date < end or no end). Name matches alone are never enough; they go to `entity` for resolution.

## Expected false positives
Low with ID joins; high with name-only joins (do not use).

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `excluded-entity` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "excluded-entity"`. Save the exact query in `audit/work/detect/<task_id>/excluded-entity.*`.
