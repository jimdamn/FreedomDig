---
name: coverage
description: "Whole-government coverage ledger: building it, choosing sprint accounts, updating statuses, and the completion test. Load when planning a sprint or closing one."
---

# Coverage

Scope is the entire federal government, tracked by federal account in `audit/coverage.json` (`scripts/coverage.py`). A sprint is a bundle of accounts.

## Statuses
`UNSCANNED` → `SCREENED` (every applicable detector has run on the account) → `TRIAGED` (its hypotheses went through triage and verification) → `VERIFIED`. Also `EXEMPT-CLASSIFIED` (set at build from `classified=1`; record only the public top-line, `OUT OF SCOPE – CLASSIFIED`) and `DATA-GAP` (counts as reached only with `--gap-note` naming what is missing).

## Commands
- Build once: `python scripts/coverage.py build --accounts inputs/accounts.csv --out audit/coverage.json`
- Choose a sprint: `python scripts/coverage.py prioritize --coverage audit/coverage.json --budget-accounts N --explore 0.1 --seed <sprint number>` → accounts grouped by agency. EV = |outlays| × max(improper-payment rate, 0.05 if GAO High-Risk, 0.01), and screened accounts count at one quarter. 10% of picks are random unscanned accounts so low-EV areas are not ignored forever.
- Update: `python scripts/coverage.py set --coverage audit/coverage.json --account X --status SCREENED`
- Progress: `python scripts/coverage.py report`

## Done
The audit is complete when `report` shows `complete: true`: every non-classified account is at least SCREENED, and every account over $1B or on the GAO High-Risk List is at least TRIAGED (or DATA-GAP with a note).

Account ranking never uses political identity.
