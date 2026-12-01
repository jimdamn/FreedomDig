# Federal Spending Integrity Audit

A non-partisan, multi-agent framework for auditing U.S. federal spending with Claude Code. It finds anomalies in public spending data, tries to disprove each one independently, and reports only what survives, as indicators for review, never as accusations.

**Status: v0.1, framework release.** The guardrails and scripts are tested. The audit pipeline has not yet been run end to end against live data (see Known gaps).

## Principles

The full rules are in [`CLAUDE.md`](CLAUDE.md). In short:

- **One wrong accusation costs more than ten missed findings.**
- **Read-only.** Agents never contact any government system, company or person.
- **Traceable.** Every number traces to a source file hashed in the ledger and is labeled `VERIFIED`, `ESTIMATED` or `REPORTED`, or the text says `DATA GAP`.
- **Indicators, not verdicts.** Five categories only: FRAUD INDICATOR, IMPROPER PAYMENT, WASTE, ABUSE, POLICY REVIEW.
- **Politically blind.** Party, administration and member identity never enter detection or ranking.
- **Protects individuals and investigations.** Restricted data stays encrypted. Findings that name an entity are held until human clearance.

## How it works

| Agent | Role |
|---|---|
| lead | Plans sprints, writes task cards, triages |
| `ingest` (A1) | Retrieves and normalizes source data via `scripts/fetch.py` |
| `detect` (A2) | Runs anomaly detectors, writes hypotheses |
| `entity` (A3) | Resolves entities, ownership, exclusions |
| `benchmark` (A4) | Compares unit costs against sourced benchmarks |
| `verify` (A5) | Independently tries to disprove each hypothesis (blind to the detector) |
| `report` (A6) | Drafts the staged report, evidence packets, referral memos |

Every sub-agent launch requires a task card (`audit/tasks/T-XXXX.json`). Hooks in `.claude/hooks/` enforce the rules:
- `guard.py` blocks protected-path writes, per-agent write areas, network calls outside `fetch.py`, PII, verdict language and invalid JSON.
- `log.py` appends each action to `audit/log.md` with the acting agent's name.

## Layout

```
CLAUDE.md          rules (human-edited only)
.claude/agents/    sub-agent definitions
.claude/hooks/     guard, logger, session recovery
.claude/skills/    playbooks: phase0, orchestrate, detectors, verification, privacy, ...
schemas/           JSON schemas for task cards, hypotheses, verification, findings
scripts/           fetch, validate, gate, stats, triage, hmac_token, suppress, coverage, budget
tests/             unit tests for hooks and scripts
audit/             per-run workspace, created by Phase 0, never committed
```

## Getting started

Requires Python 3.10+ and Claude Code.

```
pip install -r requirements.txt
python -m unittest discover -s tests
```

Then follow [`STARTER-PROMPT.md`](STARTER-PROMPT.md). Phase 0 builds `audit/`, proposes an access manifest and stops. Before any data is retrieved, a human must:
- install `audit/access_manifest.json`;
- confirm `audit/restricted/` is on encrypted storage.

## Contributing

- **Never commit `audit/` or `inputs/`.** They hold run data, including restricted data. `.gitignore` excludes them; check `git status` before every commit.
- **Run the tests before opening a pull request:** `python -m unittest discover -s tests`.
- **Rule and guardrail changes get extra review.** That covers `CLAUDE.md`, `.claude/`, `schemas/` and `scripts/`. Agents are blocked from editing these paths, so changes come from people.
- **New detectors** go in `.claude/skills/detector-library/<name>/` with a README covering the pattern, data needed, false-positive causes and how to measure precision.
- **No partisan framing** in code, detectors, docs or examples.
- **Never commit credentials.** API keys live in environment variables only.

## Known gaps (v0.1)

- **Pipeline not exercised end to end.** Probes, coverage, detection, verification and reporting have not run on live data.
- **Unverified hosts.** Source hosts in the Phase 0 manifest proposal have not been checked against the live sites.
- **Blocked actions are not logged.** `log.py` runs after successful tool calls only.
- **The lead can write findings.** The lead session can write a schema-valid finding directly. Per-agent restrictions apply only to sub-agents.
- **Bash checks are pattern-based.** They stop accidental misuse, not a determined adversary.

## License

[MIT](LICENSE)
