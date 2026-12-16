# Magnetic design: single-pulse search

Merged 2026-12-16, PR #69. Versions after the merge: srmapp 0.24.0, srmweb and `web/` 0.16.0 (srmcore stays 0.8.0).
Plan `docs/superpowers/plans/2026-12-15-single-pulse-search.md`. Detailed results `docs/coupling-results.md`, "Phase overlap and single pulse" and "Single-pulse search: probe and first study".

## Goal

Let a magnetic-only study search designs that reach their torque with low phase overlap, because the bike designs reach it only with every phase on, where real cross-saturation makes the coupled model unusable. Done when the switch reaches every stroke the search chooses, the coupled check stays the gate, and the suites pass.

## What shipped

- `continuous` keyword on `drive.envelope.envelope`, `min_copper_stroke` and `_strokes`: false skips the periodic (continuous-conduction) pass, so only single pulses are candidates. `envelope(continuous=False).torque` equals the default envelope's `torque_single_pulse` exactly.
- `turns.choose_turns`, `uncoupled_on_map`, `coupled_on_map`, `goals.stack_goals` and `evaluate_stage2` pass it on; `_drive_key` holds it.
- `GoalSettings.single_pulse` (default false, left out of the repr; `study.run_hash` adds it when set). The scan, the stack solve, the sweep and every envelope use it. The coupled passes are not restricted; an unsettled one still makes the stack infeasible.
- Refusals: `SearchSettings` with `thermal` or `loss_only`, `evaluate_stage2` with either, and `StudySpec` with `rate` true.
- `Goals.phases_on_base` and `_top` (mean number of phases above 10 % of the winding current limit over the uncoupled stroke) and `single_pulse` in the design lines and `DesignLineOut`, a report only.
- Generate form: "Single pulse only" switch under Magnetic only (on for the bike preset, `StudyPresetOut.single_pulse`); `BikeSpec.single_pulse` sets the preset default.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Probe: cached ratio-15 designs that reach the requirement on single pulses | 0 of 35; best 0.961 (8/6, aluminium coils, base at half top speed) | LattePanda, cached maps, `runs/coupling/single-pulse-probe/` |
| First single-pulse study, 8 candidates, spec settings | 0 of 6 feasible; best 0.79; 23 min | LattePanda, branch cdb63e9, `runs/single-pulse-smoke/` |
| Coupled check on single pulses (three bike designs) | settles at -2 to -5 % where it converges | `docs/coupling-results.md` |

## Decisions

- 2026-12-15, owner: search low-overlap designs (chosen over accepting less torque).
- 2026-12-16, owner: next studies use aluminium coils; base speed from about 9 000 to 13 000 r/min is fine.
- 2026-12-15, builder: the rating and the loss proxy keep continuous conduction, so single pulse is refused with either.

## Open after this step

- No single-pulse design meets the bike requirement yet; studies with aluminium coils at base share 0.5 and 0.65 are queued on the runner (HANDOFF section 6.1).
- Cases and setup files opened from a single-pulse study still evaluate with continuous conduction (Tracker row).
- At 20 A/mm² RMS the cap alone limits torque on 22 of the 35 probe designs.
- The joint coupled stroke for continuous conduction is parked (HANDOFF section 6.1b).

## Evidence

CI on the merged head 7da0632: 9 jobs green (fast suite on 3.12 and 3.14 in four parts, web). Before the review: `tests/app` fast 979 passed, `tests/web` 411 passed, vitest 465 passed, `npm run build` OK. An independent review found nothing blocking; its two should-fix points (run-hash wording, refusing single pulse with a rating or the loss proxy) are in the PR. Targeted tests after the fixes: 174 passed.
