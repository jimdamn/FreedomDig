---
name: verification-protocol
description: The five verification tests, the gates that turn results into CONFIRMED, REJECTED or OPEN – NEEDS DATA, and how to record them. Load for any verification work.
---

# Verification protocol

Score each test PASS, FAIL or UNRESOLVED, and write the reasoning (≥20 characters each, concrete, citing record IDs or document IDs).

1. **data — Is the data right?** Re-pull the source records with `scripts/fetch.py`. Confirm the anomaly is not an artifact of joining, normalizing, units or duplication in the extract.
2. **statute — Does a statute allow it?** Multi-year or no-year appropriations, emergency or disaster authorities, statutory sole-source authorities (8(a), urgency, national security), contract types that explain the pattern.
3. **business — Is there a legitimate business reason?** Supply-chain limits, sole-qualified manufacturers, legitimate price escalation, reporting lag.
4. **prior_work — Has anyone looked at it already?** Search GAO, OIG and DOJ releases. If documented, cite the report and remediation status in `previously_identified`; it is not claimed as new. PASS once prior work is cited or none is found. FAIL only if the issue has already been fully fixed.
5. **math — Is the dollar figure right?** Recompute exposure independently into `recomputed_usd`; check overlap with existing findings (hard rule 11).

## Gates (applied by `scripts/gate.py`, never by judgment)
- Any FAIL → `REJECTED`. Reasons feed calibration, so be specific.
- data or math UNRESOLVED → `OPEN – NEEDS DATA`; fill `data_needed` with exactly what would resolve it.
- `FRAUD INDICATOR` needs PASS on all five; otherwise re-categorize (set `final_category` to the category the evidence supports) or leave `OPEN – NEEDS DATA`.
- Otherwise → `CONFIRMED` with `final_category`.

Run `python scripts/gate.py audit/verification/V-<id>.json "<category>"`; exit 0 means the recorded status matches. The guard rejects mismatches on write.

`confidence` (0–100) is for reporting only, never a gate.

## Writing the finding (CONFIRMED only)
`audit/findings/F-<id_prefix><seq>.json` per `schemas/finding.json`; `category` equals `final_category`; every evidence `sha256` must be in `audit/ledger/sources.csv`; `verification.record` = `verification/V-<id>`. `names_entity` must be true whenever the lineage holds an award ID, UEI, subaward or recipient that is not a `TOK:` token, or any UEI, CAGE or address appears; the validator enforces the lineage part. Entity-naming FRAUD INDICATOR or IMPROPER PAYMENT findings go to `audit/restricted/findings/` with `clearance: "pending"`.

**Materiality:** set `program_outlays_usd`. Except for FRAUD INDICATOR, a finding under $1M/yr and under 1% of program outlays is not promoted and fails validation. Keep the verification record, write no finding, and say "below materiality" in the `math` reasoning.
