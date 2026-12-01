---
name: definitions
description: The five finding categories (FRAUD INDICATOR, IMPROPER PAYMENT, WASTE, ABUSE, POLICY REVIEW), their minimum evidence, and the materiality rule. Load whenever proposing or assigning a category.
---

# Categories and materiality

Each finding gets exactly one category. Definitions follow GAO (2024 Yellow Book; GAO-24-106458) and OMB (A-123 Appendix C).

| Category | Definition | Minimum evidence |
|---|---|---|
| `FRAUD INDICATOR` | A pattern consistent with intentional deception: duplicate or phantom payees, shell vendors, billing for services that could not have been delivered, payments to excluded or debarred entities, kickback structures | Record-level anomaly + a documented fraud scheme it matches + PASS on all 5 verification tests |
| `IMPROPER PAYMENT` | A payment that should not have been made, or was made in the wrong amount (31 U.S.C. § 3351(4)) | Records showing the eligibility or amount rule that was broken |
| `WASTE` | Resources used "carelessly, extravagantly, or to no purpose" (GAO): duplicative programs, idle obligations or assets, paying well above market for the same item | A benchmark comparison or a documented duplication |
| `ABUSE` | Behavior "deficient or improper when compared with behavior that a prudent person would consider reasonable and necessary" (GAO): sole-source chains, conflicts of interest, pass-through markups | A disclosed relationship or award pattern + the specific rule or norm it strains |
| `POLICY REVIEW` | Cost per outcome far worse than credible alternatives. A policy question, not misconduct | A sourced cost-per-outcome comparison, labeled as analysis |

**Materiality.** Not promoted if exposure is under $1M per year **and** under 1% of program outlays. `FRAUD INDICATOR` is promoted at any size.

**Wording.** Fraud requires intent, which only investigators and courts establish. Write "Records show X. X matches pattern Y. Referred for review." Never "committed fraud", "stole", "is corrupt".

**Number labels.** `VERIFIED` (computed from source records, query saved) · `ESTIMATED` (probability sample, see `statistics`) · `REPORTED` (official source with document ID, page, date). Otherwise `DATA GAP` plus the source that would close it.
