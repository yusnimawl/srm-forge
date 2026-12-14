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

- [x] B1. `srmapp.drive.ripple` (moved from `report.torque_ripple`) computes ripple from a torque trace; the report keeps its finding.
- [x] B2. Goal values per design: weight (`mass_kg`), torque at base speed and power at top speed from the coupled envelope point, ripple from the coupled strokes at the two required points (spec 7.2 with C1). Hard minimum: required torque and power x margin, on coupled numbers.
- [x] B3. Stack sweep (spec 7.3 with C3): 5 stacks from the solved stack to the length limit, capped at 1.2 x OD, each with its winding choice, limits, loss proxy, coupled goal values; design ids gain `-s<k>` (B8).
- [x] B4. `StudySpec.rate` (C2) and Pareto-spread finalists (spec 6.2.2) without rating when `rate` is false.
- [x] B5. Backfill route (spec 7.4).
- [x] B6. Web: four goals in the gallery and plots, swept families as lines, ripple and coupling columns on the design sheet.
- [x] B7. Bike preset gains a "Magnetic only" switch, on by default while the owner's order holds.
- [ ] B8. Report `docs/reports/generate-2.md`, project doc, Tracker, wiki owner summary.

## Part B backend: tasks in detail

This section covers B1 to B5, one pull request: srmapp 0.22.0, srmweb 0.15.0 (backfill route and the new design-line fields only), srmcore unchanged (0.8.0, no engine file touched, so no `ENGINE_REVISION` or digest change), `web/` unchanged except the generated `web/src/api/schema.ts`. B6 to B8 (gallery, plots, design sheet, bike preset switch, report) are the next pull request.

### Data flow

The stage-2 goals are computed inside `evaluate_stage2`, where the raw map, the reference-turns design, the stack-solve scans and the winding choice already are; the study layer only writes lines. With `SearchSettings.goals` set:

