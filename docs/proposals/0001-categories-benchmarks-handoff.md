# Proposal 0001: Named categories, approved yardsticks, agent launch rule

**Status:** proposed (2026-12-01). Needs a human to apply: every file it touches is human-edited only.
**Patch:** [`0001-categories-benchmarks-handoff.patch`](0001-categories-benchmarks-handoff.patch)
**Tested:** applied to a clean copy of `main`; full suite passes (81 existing + 8 new tests).

## Why

An outside review of `CLAUDE.md` raised three points. We checked each against the code.

| Point | What the code already does | Change |
|---|---|---|
| An agent could invent a sixth category | Already blocked. The hypothesis, verification and finding schemas restrict categories to five; the guard validates every write. | Name the five in rule 6 so humans and agents see them without opening a skill. |
| Waste with poor outcomes needs an objective yardstick | POLICY REVIEW exists ("cost per outcome far worse than credible alternatives") and the benchmark agent must source its benchmarks. **Nothing requires a lead to carry its benchmark, and no human approves which benchmark is used.** | New hard rule 12 with schema and validator enforcement (below). |
| Workers could spawn workers and burn budget | Already blocked. No agent has the Agent tool; the guard refuses launches without a task card or at 80% budget. | One sentence in Working style so the rule is visible. |

Benchmark choice is the most subjective step in the audit: pick a convenient comparator and anything looks wasteful. Rule 12 makes that choice a human decision, recorded and reviewable, the same way access and clearances already are.

## What changes

1. **`CLAUDE.md`**
   - Rule 6 names the five categories.
   - New rule 12, **Approved yardsticks**.
   - New Working style line: only the lead launches agents.
2. **`schemas/hypothesis.json`:** two optional fields:
   - `benchmark`: `benchmark_id`, `metric`, `subject_value`, `benchmark_value`.
   - `duplication_ref`: official report ID, page and date.
   
   Two conditions make them required:
   - POLICY REVIEW requires `benchmark`.
   - WASTE requires `benchmark` or `duplication_ref`.
3. **`schemas/benchmark_registry.json` (new):** the format of `audit/approvals/benchmarks.json`. Each entry has:
   - the metric, unit and value;
   - the comparator and why it's a fair comparison;
   - its source, either a ledger SHA-256 or a REPORTED citation;
   - `approved_by` and `approved_on`.
4. **`scripts/validate.py`:** a hypothesis that cites a benchmark is rejected unless:
   - the registry exists and is valid;
   - the ID is approved;
   - the metric and value match;
   - a hashed source is in the ledger.
   
   The guard already calls `validate.check` on every hypothesis write, so this is enforced at write time.
5. **`.claude/skills/definitions/SKILL.md`, `.claude/agents/benchmark.md`:** instructions to match. The benchmark agent proposes new benchmarks in its work folder and stops; only the human approves them.
6. **`tests/test_benchmarks.py` (new):** 8 tests:
   - POLICY REVIEW without a benchmark;
   - WASTE without either field, and with a duplication reference;
   - other categories unaffected;
   - missing registry and unapproved ID;
   - an approved benchmark passing;
   - metric and value mismatch;
   - a ledger check on a hashed source;
   - an invalid registry.

## Not changed

- The five categories and their definitions.
- The verification gates (`scripts/gate.py`).
- `triage.py`. It already passes `benchmark` through to the verifier (it strips only detector, rationale and priors), so the verifier can re-check the math.

## Apply

```
git apply docs/proposals/0001-categories-benchmarks-handoff.patch
python -m unittest discover -s tests
git add -A && git commit -m "Rule 12: approved yardsticks; name categories; agent launch rule"
```

After applying, create `audit/approvals/benchmarks.json` as `{"benchmarks": {}}` when the first benchmark is approved.
