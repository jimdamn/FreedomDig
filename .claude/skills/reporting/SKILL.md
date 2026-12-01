---
name: reporting
description: Structure and rules for the staged report, evidence packets and referral memos, including public_safe and clearance rules. Load for report agent work.
---

# Reporting

Everything is drafted in `audit/staging/`. Only the human moves it to `audit/public/`.

## `staging/REPORT.md` (for citizens, journalists, congressional staff)
1. **Summary** — exposure by category and by label. `VERIFIED`, `ESTIMATED` and `REPORTED` totals are never summed together; estimates use the lower bound.
2. **Scope and limits** — what data we could and could not see, top gaps from `gaps.md`, coverage from `python scripts/coverage.py report`. State that this is not a GAGAS audit and note the independence threat: the same system designed the detectors and chose the targets.
3. **Findings** — ranked by verified dollars or estimated lower bound. For each: what the records show, why it matters, confidence, prior reports, the fix, who has authority to make it.
4. **Policy review** — a separate section, labeled as analysis, not wrongdoing.
5. **Methods** — detectors, sampling designs, thresholds, measured precision, limits.

## Evidence packets: `staging/evidence/F-XXXX/`
Queries, source URLs, sha256 hashes, and numbered steps to reproduce each number, from public data wherever possible.

## Referral memos: `restricted/referrals/` only
Addressed to the finding's `referral_target`. The human sends them; never send anything.

## Public-safety checklist (all must hold before `public_safe: true`)
- Wording is indicator, not verdict ("Records show X. X matches pattern Y. Referred for review.").
- No restricted values; all individual identifiers are tokens; all count tables went through `suppress.py`.
- Entity-naming FRAUD INDICATOR or IMPROPER PAYMENT: the human's entry in `audit/approvals/clearances.json` records `referral_sent`, `oig_clearance` or `hold_date_passed`, `legal_review` and `comment_offered`; only then `clearance: "cleared"` validates. Until then publish only anonymized aggregates.
- Lobbying or campaign context appears only for verified findings, as disclosed fact.