1. Map, end winding and stack solve as today. The solved stack is stack 0.
2. Stack sweep (B3): stacks `linspace(s0, top, goals.stacks)`, top = `generator.stack_top(machine, req.max_length_m)` (1.2 x OD, or less so that stack plus both end windings stay within the length limit; the candidate's own stack under `stack_solve`). Stacks within 1e-9 m of one another are one stack. Each stack gets the exact restack of the raw map plus its own end winding, its own winding scan (a scan the stack solve already made at exactly that stack is reused: the top stack always is), its own limits, mass and, in loss-only mode, its own loss proxy, through the same tail as the plain evaluation (`_finish`).
3. Uncoupled goal points (no field solve) per stack, at the two points of spec 7.2: base speed with the required peak torque, top speed with the required peak power (torque = P / omega_top). `drive.coupled.uncoupled_on_map` returns the least-copper stroke at EM torque = required x (1 + `RATED_ALLOWANCE`) on the winding's capped map, its shaft-torque trace at the stroke angles (phases summed, no coupling) and its ripple. No stroke at a point: the stack fails the hard minimum there.
4. C3: the stacks on the cross-section's Pareto set before coupling (EM-feasible stacks with both points, over mass lower, envelope torque at base higher, envelope power at top higher, uncoupled ripple lower) get their own `coupled_stroke` at both points; with `goals.couple = "all"` every EM-feasible stack with both points does. The static mesh of the reference-turns design is built once per cross-section, and only when a coupled stroke runs. The all-phase solves get the evaluation's `solver`, `workers`, `cache_dir` and `cancel` (a cancel inside a solve gives status `cancelled`, as a cancelled map does).
5. Goal values per stack (C1): `torque_base_nm` = envelope torque at base x (1 + the base point's EM coupling), `power_top_w` = envelope power at top x (1 + the top point's EM coupling), where the EM coupling is the coupled-minus-uncoupled mean shaft torque over the uncoupled EM torque (shaft plus the loss torque, `goals.em_coupling`; the envelope is EM torque, while `coupling_rel_*` is the shaft-torque change shown on the lines), `ripple_base` and `ripple_top` the coupled ripples, `ripple` the larger. A stack without its own stroke carries `coupling_rel_*` of the nearest coupled stack (by stack length, the shorter on a tie) and its ripple is its own uncoupled ripple plus the coupled-minus-uncoupled ripple of that stack; `coupling_from` names the stack (`s<k>`) and a note says so. Own strokes have `coupling_from = "own"`.
6. Hard minimum on the coupled numbers: `torque_base_nm` >= margin x required torque and `power_top_w` >= margin x required power (margin = `resolved_margin`); no stroke at a point, an unsettled coupled stroke (own, or the stack it carries from), or a failed all-phase solve makes the stack infeasible with a `goals.reason` that `binding` reports first.
7. The stack-0 evaluation is returned with the other stacks in `Evaluation.sweep`; every evaluation carries `goals` (`Goals`). Ids become `<candidate id>-s<k>`, and `Goals.cross_section` is the candidate id.

`run_search` is unchanged except that it passes `goals=settings.goals`: one evaluation per candidate, so the budget, the per-pole-set cap and the same-failure stop count cross-sections, by the stack-0 feasibility.

### B1. Ripple in `srmapp.drive.ripple`

- New `src/srmapp/drive/ripple.py`: `ripple(torque) -> float` ((max - min) / mean, NaN when the mean is not positive; moved from `drive.coupled`) and `torque_ripple(torque, n_phases) -> float | None` (moved from `report`, the phase-A trace summed over the phases by `envelope.line_current`).
- `report.py` imports `torque_ripple` from there (its finding and the name `report.torque_ripple` stay); `coupled.py` imports `ripple` from there (`coupled.ripple` stays).
- Tests `tests/app/test_drive_ripple.py`: a flat stroke gives 0; a hand-built square stroke gives its known value; a non-positive mean gives NaN / None; the report and the coupled module use the same functions (identity).

### B2. Goal values on coupled numbers

- `src/srmapp/goals.py`: `GoalSettings` (frozen Pydantic, `extra="forbid"`): `stacks` 1 to 10, default 5; `couple` `"pareto"` (default, C3) or `"all"`; `max_passes` 1 to 8, default `MAX_PASSES` (4); `n_angles` default 60. `PointGoal` (one point: rpm, required, uncoupled torque and ripple, coupled torque and ripple, `coupling_rel`, passes, last change, `unsettled`, `reason`). `Goals` (one stack: `cross_section`, `stack_index`, `stack_m`, `torque_base_nm`, `power_top_w`, `ripple_base`, `ripple_top`, `ripple`, `ripple_uncoupled_base`, `ripple_uncoupled_top`, `ripple_uncoupled`, `coupling_rel_base`, `coupling_rel_top`, `coupling_passes`, `coupling_unsettled`, `coupling_from`, `coupling_spread`, `i_ripple_limited_a`, `l_inc_min_h`, `meets`, `reason`). Pure helpers: `goal_points(req)`, `before_coupling_front(...)`, `nearest(...)`, `stack_goals(...)`.
- `drive.coupled.uncoupled_on_map(result, machine, bus_voltage, resistance, current_limit, rpm, required_nm, angles)`: the first part of `coupled_on_map` (no solve); `coupled_on_map` calls it, so its numbers do not change (the existing coupled tests hold them).
- `turns.lowest_l_inc(result, machine, w, current)`: the lowest L_inc at `current` the ripple rule uses (`_ripple_inductance`, `_lower_inductance`); NaN when the map has none. `i_ripple_limited_a` is the chosen winding's current (already ripple-limited by `choose_turns`).
- `evaluate_stage2(..., goals: GoalSettings | None = None, stack_m: float | None = None, coupled_solve=None)`: `stack_m` evaluates at that stack on the restacked map (no solve; the reference for the sweep test); `coupled_solve(static, ref, w, machine) -> PhaseSolve` replaces `drive.coupled.fe_solve` (tests). The tail after the winding choice moves to `_finish` unchanged, so a run without `goals` gives the same evaluation as before (the existing evaluate, stack-solve and scan-equality tests hold it).
- `Evaluation` gains `goals: Goals | None = None` and `sweep: tuple[Evaluation, ...] = ()`.
- `study.design_line` adds `cross_section`, `stack_index`, `stack_m` (already there), `torque_base_nm`, `power_top_w`, `ripple_base`, `ripple_top`, `ripple`, `ripple_uncoupled_base`, `ripple_uncoupled_top`, `ripple_uncoupled`, `coupling_rel_base`, `coupling_rel_top`, `coupling_passes`, `coupling_unsettled`, `coupling_from`, `coupling_spread`, `i_ripple_limited_a`, `l_inc_min_h`, `coupled_meets` and `goals_reason`, all None on a line without goals. `binding`: an infeasible stage-2 line names `goals_reason` after a failed hard limit and a stage-1 reason; a feasible one takes its torque and power headroom from `torque_base_nm` and `power_top_w`.
- Tests `tests/app/test_app_goals.py` on the synthetic map with an injected all-phase solve (no FE): zero mutual flux gives `coupling_rel` 0, `torque_base_nm` = envelope torque and `ripple` = uncoupled ripple; a torque factor below 1 that drops the coupled torque under margin x required makes the design infeasible with binding "coupled torque"; an unsettled stroke and a point with no stroke make it infeasible with their reasons; `i_ripple_limited_a` equals the winding current and `l_inc_min_h` equals `ripple_half`'s inductance.

### B3. Stack sweep

- `sizing.generator.stack_top` (the old `_stack_top`, now public) gives the sweep's top.
- In `evaluate_stage2` with `goals`: the stacks of step 2, each through `_finish`, then steps 3 to 7. The stack-0 note is the stack-solve note; every stack's notes start with "stack sweep k of n".
- C3 switch: `GoalSettings.couple`. The measurement C3 asks for: every coupled line carries `coupling_rel_base/top` and every line of a cross-section carries `coupling_spread`, the largest difference of `coupling_rel` (base or top) between the cross-section's own coupled stacks (None with fewer than two). A study with `couple = "all"` gives every stack its own stroke, so the spread there is the measured movement; if it is above 0.01 the default becomes `"all"` (a later owner call, recorded in the step report).
- Owner call (open): under `couple = "pareto"` the before-coupling Pareto set over mass, torque, power and ripple almost always holds every swept stack (mass and torque both rise with the stack), so "pareto" couples nearly every stack and saves little against "all"; whether to narrow the set (for example by dropping ripple or mass from it) is the owner's choice.
- Tests in `tests/app/test_app_sweep.py`: the stacks run evenly from the solved stack to the top and dedupe; the top scan is reused (one scan per distinct stack); a sweep line equals a separate `evaluate_stage2(stack_m=s_k, goals=GoalSettings(stacks=1, couple="all"))` to 1e-12 (ratios, mass, winding, envelope arrays, goal values); ids are `<id>-s<k>` with `cross_section` the candidate id; under `"pareto"` a stack off the before-coupling front carries the nearest stack's factor (`coupling_from`, note), under `"all"` none does.

### B4. Magnetic-only studies: `StudySpec.rate` and `StudySpec.goals`

- `StudySpec.rate: bool = True` and `StudySpec.goals: GoalSettings | None = None`. `rate = False` without `goals` takes `GoalSettings()` (magnetic-only always has the stage-2 goals). `settings_for` puts `goals` into `SearchSettings.goals` (a field with `repr=False`) and, with `rate = False`, sets `loss_only = False` (C2: no thermal anywhere, so no loss proxy either; `thermal` is already off in every study search).
- `run_hash`: the hashed text is unchanged when `settings.goals` is None, so a default spec hashes exactly as before (`test_bike_example_keeps_run_hashes` holds it); with goals, `goals=<repr>` is appended; `rate = False` changes `loss_only`, so it changes the hash too.
- Lines: `design_line(..., magnetic_only=)` writes `magnetic_only`; `run_all` writes the lines of every swept stack, stacks 1 to n-1 first and stack 0 last, skipping ids the run already has (a resume after a stop between them writes the missing lines once). The stack-0 line carries the evaluation time; the others carry 0. The resume map (`PriorEvaluation`) is keyed by `cross_section` of the stack-0 lines (by `id` on lines without one).
- Finalists: `pick_finalists(designs, k)`: magnetic-only lines use the Pareto spread (C10) of spec 6.2.2 (`pareto_finalists`: feasible lines with the four goals finite, front over mass, `torque_base_nm`, `power_top_w`, `ripple`; one per cross-section; the lightest, the most torque, the most power, the lowest ripple, the most balanced (largest smallest score, each goal normalised from the front's worst to its best), then the front designs farthest, normalised Euclidean, from those picked); other lines keep the stage-1 rule. With `rate = False`, `rate_finalists` rates nothing; `winners` gives the picks as the finalists (ranked, unrated, winner None, note `MAGNETIC_ONLY_NOTE`); `export_setups` writes their setup files.
- srmweb `jobs.run_study_job`: `rated_total` 0 when `rate` is false; the design count counts stack-0 lines (and lines without a stack index), as `designs_total` counts candidates.
- Tests in `tests/app/test_app_study_goals.py` (the `fake_search` pattern of `test_app_study.py`, the stage-2 evaluation mocked with a sweep): the default spec's run hash is unchanged; goals and `rate = False` change it; `rate = False` gives `loss_only` False; a magnetic-only run writes every stack's line and no rated line; a stop after part of the lines resumes without duplicates; the Pareto spread picks the five in order on hand-made lines, skips a repeated cross-section and cuts to `k`.

### B5. Backfill (spec 7.4)

- `srmapp.study.backfill(spec, out_dir, *, cache_dir, workers, stop, progress=None) -> Backfill(filled, missing, skipped)`: for each design or rated line without `ripple` (old lines), regenerate the candidates of its run key (`sample_candidates` is deterministic), find its candidate, and look the map up in the study cache without solving (`evaluate.cached_raw_map`, the same grids and provenance as `build_map`). A miss leaves the line as it is (`missing`). A hit rebuilds the line's winding (turns and paths from the winding list of its stack, the ripple-limited current equal to the line's), runs `evaluate_stage2(stack_m=<line stack>, only=<winding>, goals=GoalSettings(stacks=1, couple="all"))` and writes the goal fields, `coupled_meets` and the new binding into the line, with `backfilled: true`; `feasible` stays as written (the old rule judged it). Lines of a later cooling (`shared_from`) take the values of their source line. The file is rewritten once at the end, through a temporary file and `os.replace`, under the folder lock; a stop writes what was filled so far.
- srmweb: job kind `study_backfill` on the study lane (steps queued, backfill, saved), request `{study_id}`; `POST /api/studies/{id}/backfill` returns the job id, 409 while the run or a backfill is queued or running, when the study has no spec, or when its run is not done; `DesignLineOut` gains the B2 fields plus `magnetic_only` and `backfilled`.
- Tests: `tests/app/test_app_backfill.py` (a fixture line whose map is in a temporary cache gets the fields; an evicted map stays null; a stop keeps the file whole), `tests/web/test_web_study_backfill.py` (route, 409s, job kind on the study lane, with `srmapp.study.backfill` mocked).

### Builder's calls (Part B backend)

- C4. The coupling at the required point scales the envelope torque at base and the envelope power at top: the coupled stroke runs at the required point (spec 7.2), not at the envelope's maximum, where a least-copper stroke has no room to re-run. The goal torque and power are therefore estimates of the coupled envelope (an extrapolation from the required point to the envelope's maximum), exact at zero coupling; the scale is the change over the EM torque, since the envelope is EM torque. The hard minimum on them is a check of that estimate, not of a coupled stroke at the envelope.
- C5. Magnetic-only mode also drops the loss proxy (`loss_only` False): it is a heat number (copper at the hot-spot limit, iron x the rated factor), it costs about 360 all-phase solves per stack (more than the map), and with Pareto-spread finalists it no longer breaks ties. A rated study with goals keeps it.
- C6. The stage-2 goals and the sweep run only when `StudySpec.goals` is set (always with `rate = False`). A rated study without goals stays stage 1 line for line, so existing studies keep their numbers and hashes; the bike preset switch (B7) sets `rate = False`.
- C7. A carried stack's ripple is its own uncoupled ripple plus the nearest coupled stack's coupled-minus-uncoupled ripple, and a carried stack is infeasible when the stack it carries from is unsettled.
- C8. Sweep lines are written stack 0 last and deduplicated by id on resume, so a stop between them never loses a stack and never writes one twice.
- C9. Backfill keeps `feasible` of an old line and adds `coupled_meets` beside it; only `binding` follows the coupled numbers.
- C10. The Pareto spread picks the finalists of magnetic-only lines only. A rated study keeps the stage-1 finalist rule with or without goals, so a backfill (which adds goals to its lines) never changes which of its finalists are rated.
- C11. Backfill matches a line's winding by turns and paths; a wire-mode line with more than one such winding, one whose ripple-limited current no longer equals the line's, or one whose stored design is not the candidate sampled again at its stack, is left as it is (counted as skipped, with the reason in `Backfill.reasons`). Backfill runs only on a study whose run is done. The backfill job is kept beside the run job (`StudyOut.backfill_job`, found by kind and study id), not in its place, so the study's status stays the run's: a failed or cancelled backfill never makes the study read failed, and a backfill never makes a cancelled or interrupted run read done.

### Time per design in magnetic-only mode (estimate, screening preset, LattePanda, 16 workers)

| Part | Cost |
|---|---|
| Map (cold) | about 430 s budget (320 solves); a cache hit costs nothing |
| Stack solve | 3 to 4 density winding scans of about 6 to 7 min (`docs/winding-scan-profile.md`, `docs/bike-search.md`) |
| Sweep | 3 more scans (stack 0 and the top reuse the stack solve's): about 20 min |
| Coupled strokes | 60 all-phase solves a pass, 1 to 4 passes, 2 points, up to 5 stacks: 120 to 2400 solves, about 1 to 10 min at 16 workers, warm-started |
| Loss proxy | none (C5; about 6 min saved per stack against loss-only mode) |

About 45 to 60 min per cross-section, which gives up to 5 design lines (9 to 12 min a line), against 10 to 55 min per line in today's loss-only mode (`docs/bike-search.md`: 600 to 3274 s). The winding scans dominate. The real number is measured on the first magnetic-only study and goes into the step report.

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
