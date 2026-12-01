# program-overlap

- **Type:** statistical (default prior hit rate 0.1 until verification measures precision)
- **Proposed category:** WASTE or POLICY REVIEW
- **Flags:** The same beneficiaries, purpose and outcomes funded through several accounts.

## Method
Start from GAO duplication reports (REPORTED); match programs by Assistance Listing objectives and recipient overlap.

## Expected false positives
High; overlap is often intended. Usually POLICY REVIEW.

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `program-overlap` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "program-overlap"`. Save the exact query in `audit/work/detect/<task_id>/program-overlap.*`.
