---
name: detector-library
description: Index of anomaly detectors (duplicate payments, threshold splitting, excluded entities, shell vendors, layered subcontracting, unit-price outliers, health billing, stale obligations, program overlap, recurring Single Audit findings). Each has its own README.
---

# Detector library

Each detector has its own folder with a README. Read only the READMEs for detectors on your task card.

| detector | type | proposed category | what it flags |
|---|---|---|---|
| `duplicate-payments` | deterministic | FRAUD INDICATOR or IMPROPER PAYMENT | Same payee, same amount, within a 30-day window; or the same invoice number under different award IDs. |
| `threshold-splitting` | deterministic | ABUSE | Several purchases from one vendor by one office, each just under a threshold, whose sum exceeds it. |
| `excluded-entity` | deterministic | IMPROPER PAYMENT or FRAUD INDICATOR | Payments or awards to entities excluded, debarred or revoked on the action date (SAM exclusions, LEIE, CMS revocations). |
| `shell-vendor` | statistical | FRAUD INDICATOR | Recent registration, shared address, agent or officer with other awardees, and high award concentration. |
| `layered-subcontracting` | statistical | ABUSE or WASTE | The prime passes most work to subcontractors while keeping a large markup. |
| `unit-price-outlier` | statistical | WASTE | Unit prices far above comparable awards. |
| `health-billing` | deterministic | IMPROPER PAYMENT or FRAUD INDICATOR | Medicare/Medicaid: physically impossible services per beneficiary or provider per day; billing after death or exclusion; peer-group outliers. |
| `stale-obligations` | deterministic | WASTE | Unliquidated or expired obligations held more than 2 years with no activity. |
| `program-overlap` | statistical | WASTE or POLICY REVIEW | The same beneficiaries, purpose and outcomes funded through several accounts. |
| `recurring-single-audit` | deterministic | WASTE or IMPROPER PAYMENT | Single Audit findings that recur for the same grantee. |

New or tightened detectors come only from `calibration`, with a CHANGELOG entry in `audit/detectors/CHANGELOG.md`.
Party, administration and member identity never enter any detector.
