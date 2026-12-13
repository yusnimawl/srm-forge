# Magnetic generative design with phase coupling built in: plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Date: 2026-12-13. Tracker row "Generative magnetic design" (Rank 5.2).

**Goal:** rank stator and rotor designs on magnetic numbers only, with the mutual coupling between phases in the ranking, before any more heat or cooling work (owner, 2026-12-12: "only the perfect magnetic design of the system, stator and rotor, as generative design before doing any heat or thermal things", and "Build it in" for phase coupling). Heat stands in as the conductor current-density cap plus the 170 A device peak.

**Spec:** `docs/superpowers/specs/2026-12-07-generate-programme-design.md` sections 7 (stage 2), 8 (stage 3) and 9 (stage 4). This plan adds Part A (coupling) ahead of stage 2 and changes two points of stage 2 (section "Changes to the spec" below).

## Why coupling comes first

The drive model (`srmapp.drive.envelope`) simulates phase A alone on the single-phase map and adds the phases with no mutual coupling. The bike designs run mostly continuous conduction (`docs/bike-v1-gates-results.md`), so two or more phases carry current at most angles. The error of that sum is not measured (`docs/r3-loss-results.md`, "Mutual coupling is not modelled"). A ranking on uncoupled torque can put the wrong design first, so the coupled number must be in the goal values, not only in a finalist check.

The stroke solves for iron loss (`srmcore.maps.stroke`) already excite every phase at once. The same solves give the coupled flux of each phase and the coupled torque, so the coupled stroke needs no new solver and no multi-phase map.

## What the check study says (13 Dec)

The read-only look at the 6 check-study finalists (study 7843623a, ratio 15) found: the jacket and spray-nozzle designs ran 23 to 49 K over the 160 degC limit at 6630 r/min, with the hot spot in the winding; the three spray-shaft designs stayed cool but fell about 1 to 3 N·m short of the required torque, because the ripple rule (`turns.ripple_limited`) held the winding current at 156.7 A instead of 170 A. The ripple rule scales as V / (L f), so a higher lowest incremental inductance (more turns, a smaller gap, a longer stack) lets a design use the full 170 A. The magnetic study therefore reports, per design, the ripple-limited current and the lowest L_inc, and Part B adds the ripple-limited current to the design sheet as the stand-in for "current headroom".

## Changes to the spec (builder's calls)

- C1. Torque at base, power at top and ripple (spec 7.1, 7.2) come from the coupled stroke, not from the sum of shifted single-phase torques. Spec 7.2 steps 2 and 3 are replaced by the coupled torque of the all-phase solves.
- C2. The study has a magnetic-only mode (`StudySpec.rate = false`): no thermal rating, finalists are spread over the Pareto front (spec 6.2.2) and are not rated. The current-density cap (`j_limit`, RMS) and the device peak (170 A) are the heat stand-in. Default stays rated, so existing studies keep their run hash.
- C3. Each swept stack (spec 7.3) gets its own coupled stroke at the two goal points only when it is on the cross-section's Pareto set before coupling; the others carry the coupling factor of the nearest coupled stack, with a note. Part B's sweep (B3) measures whether the factor moves with stack; if it moves by more than 1 %, every stack gets its own coupled stroke.

## Part A: coupled stroke (srmapp 0.21.0, srmcore 0.8.1 if `stroke.py` changes)

Method, at one operating point (speed, required torque):

