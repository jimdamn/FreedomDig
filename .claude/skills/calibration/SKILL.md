---
name: calibration
description: "Phase 2 calibration, once per sprint: analyze rejections, tighten detectors, record measured precision, re-run once, and report yield. Load after verification and reporting finish."
---

# Calibration (Phase 2, once per sprint, one pass only)

1. **Rejections.** Read `REJECTED` verification records for the sprint. Group the failing test and reason by detector (`audit/triage/status.json` links ids; the lead may read `audit/hypotheses/` to see detectors, verifiers may not).
2. **Precision.** Per detector: confirmed / (confirmed + rejected). OPEN – NEEDS DATA is excluded. Write `audit/detectors/precision.json` (`{"<detector folder name>": rate}`). It is the single source of measured precision: `triage.py` ranks with it and detect reads it for `prior_hit_rate`. Agents cannot edit the skill READMEs.
3. **Tighten.** For thresholds that caused repeated false positives, write the change and its reason in `audit/detectors/CHANGELOG.md`. Turn each confirmed pattern into a tested detector script in `audit/detectors/`.
4. **Re-run once** on previously audited data and record the result. No second pass.
5. **Yield report** (in STATE.md and at the checkpoint): hypotheses generated, deduplicated, triaged, confirmed, rejected, deferred; confirmed dollars by label (never summed across labels); precision per detector; budget used.

You may revise task-card templates. Never modify the hard rules, `definitions`, `statistics` or `verification-protocol`.

## Next sprint (Phase 3 onward)
Rank remaining accounts with `coverage` (improper-payment rate × outlays, plus GAO High-Risk status) and propose the next sprint at the checkpoint.
