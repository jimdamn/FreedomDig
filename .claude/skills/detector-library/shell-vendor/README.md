# shell-vendor

- **Type:** statistical (default prior hit rate 0.1 until verification measures precision)
- **Proposed category:** FRAUD INDICATOR
- **Flags:** Recent registration, shared address, agent or officer with other awardees, and high award concentration.

## Method
Score registration age < 1 year at first award, shared-attribute links from `audit/entities/`, and share of the vendor's revenue from one office. Rank, then FDR-control any p-values.

## Expected false positives
High: virtual offices and registered agents are common. Treat as screening only.

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `shell-vendor` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "shell-vendor"`. Save the exact query in `audit/work/detect/<task_id>/shell-vendor.*`.
