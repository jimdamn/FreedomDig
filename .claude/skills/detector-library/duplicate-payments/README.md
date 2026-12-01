# duplicate-payments

- **Type:** deterministic (default prior hit rate 0.5 until verification measures precision)
- **Proposed category:** FRAUD INDICATOR or IMPROPER PAYMENT
- **Flags:** Same payee, same amount, within a 30-day window; or the same invoice number under different award IDs.

## Method
Exact key match on (payee UEI or token, amount, invoice) within the window. Exclude recurring fixed-amount payments (rent, payroll-like, scheduled grant drawdowns) by requiring the pair to fall outside the account's normal schedule.

## Expected false positives
High for recurring fixed payments and corrections that reverse a prior payment. Net out reversals before flagging.

Before the first run, write the expected false positives at the base rate in the run's workpaper: flags × (1 − prior hit rate), using the prior above or a cited OIG/GAO rate.

## Measured precision
`audit/detectors/precision.json` under the key `duplicate-payments` (written by calibration). Use it as `prior_hit_rate` when present.

## Output
One `audit/hypotheses/H-A2-<id_prefix><seq>.json` per candidate, with `detector: "duplicate-payments"`. Save the exact query in `audit/work/detect/<task_id>/duplicate-payments.*`.
