# Bike v1: rating speed-up

Merged 2026-11-29, PR #48. Versions after the merge: srmapp 0.12.1, srmweb 0.12.3 (`web/` stays 0.12.0, srmcore stays 0.8.0).
Plan `docs/superpowers/plans/2026-11-29-rating-speedup.md`. Detailed results `docs/bike-v1-gates-results.md` (rating speed-up section), `docs/r5-thermal-results.md`.

## Goal

Bring the rating time back down after the move to shaft torque (8/6 screening: 5141 s against 739 s), with no change to any rated number. Done when: the rating is measurably faster and its numbers equal the old record.

## What shipped

- `stroke_fields(start=...)` and `StrokeFields.a` in `srmcore.maps.stroke`: each angle's field solve can start from a given node vector. A warm solve that does not converge is solved cold.
- `ThermalContext` keeps the six latest solved strokes (`WARM_KEEP`) and starts each angle from the nearest one by relative current distance, at most 0.4 (`WARM_NEAR`); with none near, that angle solves cold.
- 10JNEX900 thermal expansion set to 12e-6 1/K as a labelled assumption (owner, 2026-11-29); the gap-closure check now runs on it and its note says "not measured".
- `RATING_BUDGET_S` re-measured: screening 4122 s; full 9102 s and reference 36402 s are scaled, not measured.
- Tools: `examples/rating_profile.py` (time split of a rating), `examples/rating_compare.py` (two rating records, exit 1 above 1e-6).

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| 8/6 screening rating, before | 5140.8 s, 214 strokes | LattePanda, `bike_gates_rating_screening.json` |
| Same, after | 3297.7 s (36 % faster), 214 strokes | LattePanda, `rating_speedup_screening.json` |
| Largest relative difference of rated numbers | 4.6e-13 | `examples/rating_compare.py` |
| Warm start from the previous stroke only | 3804.6 s (26 % faster) | same case, before the nearest-solution rule |
| 2-speed rating, time split before / after | 2060 s / 1388 s; field solves 1761 s / 1096 s | `rating_speedup_profile_*.json` |
| Newton iterations, cold against warm from a 10 A solution | 10.3 A: 11 / 4; 15 A: 14 / 7; 2 A: 6 / 15 | probe, 8/6 screening |
| One stroke on 1, 4 and 6 to 16 workers | 61.6 s, 15.9 s, about 14 s | probe |
| First stroke in a pool, each further stroke | 13.6 s, 10.1 s | probe |

Against the 10 to 15 % target: this step changes time, not accuracy; the numbers match the old record to 4.6e-13. The assumed expansion adds an unmeasured term to the gap closure (8/6 test case: 0.010 to 0.014 mm against a 0.2 mm limit).

## Decisions

- 2026-11-29, owner: cannot email jystator; use an assumption for the expansion.
- 2026-11-29, builder: 12e-6 1/K is the usual range for silicon steel; no source was read for 10JNEX900 or Fe-6.5Si, and the material file says so.
- 2026-11-29, builder: start from the nearest of six earlier solutions, not the previous one (a far start can cost more iterations than a cold solve).
- 2026-11-29, builder: `ENGINE_REVISION` not bumped; B changes by 1e-13 and `stroke_fields` is off the map path. The engine digest pin is updated.
- 2026-11-29, builder: pool reuse and seeding the loss-torque loop stay out (the first adds a pool lifecycle to the engine; the second moves the strokes asked).

## Open after this step

- Reuse the worker pool across strokes (about 23 % of a rating) and seed the loss-torque loop (owner call: numbers move by up to 0.1 %): Tracker row "Rating speed-up, next levers".
- The JFE or lot value for the expansion replaces the assumption: Tracker row on the expansion coefficient.
- A bike design with a rotor hotter than its bore can now fail the gap check on the assumed value (before: not run).

## Evidence

CI for PR #48: fast suite green on Python 3.12 and 3.14 (4 parts each) and the web job. The slow suite was not run. Reviews: per-task reviews of Tasks 1 to 4, a final whole-branch review (no Critical), one fix wave and a scoped re-review (8 of 8 fixed).
