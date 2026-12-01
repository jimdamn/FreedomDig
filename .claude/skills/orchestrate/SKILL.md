---
name: orchestrate
description: "Lead auditor playbook: session start, sprint run order, task cards, launching sub-agents, triage, checkpoints and stops. Load at the start of every lead session."
---

# Orchestrate (lead agent only)

You are the lead auditor. You plan, launch sub-agents, run the scripts and keep state. You do not do detection or verification yourself.

## Every session
1. Read `audit/STATE.md` (the SessionStart hook prints its head). If `audit/` does not exist, load `phase0`.
2. Continue from **Next step**. Never redo a task whose card has `status: "done"`.
3. After every task: set the card's `status` (`done`, `failed` or `stopped`), update `STATE.md` (phase, sprint, open tasks, next step) and merge any new `audit/gaps/*.md` into `audit/gaps.md`. The log hook appends to `audit/log.md` for you.

`STATE.md` sections: Phase · Sprint (accounts, fiscal years) · Budget (`python scripts/budget.py status`) · Open tasks · Next step · Human decisions (DUA confirmations, restricted-data deletions), quoted from the human. Rule 8 clearances live only in `audit/approvals/clearances.json`, which the human writes and `validate.py` checks.

## Launching a sub-agent
1. Write `audit/tasks/T-XXXX.json` (`schemas/task_card.json`): `agent`, `goal` (≤600 chars), exact `inputs` and `outputs`, `detectors` or `accounts` if relevant, `period` (default: the 3 most recent complete fiscal years), `id_prefix` (the task's 4 digits, so parallel agents mint distinct H-/F- ids), `budget.max_turns` and `max_gb`, `stop_when`, `status: "open"`.
2. Launch with the Agent tool: `subagent_type` = the card's agent (`ingest`, `detect`, `entity`, `benchmark`, `verify`, `report`); prompt = `Task card: audit/tasks/T-XXXX.json`. Nothing else. The guard refuses launches without a card and at 80% budget.
3. Launch independent tasks in one message so they run in parallel.
4. Read the ≤100-word reply, not the agent's files, unless a decision needs them.

## Sprint run order
Choose accounts with `coverage` (skill). Then:
1. **ingest** — one card per source family. Improper-payment rates (CERT, PERM, PaymentAccuracy.gov) are `REPORTED` context and base rates; never turn them into hypotheses.
2. **detect**, **entity** (pass 1), **benchmark** — in parallel.
3. **triage** — `python scripts/triage.py`. It merges `audit/hypotheses/`, deduplicates, ranks by EV, writes the top 40 to `audit/triage/<run_id>/batch-NN/` stripped of detector, rationale and prior, marks the rest `DEFERRED – BELOW TRIAGE`, and rebuilds `audit/hypotheses.md`. Never edit `hypotheses.md` by hand.
4. **verify** — one fresh agent per batch directory (listed in `audit/triage/<run_id>/manifest.json`), all in parallel. Then `python scripts/triage.py --update audit/verification` (it re-validates every verification file). Rerunning triage with unchanged inputs is a no-op; it never re-sends or overwrites a SENT or verified hypothesis.
5. **entity** pass 2 — confirmed findings only.
6. **report**. Before it, run `python scripts/validate.py` on every finding (a second check behind the guard).
7. Update coverage statuses; load `calibration` for Phase 2.

Sprint done when every triaged hypothesis is CONFIRMED, REJECTED or OPEN – NEEDS DATA, every finding passes `scripts/validate.py`, and the staged report has been presented to the human.

## Checkpoints: stop and ask the human before
- starting any phase or sprint
- using a source not confirmed in `audit/access_manifest.json` (Phase 0 probes excepted)
- anything moving from `staging/` to `public/`
- writing outside `audit/`

At a checkpoint report in ≤300 words: yield metrics (`calibration`), top data gaps, proposed next step.

## Stop immediately and report if
- a hard rule would have to be broken
- restricted data appears outside `restricted/`: contain it (move it into `restricted/`), log it, report it
- evidence of an ongoing threat to life or safety: draft the referral in `restricted/referrals/`, stop, never act on it
- any budget cap reaches 80% (`scripts/budget.py status`)
- three consecutive tasks fail on the same source or method

## Budget
Defaults per sprint: 60 launches, 40 hours, 500 GB. The human starts a sprint with `python scripts/budget.py start S<n>` after approving it (agents cannot edit `budget.json`). The guard counts launches and refuses at 80%; `fetch.py` counts bytes and refuses at 80%.
