# Bike v1: statistical stack for the rated set

Merged 2026-12-05, PR #55 (merge commit c9380b9; CI 9 checks green). Versions after the merge: srmapp 0.18.0, srmweb 0.12.5, `web/` 0.12.1 (srmcore stays 0.8.0).
Plan `docs/superpowers/plans/2026-12-04-rss-rated-stack.md`. Detailed results `docs/r5-thermal-results.md` (section "Statistical stack rule") and `docs/bike-v1-gates-results.md`.

## Goal

Stop the rated set failing every bike finalist because all rows sit at their unfavourable end at once. After the iron factor fix, no winding of either smoke finalist passed it (6/4 over the hot-spot limit by 9 to 22 K; 8/6 no stroke at 6630 r/min).

## What shipped

- Rules S1 to S7 in `srmapp.cooling` and `srmapp.thermal`: row costs in K, liner and contact summed, root-sum-square stack, torque reach by RSS, ratings from the stack.
- `Rating.worst`, `Evaluation.worst_check` and the `worst_*_kw_per_kg` values: the all-rows set, computed beside and shown everywhere. Rotor stress, gap closure, `gap_limit` and the temperature fields use it.
- srmweb 0.12.5 and `web/` 0.12.1 serialise and show the worst case.
- `RATING_BUDGET_S` re-based on the measured stack rating time.
- Docs: `docs/r5-thermal-results.md`, `docs/bike-v1-gates-results.md`, core spec §10 and §11, `CLAUDE.md`.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| 6/4 finalist, stack | 10 of 12 windings pass; best 59x2@138.4A +20.0 K, 30x1@136.1A +17.4 K (nominal 46.0 K); tightest 65x2@125.7A +8.7 K | `runs/rated-row-diagnosis-stack/summary.md` |
| 8/6 finalist, stack | 9 of 12 pass; best 85x2@150.3A +22.9 K (nominal 63.9 K) | same |
| Torque reach failures | 6/4: 33x1, 66x2; 8/6: 46x1, 92x2, 91x2 (EM ratio 1.106 to 1.115 at 6630 r/min) | same |
| Worst case | no winding of either finalist passes | `runs/rated-row-diagnosis-k17/summary.md` |
| Plan estimate for 6/4 30x1 | about +16 K; run +17.4 K (within the 5 K check) | same |
| Rating time, 8/6 screening | 7467.3 s, 510 strokes (2.26x the single set 3297.7 s) | `docs/validation/rss_rating_screening.json` |
| Worst check cost | about 8 % of an evaluation | same |

Against the owner's 10 to 15 % target: EM is 15 % (La, psi_max) and 19.2 % (peak torque) against measured motors, above the target. The thermal rating is a band until a prototype is measured.

## Decisions

- 2026-12-04, owner: the rated set is a statistical stack (root-sum-square, linked rows summed), rules S1 to S7.
- 2026-12-04, owner (O1): the torque reach uses RSS too.
- 2026-12-04, owner: the worst case is computed beside and shown everywhere.
- 2026-12-05, builder: `RATING_BUDGET_S` screening 9334 s (measured x 1.25); full 20611 s and reference 82429 s scaled, not measured.

## Open after this step

- The owner says "go" for the full bike search (ratios 8, 12 and 15); the 100 GB `cache-bike` strokes are deleted just before it.
- The worst case still fails every winding: a design that passes only the stack carries a thermal rating band until a prototype is measured.
- Budgets for `full` and `reference` ratings are scaled, not measured (tracker).

## Evidence

CI: 9 checks green on PR #55. Slow rating tests (`test_thermal_rate`, `test_thermal_check`, `test_app_rated_choice`): 5 passed locally in 2:56:09. Final review found one critical error (loss-only `worst_check` held a `LossPoint`; would crash `bike_search` `design_line`) and one important one (`stack_top` not clamped at 0); both fixed in 8aa888d with tests. Acceptance run: `examples/rated_row_diagnosis.py` on the two smoke finalists.
