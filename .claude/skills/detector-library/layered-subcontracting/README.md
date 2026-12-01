# layered-subcontracting

- **Type:** statistical (default prior hit rate 0.1 until verification measures precision)
- **Proposed category:** ABUSE or WASTE
- **Flags:** The prime passes most work to subcontractors while keeping a large markup.

## Method
From subaward data, compute subaward share of prime value; flag share ≥ 70% with prime markup in the top cell decile (PSC × NAICS × FY).

## Expected false positives
Moderate; subaward reporting is incomplete. Log missing subaward data as DATA GAP.

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `layered-subcontracting` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "layered-subcontracting"`. Save the exact query in `audit/work/detect/<task_id>/layered-subcontracting.*`.
