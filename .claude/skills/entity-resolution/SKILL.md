---
name: entity-resolution
description: Rules for resolving entities (UEI, CAGE, EIN, NPI), parents and shared attributes, exclusion checks as of action date, and handling individuals. Load for entity agent work.
---

# Entity resolution

## Identifiers and match confidence
| Level | Basis | Use |
|---|---|---|
| exact | same UEI, CAGE, EIN or NPI | may support a finding |
| strong | same normalized legal name **and** same normalized address, or SAM-reported parent/child | may support a finding with a note |
| weak | name similarity, shared phone or agent only | screening only; never cited alone |

Normalize names (case, punctuation, suffixes like LLC/INC) and addresses (USPS abbreviations, suite numbers) in code, and save the normalization script in `audit/work/entity/<task_id>/`.

## Outputs (`audit/entities/`)
- `entities.csv`: entity_key, UEI, CAGE, parent UEI, registration date, status.
- `links.csv`: entity_key_a, entity_key_b, link type (shared address / agent / officer / parent), confidence, source sha256.
- `exclusions.csv`: entity_key, list (SAM, LEIE, CMS), start, end, action dates affected.

## Exclusions
Check status **as of each action date**: excluded if start ≤ action date and (no end or end > action date). Reinstated entities are not excluded for later dates.

## Individuals
Individual NPIs, sole proprietors and EINs that may be SSNs are individuals. Their raw IDs and names stay in `audit/restricted/entities/`; elsewhere use `scripts/hmac_token.py` tokens (`TOK:...`). Officers are referenced by token only.

## Pass 2 (influence context)
For confirmed findings only: LDA filings and FEC records for the entity, as dated disclosed facts with source hashes. Never imply motive. Never feed this back into detection or ranking.
