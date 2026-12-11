# Bike v1, bearing preload and gap closure

Merged 2026-12-11, PR #62. Versions after the merge: srmapp 0.20.2 (srmcore stays 0.8.0, srmweb and `web/` stay 0.14.0).
Source of the work: fresh-eyes audit of the order plan, findings 16 and 17 (2026-12-11). Sources `docs/r5-sources.md` section 11 and `docs/bearing-candidates.md`. Results `docs/bike-v1-gates-results.md`.

## Goal

Make the bearing-speed check derate each candidate bearing for its preload class, and make the gap-closure check cover every rated speed, so that neither check can pass a design on a missing or too-kind number.

## What shipped

- `srmapp.mechanical`: `PRELOAD_SPEED_FACTOR` (SKF Table 39: A 0.81, B 0.75, C 0.65, D 0.40) and `CANDIDATE_PRELOAD`; the SKF 7005 and 7006 sets at A, the NSK 30BNR19HTSUMP3 at C.
- NSK limiting speeds from the exact designation page: 46 800 r/min grease, 72 800 r/min oil-air (were 32 000 and 37 000 from the YN variant). No NSK set speed factor was found, so every result that rests on the NSK, including the check with no bearing chosen, carries a "provisional" caveat.
- `limits.bearing_limit`: with no candidate, the lowest set limit; with no bearing chosen the top speed is at most 25 350 r/min (provisional).
- `thermal.gap_cases`: each gap case takes the rated speed whose temperatures close the gap most, from every speed with finite temperatures for that case; a missing top-speed temperature no longer drops the gap results.
- `limits.gap_limit`: the centrifugal-only path needs the rotor at or below the bore at every rated speed; a rated speed without a finite steady or peak temperature makes the check `not_run` (incomplete coverage, the known worst as its value), or `fail` when a known closure is already above the limit, never `pass`.
- Bike specs (`examples/bike_search.json`, `bike_search_smoke.json`): `requirements.bearing.candidate` is the SKF 7005 CD/HCP4A set.
- Core spec §10: four proposed order-gate checks, pending the owner. Side-pull research note corrected (no closure field in `SectorStress`, so no bug).

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Bike ratio 15 top speed against the SKF 7005 set (preload A, grease) | 19 890 r/min needed, about 29 000 r/min allowed: pass | `tests/app/test_limits.py` |
| Same, no bearing chosen | limit 25 350 r/min: pass, provisional (NSK) | `tests/app/test_limits.py` |
| Gap check with a speed left out and a passing top speed | `not_run`, never `pass` | `test_gap_limit_never_passes_with_a_speed_left_out` |
| Gap check with a failing lower speed and no top-speed temperature | `fail` (was `not_run`) | `test_gap_closure_fails_on_a_lower_speed_when_the_top_speed_has_no_temperature` |

## Decisions

- 2026-12-11, owner: the bike specs name the SKF 7005 CD/HCP4A set.
- 2026-12-11, owner review: the gap check reports incomplete coverage instead of a pass; the NSK result is labelled provisional rather than given a swapped catalogue number; gap closure uses every available temperature, independent of the top-speed stress fallback; no smoke rerun needed.
- 2026-12-11, builder: the NSK stays at the SKF moderate factor 0.65 (preload code M) until an NSK set factor is found.

## Open after this step

- NSK set speed factor and single-bearing or set basis of its catalogue speed (the provisional label stays until then).
- The four proposed order-gate checks in core spec §10 (owner call, progress page).
- The spray cooling issue in Generate, a separate full-run blocker (tracker).

## Evidence

CI on 14e6ff9 (PR head) and on the merge commit 48814a6: all eight fast parts (3.12 and 3.14) and the web job green. Owner review on 2026-12-11 asked for three changes, all made. Tests were not run locally (no project install in this session).
