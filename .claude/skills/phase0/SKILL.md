---
name: phase0
description: "Phase 0 setup: build the audit workspace, propose the access manifest, run read-only probes, and stop at the data-use-agreement checkpoint. Load when audit/ does not exist or STATE.md says Phase 0."
---

# Phase 0: access and setup (ends at a human checkpoint)

1. **Workspace.** Create `audit/` with `STATE.md`, `gaps.md`, `log.md`, and the directories `tasks/ ledger/ entities/ hypotheses/ verification/ findings/ detectors/ triage/ work/ gaps/ staging/ restricted/`. Ask the human to confirm `audit/restricted/` is on encrypted storage before anything non-public is pulled.
2. **Inputs.** Hash every file in `inputs/` into `audit/ledger/sources.csv` before use (Python `hashlib`; one row per file). Read `inputs/credentials.md` for the *names* of credential env vars only.
3. **Proposed manifest.** `audit/access_manifest.json` is human-edited (the guard blocks agents). Draft `audit/access_manifest.proposed.json` from `reference/sources.md`, same format:
   `{"sources": {"usaspending": {"public": true, "confirmed": false, "hosts": ["api.usaspending.gov"]}}}`
   Ask the human to review and install it as `access_manifest.json`.
   **Stop here until the human has installed `access_manifest.json`.** `fetch.py` refuses to run without it.
4. **Probes.** For each public source, one minimal read-only call: `python scripts/fetch.py --source <id> --url <url> --probe` (1 MB cap). Never probe a non-public source; record the access status the human gives you.
5. **`audit/access_manifest.md`.** One row per source: confirmed?, public or non-public, method, coverage dates, row counts, limits, probe file hash.
6. **Gaps.** Log in `gaps.md` the DATA Act reporting lag for the latest fiscal year, and every failed probe.
7. **Coverage.** Build `audit/ledger/accounts.csv` from fetched federal account data (USAspending federal accounts / Treasury) with columns `account_id,agency,outlays,high_risk,ip_rate,classified` (high_risk from the GAO High-Risk List, ip_rate from PaymentAccuracy.gov), then `python scripts/coverage.py build --accounts audit/ledger/accounts.csv --out audit/coverage.json`. Never write to `inputs/`; it holds the human's files. See the `coverage` skill.
8. **Proposals.** Sprint 1 accounts (`coverage.py prioritize`), sampling frames per the `statistics` skill (frame, strata, n, seed), and the budget split across agents.

## Checkpoint (stop here)
Present in ≤300 words: the manifest, failed probes, Sprint 1 accounts, sampling plan, budget. The human must:
- install `access_manifest.json` with `confirmed: true` per usable source;
- for each non-public source, record in `STATE.md` that the data-use agreement (e.g. CMS DUA, 26 U.S.C. § 6103 authority) permits this AI service to process it, and set `dua_confirmed: true` in the manifest;
- approve Sprint 1 and the budget, and start it with `python scripts/budget.py start S1`.

No non-public data and no Phase 1 work until the human confirms.
