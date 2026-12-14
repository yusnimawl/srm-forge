# Magnetic design part B backend: four goals, stack sweep, magnetic-only studies

Merged 2026-12-14, PR #65 (merge commit 2516341). Versions after the merge: srmapp 0.22.0, srmweb 0.15.0 (srmcore stays 0.8.0; no engine file touched, so no `ENGINE_REVISION` or digest change; `web/` changes only `src/api/schema.ts` and the bike spec import).
Spec `docs/superpowers/specs/2026-12-07-generate-programme-design.md` section 7. Plan `docs/superpowers/plans/2026-12-13-magnetic-design.md` part B, B1 to B5.

## Goal

Rank stator and rotor designs on magnetic numbers only, before any more heat work (owner, 12 Dec), with phase coupling built into the ranking. Done when a study can run without a thermal rating, sweep the stack of each cross-section and give every design the four goals (weight, torque at base speed, power at top speed, ripple) on coupled numbers.

## What shipped

- `srmapp.drive.ripple`: one ripple function for the report and the coupled stroke.
- `srmapp.goals`: `GoalSettings` and `stack_goals`. At base speed (required peak torque) and top speed (required peak power), a coupled stroke on the stacks of the cross-section's Pareto set before coupling ("pareto", default) or on every stack ("all"). Torque at base and power at top are the envelope values scaled by the coupled change in EM torque; a stack without its own stroke takes the nearest coupled stack's factor.
- Stack sweep in `evaluate_stage2`: 5 stacks from the solved stack to 1.2 x OD or the length limit, each with its own winding choice and limits; ids `<candidate>-s<k>`.
- Magnetic-only studies: `StudySpec.rate` false runs no rating and no loss proxy and spreads the finalists over the Pareto front of the four goals (lightest, most torque, most power, lowest ripple, most balanced). It needs `settings.j_limit`, the RMS current-density cap that stands in for heat; without it the spec is refused, since the search would fall back to the 40 A/mm² screen.
- Backfill: `study.backfill`, `POST /api/studies/{id}/backfill` and `bike_search backfill` add the goal fields to the lines of a finished study from its cached maps, without a map solve.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Zero mutual flux | coupling about 0, settles in 1 pass (real `coupled_on_map`) | test, cloud container |
| Fast tests, app (not slow) | 890 passed, 1 skipped | cloud container |
| Goal, sweep, study, backfill, web tests after review fixes | 608 passed | cloud container |
| Study and bike tests with the cap guard | 154 passed | cloud container |
| CI on PR #65 head d9d0052 | fast suite 8 parts (3.12, 3.14) and web pass | GitHub |
| Time per cross-section on the LattePanda | about 45 to 60 min (5 stacks), an estimate | not measured yet |

No bike study has run with goals yet. Accuracy against the owner's 10 to 15 % target: EM stays 15 % (La, psi_max) and 19.2 % (peak torque) off measured motors; the coupled goal values carry an extra estimate until the coupling check runs on the bike finalists.

## Decisions

- 2026-12-13, owner: "Go ahead" on the four-part plan; 2026-12-14, owner: "Merge it".
- 2026-12-13, builder: couple only the Pareto stacks of each cross-section by default (C3); `coupling_spread` records how much coupling moves between stacks, and "all" becomes the default if it is above 1 %.
- 2026-12-13, builder (after review): scale envelope torque and power by the coupled change in EM torque, not shaft torque.
- 2026-12-13, builder (after review): no hard minimum on the coupled torque at exactly the required point, because the stroke is asked at that point and almost every design with negative coupling would fail; a fairer check reruns at a higher current limit. Owner call, open.
- 2026-12-13, builder: a magnetic-only study needs an explicit current-density cap; its value is an owner call, open.

## Open after this step

- Current-density cap for magnetic-only studies (owner).
- Part B web (B6, B7): gallery, plots and design sheet with the four goals; bike preset switch for magnetic only.
- Coupling check on the bike finalists (plan part A3), then one pass or full iteration.
- First magnetic-only study over ratios 8, 12 and 15; measure the time per cross-section.

## Evidence

Tests as in Results; review by one subagent, findings fixed in commits 1db4397 to 8def02c; web type check, 416 web unit tests and build pass after commit f110c00.
