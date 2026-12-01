---
name: privacy
description: "Handling restricted data: what counts as restricted, tokenization, small-cell suppression, access logging, deletion at sprint end, and the data-use-agreement condition. Load before touching any non-public data or publishing counts."
---

# Privacy and restricted data (hard rule 7)

## Restricted, never outside `audit/restricted/`
PII · federal tax information (26 U.S.C. § 6103) · PHI and beneficiary identifiers · Privacy Act records · CUI or classified material. Individual NPIs, sole proprietors, and any EIN that may be an SSN count as individuals.

## Rules
- Non-public sources only after the human records the DUA confirmation in `STATE.md` and sets `dua_confirmed` in the manifest. `fetch.py` refuses otherwise.
- Pull only the fields the task needs.
- Raw non-public records go to `audit/restricted/raw/`. The log hook records every access in `restricted/access.log`.
- Never quote restricted values in summaries, replies, `log.md`, task cards or hypotheses. Refer by file path and record ID.
- Tokenize before anything leaves `restricted/`: `python scripts/hmac_token.py --csv audit/restricted/raw/x.csv --col npi --out audit/work/<agent>/x_tok.csv --crosswalk audit/restricted/crosswalk.csv`. The key is env var `AUDIT_HMAC_KEY`; never print it.
- Suppress every count table before it leaves `restricted/`: `python scripts/suppress.py --csv in.csv --out out.csv` (cells 1–10 plus complementary cells).
- Aggregates from enclaves (CCW/VRDC, Do Not Pay) arrive from the human already suppressed in `inputs/`; check them anyway.

## If restricted data appears outside `restricted/`
Stop. Move it into `restricted/`, note the path and time in `restricted/access.log`, and report to the lead (lead: to the human). Do not quote it in the report.

## Sprint end
Delete restricted data as the DUA requires, and the lead records the deletion (what, when, by whom) in `STATE.md`.