1. Take the least-copper stroke from `min_copper_stroke` on the chosen winding's map (end winding included), as today.
2. Phase currents along one rotor pole pitch: `srmcore.maps.stroke.phase_currents` of the phase-A current, at `stroke_angles` (60 angles).
3. Solve every angle with all phases excited on the reference-turns design (coil current = phase current x turns / (paths x `REFERENCE_TURNS`), as `srmapp.losses` does), keeping psi per circuit and the Arkkio torque of each solve. Scale psi by turns / paths and by the stack ratio, add the end-winding flux L_end x i, scale torque by the stack ratio.
4. Coupled torque: the solved torque along the pitch (it already holds every phase). Mean, ripple (max − min) / mean of shaft torque (torque minus the constant loss torque of builder's call B11).
5. Self-consistency, per phase: the mutual flux of phase j is dpsi_j(theta) = psi_j,coupled − psi_j,self(theta, i_j), with psi_j,self phase A's map read at theta − j·tau/q. The mutual paths differ between phases (pole polarities: the A-B and B-C paths are not the same), so each phase keeps its own current over one rotor pole pitch: dpsi_j is moved into phase A's frame (offset_j(theta_A) = dpsi_j(theta_A + j·tau/q)), the phase-A voltage equation is run again with offset_j as a known flux offset, at the same firing angles and current limit, and the new current is moved back to phase j's angles. The next all-phase solve takes each phase's own current. Repeat steps 3 to 5 until the largest RMS change of a phase current is below 0.5 % or 4 passes. Report the pass count and the last change; a stroke that does not settle, or whose re-run finds no valid stroke for any phase, is marked `coupling_unsettled` and the design is infeasible. The start (step 2) is the drive model's state, every phase carrying phase A's current shifted by its stroke angle; with zero mutual flux it is the answer in one pass.
6. Output `CoupledStroke`: mean shaft torque, ripple, per-phase RMS current and the largest of them, peak current, the per-phase currents and mutual flux of the last solve, the mutual-flux asymmetry between phases, passes, last change, and `coupling_rel` = (coupled − uncoupled mean torque) / uncoupled.

Cost: 60 solves a pass, 1 to 4 passes, at 2 points. A screening map is 320 solves, so the coupled strokes add 40 % to 150 % of a design's map time. The solves warm-start from the previous pass (`stroke_fields(start=)`, as the rating does), so later passes take fewer Newton steps.

Tasks:

- [ ] A1. `srmcore.maps.stroke`: the stroke solve job also returns psi per circuit and the Arkkio torque (cheap, from the solution it already has). New `stroke_values(static, design, angles, currents, ...)` returning `StrokeValues(angles, psi (n_t, q), torque (n_t,))`, cached beside the fields under `strokes/`. Bump `ENGINE_REVISION` only if map numbers change (they do not; the digest pin needs `tools/engine_digest.py --update` if `stroke.py` is in its file set). Tests: on the 8/6 screening mesh, one-phase currents give psi and torque equal to `solve_point` at the same angle to 1e-12; all-phase currents equal the sum of `solve_point` runs only at zero coupling (a linear-iron test design), and differ on the saturated 8/6.
- [ ] A2. `srmapp.drive.coupled`: `coupled_stroke(...)` with steps 1 to 6 above; the voltage re-run reuses `envelope._run` with a per-angle flux offset (new optional argument, zero keeps today's numbers exactly; test that). Tests on the analytic motor of `tests/sil/sil_fixtures.py` style fixtures with an injected mutual flux: zero mutual flux gives `coupling_rel` 0 and one pass; a known constant offset gives the hand-computed current change.
- [ ] A3. `examples/coupling_check.py SETUP.srm-setup.json [--cache-dir DIR] [--workers N] [--uncoupled-fe] [--json PATH]`: for an evaluated setup, at its evaluated stack only, the uncoupled and coupled numbers at base speed (required peak torque) and top speed (required peak power), passes, per-phase RMS currents and the mutual-flux asymmetry. This is the measurement the LattePanda runs on the 6 check-study finalists and the old bike winner. Result goes into `docs/coupling-results.md`. Whether the coupling factor moves with stack (C3) is measured in Part B's stack sweep (B3), which gives each swept stack its own coupled stroke, not here.
- [ ] A4. Report `docs/reports/coupled-stroke.md`, README row, Notion history and Tracker.

Decision after A3 (recorded in `docs/coupling-results.md`): if every |coupling_rel| is under 2 % and one pass is enough, Part B uses one pass. Otherwise it uses the full iteration.

## Part B: stage 2 goals, stack sweep and magnetic-only studies (srmapp 0.22.0, srmweb and `web/` 0.15.0)

- [ ] B1. `srmapp.drive.ripple` (moved from `report.torque_ripple`) computes ripple from a torque trace; the report keeps its finding.
- [ ] B2. Goal values per design: weight (`mass_kg`), torque at base speed and power at top speed from the coupled envelope point, ripple from the coupled strokes at the two required points (spec 7.2 with C1). Hard minimum: required torque and power x margin, on coupled numbers.
- [ ] B3. Stack sweep (spec 7.3 with C3): 5 stacks from the solved stack to the length limit, capped at 1.2 x OD, each with its winding choice, limits, loss proxy, coupled goal values; design ids gain `-s<k>` (B8).
- [ ] B4. `StudySpec.rate` (C2) and Pareto-spread finalists (spec 6.2.2) without rating when `rate` is false.
- [ ] B5. Backfill route (spec 7.4).
- [ ] B6. Web: four goals in the gallery and plots, swept families as lines, ripple and coupling columns on the design sheet.
- [ ] B7. Bike preset gains a "Magnetic only" switch, on by default while the owner's order holds.
- [ ] B8. Report `docs/reports/generate-2.md`, project doc, Tracker, wiki owner summary.

## Part C: stage 3 optimiser

As spec section 8, on the four coupled goals, with the magnetic-only study as the evaluator. Its own plan once Part B merges. The 4-night test runs on the LattePanda.

## Part D: stage 4 shapes

As spec section 9 (spline stator poles, rotor elastic FE in `srmcore/solvers/elastic.py`, Refine). Its own plan. Refine uses the coupled stroke's fields at the base-speed peak point for its |B| threshold, since no rating exists in magnetic-only mode.

## LattePanda work while this is built

1. Running now (asked by the earlier audit thread, approved by the owner): a read-only look at why the 6 check-study finalists failed, then a study with aluminium coils and base speed at half of top speed. It runs on merged code and needs nothing from this plan.
2. After A3 merges: `examples/coupling_check.py` on the 6 check-study finalists and the old ratio-15 winner (setups in the study folders). About 1 to 3 h each on 16 cores.
3. After Part B merges: the first magnetic-only study over ratios 8, 12 and 15.

## Global constraints

Same as `docs/superpowers/plans/2026-12-07-generate-stage-1.md` (layering, fast suite under 30 min with no FE solve in a fast test except tiny screening meshes already used by the suite, generated `schema.ts`, Graphite theme, comments explain code as it is now). Merged code reaches the LattePanda only when no study runs there.
