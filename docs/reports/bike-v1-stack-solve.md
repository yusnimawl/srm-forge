# Bike v1: stack solve

Merged 2026-11-30, PR #53. Versions after the merge: srmapp 0.16.0 (srmcore 0.8.0, srmweb 0.12.4 and `web/` 0.12.0 unchanged).
Plan `docs/superpowers/plans/2026-11-30-stack-solve.md`. Detailed results `docs/bike-v1-gates-results.md` (section "Stack solve", "Smoke run record").

## Goal

The search drew the stack at random, so a lamination that fails at its draw was thrown away although a longer stack is feasible. Done when: each candidate gets the shortest stack that meets the stack target, and the smoke search gives more feasible designs than before.

## What shipped

- `SearchSettings.stack_solve` and `rated_allowance` (0.12), in the run hash; both bike example specs set them.
- Generator: every candidate starts at the top stack (the smaller of 1.2 x OD and the length limit less both end windings).
- Stack solve on the restacked map (`rescale_stack`): log-secant on the worst winding ratio, at most 6 scans, 2 % stop; target 1.232.
- The solved stack, mass and length go into the evaluation; hard limits run again at the solved stack.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Feasible designs, smoke search | 2 of 6 evaluated (before: 1 of 6) | LattePanda, `runs/bike-smoke-stack` |
| Designs that missed the target at the length limit | 4 of 6 (worst ratio 0.65 to 0.98) | same |
| Solved stack | 6/4: 125.3 mm in 6 scans; 8/6: 141.6 mm, 1.170 at the limit | same |
| EM peak kW/kg of the six designs | 0.73 to 1.96 | same |
| Rated check of the 2 finalists | both fail ("no stroke reaches the required torque", peak, 6630 r/min) | same |
| Rated continuous / peak kW/kg | 0.34 / 0.74 and 0.22 / 0.37 | same |
| Nominal continuous / peak kW/kg | 0.93 / 1.55 and 1.02 / 1.38 | same |
| Rated peak over EM peak | 0.47 and 0.26 (the allowance assumed 0.88) | same |
| Wall time, memory peak | 7 h 10 min, 16.6 GB (limit 24 GB, no kill) | same |

Against the 10 to 15 % target: the stack solve changes no model number. Accuracy cannot be stated yet, because no design holds the rated check, so the run has no winner and no rated kW/kg to compare.

## Decisions

- 2026-11-30, owner and builder: 11 decisions (solve per candidate, target max(margin, 1.10) x (1 + allowance), no retry of a failed finalist), listed in `docs/bike-v1-gates-results.md`.

## Open after this step

- The rated check fails on both smoke finalists; rated peak is 0.26 to 0.47 of EM peak. `rated_allowance` 0.12 is too small. The cause (iron factor, shaft-torque loss, heat limit) is not separated. Tracker row "Rated check fails on smoke finalists".
- Only 4 of 26 to 30 windings were checked per finalist (`MAX_THERMAL_CHECKS`); the `_torque_first` order risk is open.
- Four of six designs miss the target at the length limit; the stack length cannot fix them.

## Evidence

CI on PR #53 green. Smoke search record in `docs/bike-v1-gates-results.md`; output in `runs/bike-smoke-stack/search.jsonl` (git-ignored).
