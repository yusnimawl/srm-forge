# Bike gates: measurement results

Machine: LattePanda (i5-1340P), 2026-11-28. Torques are in N.m at the shaft.

## Rating at shaft torque, 8/6 screening case

Main is srmapp 0.11.0 (commit 590a9d8). The branch rates at shaft torque: the loss torque (iron loss x iron factor + windage and friction) / omega comes off the torque the stroke must give. The case is the rated 8/6 of `tests/app/test_thermal_check.py`, run with `examples/rating_timing.py --preset screening`.

Records:
- Branch: `docs/validation/bike_gates_rating_screening.json`, fresh cache.
- Main time: `docs/validation/bike_gates_rating_screening_main_timing.json`, fresh cache, map built (rating 738.8 s, total 1043.3 s). It has no per-speed numbers.
- Main per-speed numbers: `docs/validation/bike_gates_rating_screening_main.json`, a second main run on the cache of the first. Its time (134 s) is not a measurement. Where the two runs overlap, the strokes of the branch fresh run equal the cached main strokes to every digit.

The branch case is thermally infeasible. No winding holds the rated hot-spot limit, and 4 windings were checked. The case asks for 3.0 N.m at the shaft, and the shaft top is 2.7 to 2.9 N.m. That is physical: the loss torque comes off the EM envelope. Main holds the case. The branch strokes 0 to 52 are those failed checks and the nominal check. The timing therefore covers the full evaluate path, the path a web evaluation runs. That is why the budget is kept.

Rated set (every row unfavourable, torque factor 1.10, iron factor 3.20). Every change is a drop.

| rpm | Main cont. | Branch cont. | Change | Main peak | Branch peak | Change | Loss torque at envelope |
|---|---|---|---|---|---|---|---|
| 1000 | 3.110 | 2.795 | -10.1 % | 3.110 | 2.795 | -10.1 % | 0.296 |
| 2000 | 3.105 | 2.783 | -10.4 % | 3.105 | 2.783 | -10.4 % | 0.319 |
| 3000 | 3.094 | 2.753 | -11.0 % | 3.094 | 2.753 | -11.0 % | 0.339 |
| 4000 | 3.083 | 2.718 | -11.8 % | 3.083 | 2.718 | -11.8 % | 0.337 |
| 5000 | 3.067 | 2.716 | -11.4 % | 3.067 | 2.716 | -11.4 % | 0.348 |
| 6000 | 3.048 | 2.701 | -11.4 % | 3.048 | 2.701 | -11.4 % | 0.344 |

The loss torque column is the shaft-side loss torque (iron loss x iron factor + windage and friction, / omega, no torque factor) of the branch stroke at the EM envelope. At all 6 speeds in both sets the branch envelope torque equals (main envelope torque - loss torque) x (1 - 0.001), the stroke tolerance.

On main the continuous and peak torques equal the envelope torque at every speed. On the branch they do so except at 4 points: rated 1000 and 4000 rpm, and nominal 2000 and 4000 rpm. They sit 0.5 to 0.9 % below the envelope there. At these points the stroke at the shaft top carries more iron loss than the stroke at the EM top. It then needs more EM torque than the envelope gives and has no stroke. `rate_speed` brackets down and stays on the feasible side, within its 1 % stop rule. These brackets take about 123 of the 161 rating strokes, which is most of the 7x.

The rated drop is 10.1 to 11.8 %, over 10 % at all 6 speeds. The loss torque explains all of it, and the rated set's iron factor of 3.2 (the Kiyota measured-over-model factor) makes it large on this machine, where the rated shaft top is 2.7 to 2.8 N.m. The drop is accepted.

Nominal set (no row unfavourable). Every change is a drop of 2.8 to 3.7 %.

| rpm | Main cont. | Branch cont. | Change | Main peak | Branch peak | Change | Loss torque at envelope |
|---|---|---|---|---|---|---|---|
| 1000 | 3.421 | 3.325 | -2.8 % | 3.421 | 3.325 | -2.8 % | 0.093 |
| 2000 | 3.416 | 3.296 | -3.5 % | 3.416 | 3.296 | -3.5 % | 0.100 |
| 3000 | 3.404 | 3.294 | -3.2 % | 3.404 | 3.294 | -3.2 % | 0.107 |
| 4000 | 3.391 | 3.265 | -3.7 % | 3.391 | 3.265 | -3.7 % | 0.106 |
| 5000 | 3.373 | 3.260 | -3.4 % | 3.373 | 3.260 | -3.4 % | 0.110 |
| 6000 | 3.353 | 3.240 | -3.3 % | 3.353 | 3.240 | -3.3 % | 0.109 |

## Time

| | Rating time | Total | Stroke entries | Unique solved |
|---|---|---|---|---|
| Main (srmapp 0.11.0) | 738.8 s | 1043.3 s | 24 (second run) | |
| Branch | 5140.8 s | 5435.4 s | 214 | 174 |

The branch log has 214 stroke entries. The evaluate path makes a new context for each winding check and again for the rating, so a repeated stroke is logged again and read from the disk cache. 11 entries are None (no stroke, no solve). That leaves 174 unique solved strokes. Main's 24 are 12 check strokes and 12 rating strokes. Main's 8/6 is EM-limited, so a rating needs few strokes. On the branch, the shaft top and the points above need many more, mostly in the brackets named above.

`RATING_BUDGET_S` in `src/srmweb/cases.py` was 1063 s (screening), 2039 s (full) and 8155 s (reference). Screening is now 6426 s, the measured 5141 s x 1.25. Full is 14189 s and reference 56747 s: the old values x 5141 / 738.8, rounded to the second. Full and reference are scaled, not measured.

## Rating speed-up (warm-started strokes, srmapp 0.12.1)

Machine: LattePanda, 2026-11-29. Records: `docs/validation/rating_speedup_screening.json`, `rating_speedup_profile_before.json`, `rating_speedup_profile_after.json`. Script: `examples/rating_profile.py`.

Each stroke solves its field at 60 angles. A solve at an angle now starts from the nearest earlier solution (a solution at a close current) and starts cold when none is near. The solution is the same, because the Newton solve converges to the same tolerance; only the iteration count falls.

| | Before | After |
|---|---|---|
| Rating of the 8/6 screening case (shaft torque) | 5140.8 s | 3297.7 s (36 % less) |
| Strokes | 214 | 214 |
| Largest relative difference of the rated numbers | | 4.6e-13 |
| 2-speed rating (profile) | 2060 s | 1388 s |
| Field solves in it (87 calls) | 1760.6 s, 20.2 s per stroke | 1096.3 s, 12.6 s per stroke |
| Drive search | 43.8 s | 42.5 s |
| Thermal steady | 23.7 s | 23.5 s |

Facts measured inside one stroke:

| Fact | Value |
|---|---|
| One stroke on 1 worker | 62 s |
| One stroke on 4 workers | 15.9 s |
| One stroke on 6 to 16 workers | about 14 s |
| First stroke in a pool | 13.6 s |
| Each further stroke in the same pool | 10.1 s |
| Cold Newton solve | 3.2 s, 14 iterations |
| Warm solve, start 3 % away | 0.83 s, 4 iterations |
| 2 A started from a 10 A solution | 15 iterations (6 cold) |

Not done: reuse of the worker pool across strokes (saves about 3.5 s of the 13.6 s per stroke, about 23 % of the rating), and a start value for the loss-torque loop (it changes the strokes asked). Both are Tracker rows.

`RATING_BUDGET_S` (`srmweb.cases`): screening 4122 s (3297.7 s x 1.25), full 9102 s and reference 36402 s (the earlier values x 3297.7 / 5140.8, not measured).

## Gate counts

Command: `PYTHONPATH=src:tests python examples/gate_counts.py --json docs/validation/bike_gates_counts.json` (18 s, no maps). 250 screening candidates per ratio, seed 0, split over the pole sets that the frequency limit keeps. A design counts once under each limit it fails.

Ratio 8. Dropped pole sets: 24/16: stator electrical frequency 2829 Hz at top speed, above 2780 Hz (end of the iron-loss data).

| Pole set | Sampled | Stage 1 pass | rotor_stress | Limit-rejected |
|---|---|---|---|---|
| 12/8 | 62 | 7 | 0 | 0 |
| 16/12 | 62 | 13 | 4 | 4 |
| 6/4 | 63 | 4 | 0 | 0 |
| 8/6 | 63 | 8 | 0 | 0 |

Ratio 12. Dropped pole sets: 16/12: stator electrical frequency 3182 Hz at top speed, above 2780 Hz (end of the iron-loss data); 24/16: stator electrical frequency 4243 Hz at top speed, above 2780 Hz (end of the iron-loss data).

| Pole set | Sampled | Stage 1 pass | bending | rotor_stress | Limit-rejected |
|---|---|---|---|---|---|
| 12/8 | 83 | 32 | 2 | 3 | 5 |
| 6/4 | 84 | 5 | 0 | 0 | 0 |
| 8/6 | 83 | 28 | 0 | 0 | 0 |

Ratio 15. Dropped pole sets: 16/12: stator electrical frequency 3978 Hz at top speed, above 2780 Hz (end of the iron-loss data); 24/16: stator electrical frequency 5304 Hz at top speed, above 2780 Hz (end of the iron-loss data).

| Pole set | Sampled | Stage 1 pass | bending | rotor_stress | Limit-rejected |
|---|---|---|---|---|---|
| 12/8 | 83 | 39 | 6 | 5 | 11 |
| 6/4 | 84 | 12 | 0 | 0 | 0 |
| 8/6 | 83 | 39 | 0 | 1 | 1 |

## Diagnosis tables (probes of 2026-11-27, LattePanda, not committed)

Bike requirement of the probes: 30 kW at the shaft, 12 kW continuous, 300 V, 170 A, stator OD at most 200 mm, 10JNEX900 stator and rotor, base speed max / 3, density mode. Top speed 150 km/h on a 0.60 m tyre is 1326 r/min at the wheel, so 10 610, 15 915 and 19 894 r/min at total ratios 8, 12 and 15. The branch changed the code after the probes, so these tables are the reason for each gate, not a test of the gates. The branch counts are in the table "Gate counts" above.

Rotor stress. 250 samples per ratio, 50 per pole set. Samples outside the validity box of the root model (`docs/r5-sources.md` section 5), at the old yoke floor 0.50 and the new floor 0.55:

| Pole set | Outside, floor 0.50 | Outside, floor 0.55 | In box with SF < 1.5, ratio 15 |
|---|---|---|---|
| 6/4 | 8 (yoke) | 0 | 0 of 50 |
| 8/6 | 3 (yoke) | 0 | 0 of 50 |
| 12/8 | 6 (3 yoke, 3 free ring span) | 5 (free ring span) | 0 of 45 |
| 24/16 | 2 (yoke) | 0 | 21 of 50 |
| 16/12 (q = 4) | 33 (32 pole arc) | 32 (pole arc) | 2 of 18 |

Top stator electrical frequency (N_r x top speed / 60). The cap is 2780 Hz, the last point of the Kiyota iron-loss factor curve:

| Pole set | Ratio 8 | Ratio 12 | Ratio 15 |
|---|---|---|---|
| 6/4 | 0.71 kHz | 1.06 kHz | 1.33 kHz |
| 8/6 | 1.06 kHz | 1.59 kHz | 1.99 kHz |
| 12/8 | 1.41 kHz | 2.12 kHz | 2.65 kHz |
| 16/12 | 2.12 kHz | 3.18 kHz | 3.98 kHz |
| 24/16 | 2.83 kHz | 4.24 kHz | 5.31 kHz |

Stage-1 torque bound against the drive torque at 50 r/min at the map top (share = drive over bound):

| Map | Ampere-turns | Drive torque | Bound | Share |
|---|---|---|---|---|
| 8/6 M19 screening | 600 | 5.38 N.m | 14.07 N.m | 0.38 |
| 8/6 M19 screening | 3258 | 42.19 N.m | 76.42 N.m | 0.55 |
| Kiyota 18/12 full | 6000 | 288.5 N.m | 511.2 N.m | 0.56 |

Current ripple. Lowest L_inc over the angles at the top current, against Lu (secant, low current):

| Map | Lu | Lowest L_inc at the top current | Where |
|---|---|---|---|
| 8/6 screening, 163 A at 20 turns | 0.413 mH | 0.096 mH | 0.97 of the pitch from unaligned |
| Kiyota 18/12, 300 A | 1.023 mH | 0.243 mH | aligned |
| 8/6 screening, 30 A at 20 turns | 0.412 mH | 0.416 mH | unaligned (no saturation) |

First bending (probe model: laminations at mid-span plus 17/35 of the shaft mass, Rayleigh; the code uses the Dunkerley bound, which reads a little lower). Stage-1 passing designs:

| Pole set | Ratio 8, below 1.3 | Ratio 15, below 1.3 | Ratio 15, lowest |
|---|---|---|---|
| 6/4 | 0 of 1 | 4 of 9 | 0.68 |
| 8/6 | 2 of 16 | 9 of 27 | 0.63 |
| 12/8 | 0 of 11 | 2 of 20 | 1.05 |
| 24/16 | 0 of 22 | 0 of 36 | 1.34 |

Bearing speed. Catalogue limit x 0.81 (SKF Table 39, preload A), r/min:

| Candidate | Grease | Oil-air |
|---|---|---|
| SKF 7005 CD/HCP4A | 34 830 | 54 270 |
| NSK 30BNR19HTSUMP3 | 25 920 | 29 970 |
| SKF 7006 CD/HCP4A | 30 780 | 45 360 |

Without a chosen candidate the check uses the lowest of the three, so on grease it passes a top speed of at most 21 600 r/min (25 920 / 1.2). At ratio 15 the check speed is 23 873 r/min (1.2 x 19 894), and the limit that the bike ratios reach is that of the NSK on grease. See "Limits of the checks" below for the NSK factor.

## Shortlist order: `gates-bound`

Command: `PYTHONPATH=src:tests python examples/bound_share.py --json docs/validation/bike_gates_bound_share.json` (LattePanda, 6491.5 s in all, ratio 12, margin 1.05, seed 0). The 3 lightest stage-1 designs that pass the limits in each of 6/4, 8/6 and 12/8: 9 designs, a screening map each. The bike requirement is the one above with `switching_frequency_hz` 20 kHz, `max_bus_voltage_v` 420 V and `max_length_m` 0.18 m.

| Pole set | Shares (drive torque at 50 r/min over `torque_upper`) | Regulated current over the 170 A device peak |
|---|---|---|
| 6/4 | 0.552, 0.454, 0.636 | 0.833, 0.879, 0.891 |
| 8/6 | 0.433, 0.569, 0.526 | 0.854, 0.755, 0.805 |
| 12/8 | 0.318, 0.426, 0.528 | 0.752, 0.792, 0.784 |

The shares run from 0.318 to 0.636. `BOUND_SHARE` in `srmapp.sizing.stage1` is the largest share x 1.1, 0.6356 x 1.1 = 0.699 (rounded). It orders the shortlist only and drops nothing. The regulated current is the winding current limit after the ripple derating, 75.2 to 89.1 % of 170 A at 20 kHz and 420 V. In all 9 scans the best density winding was not single-pulse (`single_pulse` false) and the scan found no feasible winding (`feasible` false at margin 1.05).

## Limits of the checks against the 10 to 15 % target

Each check is a pass or fail gate, not an accuracy claim. Where a gate has an error, this is its size and sign, as far as it is known.

- Rotor stress: the root model is valid inside its FE-derived box (V6, 1447 designs). Outside it the gate fails the design. Tip growth reads up to 9 % low against the FE (the unsafe sign); the gap-closure limit carries it (below).
- Frequency: above 2780 Hz the iron-loss factor is a held value, not a measurement, so those pole sets are removed before sampling. The factor itself is a measured-over-model ratio from one 18/12 machine.
- Bending: rigid simple supports leave out the bearing compliance. That reads the speed high (unsafe) by an amount with no cited stiffness. The Dunkerley sum, the missing stack stiffness and the mid-span lump read low (safe). The span allowance of 15 mm per end is a placeholder and may be short for a double-bearing set at each end (`docs/r5-sources.md` section 10). The 1.3 margin is not tied to a measured error. No measured bending speed of a small SRM rotor was found, so the figure is not validated.
- Bearing speed: the factor 0.81 is kept by owner decision (2026-11-28, block at light preload A). The NSK "...SUMP3" may be a medium-preload set. Then the factor is too high (unsafe). With the 0.65 factor the NSK grease limit is 20 800 r/min and the top speed is about 17 333 r/min, not 21 600 r/min. This is an owner input: order the NSK at light preload, or confirm the preload and its factor (`docs/r5-sources.md` section 11). From srmapp 0.20.2 (2026-12-11) the NSK is checked at 0.65 until that input arrives, so with no bearing chosen a top speed above 17 333 r/min fails the bearing check. The owner chose the SKF 7005 CD/HCP4A set on 2026-12-11, and both bike example specs name it (`requirements.bearing.candidate`): 34 830 r/min on grease at preload A, so the top speed may reach about 29 000 r/min and ratio 15 (19 890 r/min) passes. From 2026-12-11 (owner review of PR #62) the NSK row uses the exact designation's page, 46 800 r/min grease and 72 800 r/min oil-air, instead of the 32 000 and 37 000 of a different variant: at 0.65 the grease limit is 30 420 r/min, so with no bearing chosen the top speed may reach 25 350 r/min and ratio 15 passes, but the result is labelled provisional because the NSK set derating is not verified (the 0.65 factor is SKF's, and the page does not say whether its speed is for a single bearing or a set). The 25 920 and 29 970 in the table above are the old values at 0.81.
- Gap closure: the centrifugal-only path runs only when the rotor is at or below the bore temperature and the bore is at or above 20 degC, in both cases (the stator and rotor are one material). Then the thermal part opens the gap, so the centrifugal part alone is an upper bound on closure. A hotter rotor gives `not_run`, which never blocks. Where the thermal part runs, the centrifugal growth is raised by 1 / (1 - 0.094) for the FE comparison. The limit is 0.5 x the air gap. 10JNEX900 carries an assumed expansion of 12e-6 1/K (grade C, owner 2026-11-29, not measured), so the full check runs and passes in the 8/6 screening timing case, with the caveat "expansion coefficient is not measured" in the notes.
- Current ripple: hard chopping at zero back-EMF, with V the highest bus voltage, is the safe side. It gives twice the ripple of soft chopping, and the hysteresis controller can chop hard (`soft = 0`), so hard chopping is the case that is sized. L is the lowest L_inc with the end winding at image factor 1.0, divided by 1 + `MEASURED_LU_GAP` (the model Lu reads 45 % high against the Krishnan 6/4 measurement). The inverter is not chosen. L between two map current nodes is the lower of the two nodes, which costs about 1 to 2 % of current on screening grids (an estimate, not measured). The derivation of the constant is in `docs/r3-sources.md` section 8.
- Rating at shaft torque: the loss torque counts all iron loss, with the iron factor, as drag. That is the safe side. The rated drop in torque is explained exactly by the loss torque (table above). The rating takes about 4.5x longer (3298 s against 739 s after warm-started strokes). Open: reuse the worker pool across strokes, and start the loss-torque loop from the previous speed.
- Peak kW/kg is a band from rated to nominal. The peak-heat check (V4) covers one 14 s copper-dominated pulse. The cooling paths and a 30 s peak from warm have no measured check, and the continuous rating has none.
- Rating time after the iron-factor change (2026-11-29, `docs/validation/rating_iron_grid_screening.json`): 1424.1 s for the 2-speed profile against 1388.0 s in `rating_speedup_profile_after.json` (same script), +2.6 %, under the 5 % rule. `RATING_BUDGET_S` and srmweb stay unchanged. The six-speed run was not re-timed.

## Loss-only search

Plan `docs/superpowers/plans/2026-11-30-loss-only-search.md`, srmapp 0.15.0. Decisions of the builder (2026-11-30):

1. Ranking metric: `em_peak_kw_per_kg` is the lowest envelope power over the speed grid from the base speed up, divided by the mass (the min-from-base rule of `rated_peak_kw_per_kg`). It is air-gap power with the `J_SCREEN` RMS screen and no iron, windage or friction loss. On the 8/6 screening case the shaft rating is 10.1 to 11.8 % below the air-gap rating, both in the rated set (table at the top of this file). The offset differs per design, so the metric orders designs and the rating of the finalists decides.
2. Heat proxy point: the required continuous shaft torque at each rating speed at or above the base speed, in the rated set (iron factor high, torque factor 1 + `TORQUE_FLOOR`, mechanical loss at the high end). Speeds below the base speed carry the same torque at lower frequency, so they are dominated. `continuous_loss_w_per_kg` is the largest total loss over those speeds divided by the mass.
3. Copper in the proxy: DC copper at the hot-spot limit temperature (the resistance the rating uses), which is its upper end. Skin and proximity loss (wire mode only; density mode has none and the note says so) scale as 1/rho, so at that temperature they are at their low end; the proxy takes them at the hot-spot limit temperature.
4. No stroke at the proxy point: the design is infeasible, with the note "loss only: no stroke reaches the required continuous torque at N rpm". A cooling refusal makes it infeasible as in the rated mode.
5. Finalists: per (ratio, cooling), seeds pooled, lines deduplicated by id: feasible designs with finite EM peak kW/kg, ordered by (EM peak kW/kg high first, loss W/kg low first with NaN last, mass), the first `finalists` (default 5, 1 to 10). The loss is a tie-break and a column, never a cut, because no measured link from W/kg to hot spot exists for these designs.

Accuracy against the 10 to 15 % target: the proxy is a loss, not a temperature. Its iron part carries the rated iron factor (`K_IRON_HI`, per-machine curves since srmapp 0.17.0) and `iron_uncertainty_rel` (fit + grade C 25 % + 2 %), so it is a ranking aid with about +-30 % on the iron share. The EM peak is air-gap power. The 10.1 to 11.8 % offset is the shaft rating against the air-gap rating, both in the rated set, on the 8/6 screening case. The smoke finalist shows a ratio of 1.44 (EM peak 1.58 kW/kg, rated peak 1.10 kW/kg). Both values come from the rated line on the same winding (42 turns x 1 path); the gap is the rated set (high iron factor, torque factor, high mechanical loss) in a rating that ended infeasible (no stroke at 6630 rpm). The loss proxy and the ranking used another winding (93 turns x 2 paths; EM peak 1.51 on the design line). Its nominal peak was 1.56 kW/kg against the EM peak of 1.58 kW/kg. The smoke run was made before the winding order of the loss-only branch was matched to the rating (the proxy winding was the first ranked winding, not the first one the rating tries). It was not re-run: a finalist rating takes 3 h. Only the rated finalists carry numbers that the target applies to.

### Smoke run record

Spec `examples/bike_search_smoke.json`, run `runs/bike-smoke-loss2`, LattePanda, wall time 4 h 21 min.

| Item | Value |
|---|---|
| Candidates sampled | 30 |
| Run line counts | dropped before evaluation: validator 6, fit 2, length 1; stage 1 rejected 22; limit rejected: rotor stress 1 |
| Designs evaluated | 6 |
| Seconds per loss-only design | median 768, range 578 to 1115 |
| Seconds per rated finalist | 10 889 (one finalist) |
| Seconds per rated design, old rated path (8/6 case) | 3298 |
| Finalist | e09b86041e59 |
| EM peak, finalist line / design line | 1.58 / 1.51 kW/kg (different windings) |
| Loss proxy (design line) | 94.8 W/kg at 19 890 rpm |
| Rated continuous / peak | 0.26 / 1.10 kW/kg |
| Nominal peak | 1.56 kW/kg |
| Rating verdict | infeasible: no winding holds the rated hot-spot limit; best winding fails at 6630 rpm, no stroke reaches the required torque (4 of 18 EM-feasible windings checked) |
| Winner | none |
| Memory peak | 24 GB plus 15.6 GB swap |
| Setup file check | the exported file equals `finalist_inputs` of the rated line: True; it differs from the design line only in `turns_per_pole` (93 against 42) |
| Map cache-hit check | not made (not measured) |

## Stack solve (srmapp 0.16.0)

Why: the smoke search sampled the stack at random. Stage 1 rejected 22 of 30 candidates at their sampled stack, and the one feasible design was a draw. A probe showed that a lamination the draw rejected is feasible at a longer stack.

Decisions (2026-11-30):

1. Solve the stack per candidate. The 2D map is reused exactly (`rescale_stack`) for every stack step, so the search costs winding scans only. The finalist rating rebuilds the map at the solved stack (the map hash covers the stack length; about 430 s per finalist, estimate); the numbers are equal.
2. The generator gives every candidate the top stack: the smaller of 1.2 x OD and `max_length_m` less both end windings. A lamination whose end windings alone reach the limit is dropped under "length".
3. Stack target: max(margin, 1.10) x (1 + `rated_allowance`), `rated_allowance` 0.12. Default 1.232. The two factors cover the same model error, so the larger one is taken, not the product.
4. Bracket: top is the candidate stack. Bottom is the stack at which the optimistic torque bound reaches the target. No shorter stack can meet it.
5. Root search: scan the top. If it misses, keep it with a note. Otherwise log-secant on the worst ratio, first exponent 0.8, then from the last two scans (clamped 0.2 to 2.0). Stop at 2 % of the stack, at the bottom, or after 6 scans. Return the shortest scanned stack that meets the target.
6. "Meets the target": at least one winding in the scan has a worst ratio at or above it. The evaluation chooses its winding from that scan with the normal margin.
7. Mass and length come from the solved machine. `Evaluation.design` carries the solved stack. `Evaluation.id` stays the candidate id, so resume works.
8. Hard limits run at the bottom stack before stage 2 (bending is best there). They run again at the solved stack. A bending failure there makes the design infeasible.
9. The shortlist order uses the mass estimated at the stack the bound suggests, not the mass at the top.
10. A finalist that fails the rated check is not retried at a longer stack. A retry costs about 3 h, and the continuous rating may bind. `rated_allowance` is the lever.
11. The switch is `SearchSettings.stack_solve` and `rated_allowance`. `BikeSpec.settings` accepts both. They are in the run hash.

Probe (design `f0ba4ede038c`, 8/6, OD 168 mm, sampled stack 101.5 mm; required torque 43.2 N·m, margin 1.05; LattePanda, 8 workers):

| Stack mm | Total length mm | Mass kg | Worst ratio | EM-feasible windings | Scan s |
|---|---|---|---|---|---|
| 101.5 | 134 | 11.3 | 0.784 | 0 | 403 |
| 132.0 | 165 | 14.5 | 0.994 | 0 | 434 |
| 162.5 | 195 | 17.6 | 1.151 | 15 | 446 |

The worst ratio grows as about stack^0.82. This lamination reaches 1.05 at about 145 mm.

Cost (estimate): 3 to 4 scans at about 7 min each add about 25 min per design in density mode.

Accuracy against the 10 to 15 % target: the stack solve changes no model. The EM peak kW/kg of the designs compare at the same power. The ranking error is the model error (10 to 12 % between EM peak and rated shaft peak) plus 2 % from the stack tolerance. That is inside the target.

Not verified: that the worst ratio is monotone in the stack for every lamination. The solve never returns a stack that missed the target.

Not verified: the stack is sized for the best winding, but the rated checks try windings in `_torque_first` order. At the solved stack only the top winding may reach 1.232, so the first ones tried (1.10 to 1.2) can fail with `NO_STROKE` under the loss torque, and the `rated_allowance` may not do its job. The smoke re-run records the rated winding's worst ratio.

### Smoke run record

Run: `examples/bike_search_smoke.json`, srmapp 0.16.0, one ratio (15), one cooling (jacket), seed 0, LattePanda, 8 workers, `MemoryMax=24G`. Output `runs/bike-smoke-stack` (git-ignored). Wall time 7 h 10 min; memory peak 16.6 GB (no kill, no swap limit hit).

Counts: 30 sampled, 8 dropped by the validator, 0 by fit, 0 by length, 18 rejected at stage 1, 2 rejected by hard limits (bending 1, rotor stress 1), 6 evaluated, 2 feasible (the run before the stack solve: 1 of 6). Pole sets 16/12 and 24/16 were removed before sampling (stator frequency 3978 and 5304 Hz against the 2780 Hz data end).

| Design | Poles | OD mm | Solved stack mm | Mass kg | EM peak kW/kg | Seconds | Result |
|---|---|---|---|---|---|---|---|
| d41eff3ddb1a | 6/4 | 190.2 | 125.3 (6 scans) | 21.2 | 1.57 | 3274 | feasible; target 1.232 reached |
| 0981911c9c8e | 8/6 | 198.5 | 141.6 (at the limit) | 23.7 | 1.40 | 1107 | feasible; target not reached, worst ratio 1.170, still above the margin |
| 3f7b5172cf62 | 12/8 | 173.4 | 165.0 (limit) | 22.1 | 1.27 | 895 | infeasible; worst 0.932; bending 19 939 against 25 857 r/min; current limit 129.8 A |
| 2b95f0fefda8 | 12/8 | 190.0 | 166.4 (limit) | 26.0 | 0.98 | 913 | infeasible; worst 0.848; current limit 139.9 A |
| a51649947f0f | 8/6 | 157.9 | 151.7 (limit) | 15.1 | 1.96 | 600 | infeasible; worst 0.984 |
| 0adaf0978c08 | 6/4 | 193.4 | 146.9 (limit) | 26.5 | 0.73 | 664 | infeasible; worst 0.646; current limit 140.5 A |

Four of six missed the stack target at the length limit. EM peak of the six runs from 0.73 to 1.96 kW/kg. Design evaluation took 7453 s in total.

Rated check of the two feasible finalists (rated at 8415 s and 9927 s): both failed. No winding holds the rated hot-spot limit; the message is "no stroke reaches the required torque" at the peak, best winding at 6630 r/min. Only 4 of 30 (6/4) and 4 of 26 (8/6) EM-feasible windings were checked (`MAX_THERMAL_CHECKS`), so the `_torque_first` order risk above is still open.

| Finalist | Rated continuous / peak kW/kg | Nominal continuous / peak kW/kg | Rated peak over EM peak |
|---|---|---|---|
| d41eff3ddb1a (6/4) | 0.34 / 0.74 | 0.93 / 1.55 | 0.47 |
| 0981911c9c8e (8/6) | 0.22 / 0.37 | 1.02 / 1.38 | 0.26 |

Winner: none.

What it means: the stack solve works (it found 125.3 mm in 6 scans for the 6/4, and the 8/6 reaches 1.170 at the limit). The rated check is now the blocker. The `rated_allowance` of 0.12 is far too small: rated peak is 0.26 to 0.47 of the EM peak, not 0.88. The nominal set holds (nominal peak 1.55 and 1.38 kW/kg, near the EM peak); the set with every row at its unfavourable end fails. The cause is not yet separated between the unfavourable iron factor (3.3 to 13 times the model), the shaft-torque loss and the heat limit. That is the next item.

Accuracy against the 10 to 15 % target: not reachable yet. No design has a rated value, so no kW/kg number from this run can be stated within a band.


## Rated row diagnosis (2026-12-02)

Why: both smoke finalists failed the rated check (see "Smoke run record"). This run separates the cause by row.

Script `examples/rated_row_diagnosis.py` (commit 864ebdf). It takes the 12 windings of each finalist and runs the rated check with one row at its unfavourable end, with none (nominal) and with all. Output `runs/rated-row-diagnosis/summary.md` and `checks.jsonl` (git-ignored). 312 checks, 11 h 20 min, 20 GB peak, 0 errors.

Findings:

1. The iron row alone fails every one of the 12 windings on both finalists. The 6/4 fails at 16 575 to 19 890 r/min (hot spot); the 8/6 at 13 260 r/min.
2. Every other row passes alone, except `em_torque` on the last winding of each family (33x1 and 66x2 on the 6/4; 46x1 and 92x2 on the 8/6).
3. Nominal passes on every winding.
4. No winding passes the full rated set. The 4-winding check cap (`MAX_THERMAL_CHECKS`) was not hiding a pass.

Headroom to the hot-spot limit, 6/4, winding 30x1, peak transient: nominal +46.0 K, iron row alone -3.4 K, liner row alone +34.7 K, all rows -17.7 K.

What it means: the iron factor (3.3 to 13 times the model, taken from Kiyota 18/12) causes the failure. Research on it is in `docs/research/iron-loss-factor.md`: the factor is probably not an iron-loss error, and AC copper loss is likely counted twice.

Next: re-derive the iron factor (remove the AC copper double count; check on Kiyota, Materu and Newcastle). Plan in progress.

### After the iron factor re-derivation, srmapp 0.17.0 (2026-12-04)

Same script, new output `runs/rated-row-diagnosis-k17/` (`summary.md`, `checks.jsonl`; git-ignored): the two smoke finalists, 12 windings each, 312 checks, about 8 h, 0 errors. Factor change: `docs/r3-loss-results.md` "Iron factor without the AC copper double count".

- The iron row passes alone on all 24 windings (it failed on all 24 before). Every other row passes alone, except `em_torque` on the last winding of each family (33x1, 66x2; 46x1, 92x2), as before. Nominal passes on every winding.
- No winding passes the full rated set. All failures are at 6630 r/min (base speed).
- 6/4 (d41eff3ddb1a): 9 windings fail on the hot spot (peak transient at 6630 r/min), over the limit by 9.1 to 22.3 K (30x1 -9.2 K, 59x2 -9.1 K, 32x1 -22.3 K). 33x1, 65x2 and 66x2 fail with "no stroke reaches the required torque" (headroom still +8.8 to +10.2 K); 33x1 and 66x2 also fail the `em_torque` row alone.
- 8/6 (0981911c9c8e): all 12 fail with "no stroke reaches the required torque" at 6630 r/min with 48 to 52 K of heat headroom left. EM ratio of the rated set 1.106 to 1.153 (needs 1.232, the stack target; the stack solve stopped at the length limit). This is an EM-margin limit, not a heat limit.

Row cost on the 6/4 30x1 (headroom to the hot-spot limit, peak transient): nominal +46.0 K; iron -18.4, liner -11.3, em_torque -10.4, contact -9.5, mechanical_loss -2.0, lamination_k -1.9, cross_wire -1.2, cooling_h -0.1, end_winding_model -0.1, air_gap and thermal_mesh 0; the sum is 54.9 K; all rows together -9.2 K (a change of -55.2 K). The 59x2 winding reads the same way (iron -18.2, liner -11.1, em_torque -10.9, contact -8.3).

What it means: the iron factor is no longer the single cause. The unfavourable end of each stacked row (liner, EM torque, contact) costs about 10 K each and together they exceed the 46 K of headroom. The 8/6 needs more EM margin (a longer stack, or a lower rated torque), not more cooling. Owner question open: the stacking rule (all rows at the unfavourable end at once) and the liner and contact specification.

Accuracy against the 10 to 15 % target: the EM numbers are about 2 to 3 % against other FE tools (Maxwell, FEMM); against measured machines the budget's measured gap is 15 % (La, psi_max) and 19.2 % (peak torque), at or above the owner's 10 to 15 % target; the thermal rating is a band (nominal to rated) until a prototype measures it. No design has a rated value yet, so no rated kW/kg can be stated within a band.

### After the statistical stack, srmapp 0.18.0 (2026-12-05)

Same script, new output `runs/rated-row-diagnosis-stack/` (rows nominal and stack). The rule is in `docs/r5-thermal-results.md` "Statistical stack rule". The worst case (every row at once, table above) stays beside it.

- 6/4 (d41eff3ddb1a): 10 of 12 windings pass the stack. Best 59x2@138.4A +20.0 K and 30x1@136.1A +17.4 K (nominal 46.0 K); tightest passing 65x2@125.7A +8.7 K. 33x1 and 66x2 fail the torque reach (peak, 6630 r/min).
- 8/6 (0981911c9c8e): 9 of 12 pass. Best 85x2@150.3A +22.9 K (nominal 63.9 K). 46x1, 92x2 and 91x2 fail the torque reach at 6630 r/min (EM ratio 1.106 to 1.115; the passing windings have 1.122 or more).
- Worst case: no winding of either finalist passes (6/4 hot spot over by 9 to 22 K; 8/6 no stroke at 6630 r/min).
- Rating time 7467 s (8/6 screening), 2.26x the single-set rating.

What it means: the owner's stack rule gives both finalists a passing winding. The worst case is shown beside, not hidden. Next: the owner says "go" for the full bike search (ratios 8, 12, 15); the 100 GB `cache-bike` strokes are deleted just before it.

Accuracy against the 10 to 15 % target: EM is 15 % (La, psi_max) and 19.2 % (peak torque) against measured motors, above the target; the thermal rating is a band until a prototype is measured.

## Full bike search (2026-12-05 to 2026-12-08)

Service `bike-full`, spec `examples/bike_search.json` (ratios 8, 12, 15; jacket cooling; 2 seeds x 12 designs per ratio; loss-only ranking, top 5 finalists rated per ratio), output `runs/bike-full/` (git-ignored; `search.jsonl`, setups in `runs/bike-full/setups/`), srmapp 0.18.1. Wall time 3 d 2 h 39 min (5 Dec 15:41 to 8 Dec 18:19 WIB), cgroup memory peak 20 GB (cap 24 GB), 0 restarts. A finalist rating took 4.1 to 6.0 h.

- Ratio 8: 24 designs, none feasible. It needs 81 N·m peak (54 at ratio 12, 43 at ratio 15); at the 1.232x stack target every design reached the 180 mm length limit first (best 1.02x). A size limit of the 200 x 180 mm box, not a bug.
- Ratios 12 and 15: rated finalists below (rated = statistical stack; worst = every row at once; headroom = least hot-spot headroom of the rated check).

| Ratio | # | Design | Poles | OD mm | Stack mm | Mass kg | Rated cont / peak kW/kg | Worst cont / peak | Headroom K | Feasible |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 | 1 | b376eda53948 | 8/6 | 196.9 | 117.7 | 19.09 | 0.91 / 1.58 | 0.61 / 0.85 | 25.7 | yes (winner) |
| 12 | 2 | 9f32cdd31b69 | 12/8 | 173.9 | 161.3 | 19.17 | 0.93 / 1.45 | 0.61 / 0.68 | – | no stroke at 5304 r/min |
| 12 | 3 | 006cc8ecf7e3 | 8/6 | 183.0 | 145.5 | 20.95 | 0.79 / 1.43 | 0.51 / 0.51 | 25.4 | yes |
| 12 | 4 | 536a72b84afd | 8/6 | 199.9 | 139.3 | 22.56 | 0.74 / 1.34 | 0.52 / 0.76 | 27.2 | yes |
| 12 | 5 | 68688025bc9b | 12/8 | 186.9 | 159.2 | 22.68 | 0.76 / 1.33 | 0.50 / 0.55 | 24.3 | yes |
| 15 | 1 | 22cb25162f06 | 8/6 | 196.9 | 96.4 | 16.05 | 1.00 / 1.87 | 0.56 / 0.56 | 13.0 | yes (winner) |
| 15 | 2 | 2c3061ba5bc2 | 8/6 | 183.0 | 128.6 | 18.74 | 0.74 / 1.61 | 0.46 / 0.72 | 1.8 | yes |
| 15 | 3 | 20354d0f4733 | 12/8 | 173.9 | 161.3 | 19.17 | 0.88 / 1.49 | 0.52 / 0.75 | – | no stroke at 6630 r/min |
| 15 | 4 | fc1923066ccc | 8/6 | 199.9 | 116.6 | 19.32 | 0.78 / 1.56 | 0.49 / 0.90 | 7.7 | yes |
| 15 | 5 | a32c15aaf0f7 | 8/6 | 192.7 | 129.8 | 21.59 | 0.64 / 1.21 | 0.39 / 0.50 | – | no stroke at 6630 r/min |

Rated values of an infeasible finalist are from its first checked winding. The three failures are torque reach at base speed, not heat (headroom 53 to 58 K left).

What it means: the best design is the ratio 15 winner, an 8/6 of 196.9 mm OD and 96.4 mm stack, 16.05 kg, rated 1.00 kW/kg continuous and 1.87 kW/kg peak (nominal 1.35 / 2.07). It is lighter and denser than the ratio 12 winner (19.09 kg, 0.91 / 1.58). Its worst case is 0.56 / 0.56 kW/kg: with every row at once its peak is no higher than its continuous. Winners and finalists are setup files in `runs/bike-full/setups/` (`r12-jacket-winner`, `r15-jacket-winner`). Next: confirm the top designs at full accuracy.

Accuracy against the 10 to 15 % target: EM is 15 % (La, psi_max) and 19.2 % (peak torque) against measured motors, above the target; peak kW/kg is a band from rated to nominal; the thermal rating is a band until a prototype is measured.

### Copper study at half base speed, 10 December 2026

The local study `ee74e4b7` stopped before completing the comparison.
The saved job status is `cancelled`. Its spec used a 300 V bus, a jacket,
two seeds and ratios 8, 12 and 15. The log contains only ratio 8.
Of the five requested finalists, two have ratings.

| Design | Mass, kg | Rated peak / continuous, kW/kg | Saved verdict |
| --- | ---: | --- | --- |
| 1c30950742d0 | 18.90 | 1.50 / 0.98 | Torque shortfall at 5,304 r/min |
| fe094225fe6c | 20.06 | 1.50 / 0.88 | Feasible at this stage |

Source checked on 20 December, srmapp 0.19.0, local study log
`studies/ee74e4b7-fd6d-4849-ab61-846df8e5bb6b/search.jsonl`,
SHA-256 `de89069855a19cfdfc8d17d0cdd73f79905371bfc54b37541661401f0a47ca21`.
The aluminium study below used a different ratio and cooling.
Neither identifies the effect of base speed alone.

## Boost and device peak (2026-12-11)

What changed (owner decisions 2026-12-10 and 2026-12-11; srmapp 0.20.0, srmweb and `web/` 0.14.0):

- Density-mode windings carry the device peak current (`phase_current_a`) up to the peak screen. Before, they stopped at the 20 A/mm² density, which cut the peak.
- The rating adds a boost value: 40 kW at 355 V for 10 s (355 V is an estimate). It is an output. The binding limit is heat, current or voltage. A boost problem never fails an evaluation.
- The ripple limit uses the highest of the max bus, bus and boost voltage.
- The bike specs add two spray-only coolings, `spray_nozzle` and `spray_shaft` (no jacket), beside `jacket`.

Why: the 2026-12-08 winner (ratio 15, 8/6; EM 2.08, rated 1.87 and continuous 1.00 kW/kg) was limited by the density cap and had no boost figure.

Results: to follow from the bike study. Accuracy against the 10 to 15 % target is unchanged: EM is 15 % (La, psi_max) and 19.2 % (peak torque); boost and rating are bands until a prototype is measured.

### Check study 7843623a (2026-12-10 to 2026-12-13, LattePanda)

Spec `examples/bike_search_smoke.json`: ratio 15, seed 0, coolings jacket, spray_nozzle, spray_shaft, peak 10 s, boost 40 kW at 355 V for 10 s; srmapp 0.20.0; `screening`. 18 design lines (6 designs x 3 coolings), 9 feasible on the EM search, 6 finalists rated. Search 2.1 h (jacket 58 min, each spray cooling about 34 min before the shared search of srmapp 0.20.1). Total about 43 h.

| Cooling | Design | Rating h | Rated peak kW/kg | Rated continuous kW/kg | Boost kW (binding) | Fails |
|---|---|---|---|---|---|---|
| jacket | a51649947f0f | 6.87 | 0.92 | 0.85 | 11.1 (heat) | hot spot, continuous, 6630 r/min |
| jacket | d41eff3ddb1a | 6.59 | 0.55 | 0.48 | 12.8 (heat) | hot spot, continuous, 6630 r/min |
| spray_nozzle | a51649947f0f | 6.37 | 0.76 | 0.76 | 9.1 (heat) | hot spot, continuous, 6630 r/min |
| spray_nozzle | d41eff3ddb1a | 6.90 | 0.77 | 0.42 | 16.7 (heat) | no stroke at the required peak, 6630 r/min |
| spray_shaft | a51649947f0f | 7.51 | 1.62 | 1.03 | 22.6 (heat) | no stroke at the required peak, 6630 r/min |
| spray_shaft | d41eff3ddb1a | 6.32 | 0.82 | 0.49 | 20.2 (heat) | no stroke at the required peak, 6630 r/min |

No finalist passes the rated set and every boost is heat-bound at 9 to 23 kW, below the 40 kW target. Spray-only has no stator cooling path in the model, so its continuous ratings read low.

### Two ratings side by side (benchmark bench-2x, 2026-12-13)

The two jacket finalists rated at once (`examples/rating_memory_probe.py`, `--workers 8` each, one `systemd-run --user --scope` with MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G; srmapp 0.20.2, study cache). The ratings equal the single runs' values exactly.

| Design | Alone (study) | Side by side | Change | Strokes |
|---|---|---|---|---|
| a51649947f0f | 24 722 s (6.87 h) | 31 852 s (8.85 h) | +28.8 % | 1053 |
| d41eff3ddb1a | 23 720 s (6.59 h) | 30 561 s (8.49 h) | +28.8 % | 931 |

Wall time for both: 31 853 s (8.85 h) against 48 442 s (13.46 h) one after the other: 34 % less, 1.52 x the throughput. Load mean 8.4, peak 12.8 of 16 logical CPUs (5-min samples, 107). Memory: anonymous peak 7.0 GB, cgroup peak 21.5 GB (mostly page cache), swap 0; each process peaked at about 1.6 GB RSS. The single runs' stroke counts were not recorded, so the change is in time only. The 1329 stroke files the benchmark wrote (55 GB) were deleted afterwards.

### Levers study 9a59d7ec: aluminium coils and base speed at half of top speed (2026-12-13 to 2026-12-14)

Spec: `examples/bike_search.json` with ratio 15, cooling `spray_shaft` only (spray-only, no jacket), `base_share` 0.5 (base 9945 r/min, peak torque 28.8 N·m), coil `aluminium_1350`, seeds 0 and 1, 3 finalists; srmapp 0.20.2; `screening`. Search 3.5 h: 24 designs, 10 feasible. The study was cancelled at its rating step and the 3 finalists were rated with `examples/rating_memory_probe.py`, two at a time (`--workers 8` each, one scope with MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G). The probe summary has no boost fields.

| Finalist | Mass kg | EM peak kW/kg (search) | Rating h (strokes) | Rated peak / continuous | Nominal peak / continuous | Worst peak / continuous | Fails (rated set) | Winding |
|---|---|---|---|---|---|---|---|---|
| 5b341c3af754 | 8.94 | 3.70 | 12.0 (1413) | 1.67 / 0.87 | 3.17 / 1.54 | 2.25 / 0.68 | no stroke at the required torque, 9945 r/min (hot spot 12.5 K below) | 41 turns, 1 path, 141.4 A |
| b54a7bfcb9a7 | 9.16 | 3.61 | 8.35 (1036) | 0.94 / 0.94 | 3.56 / 1.72 | 2.66 / 0.81 | no stroke at the required torque, 9945 r/min (28.0 K below) | 36 turns, 1 path, 131.6 A |
| 930669cc2334 | 9.16 | 3.60 | 9.2 (1351) | 1.49 / 0.93 | 2.79 / 1.44 | 1.14 / 0.84 | hot spot 5.4 K above the limit, 9945 r/min | 61 turns, 2 paths, 129.4 A |

No finalist passes the rated set. Against the 2026-12-08 winner (16.05 kg; EM 2.08, rated 1.87 peak and 1.00 continuous kW/kg) the levers halve the mass and raise the nominal peak to 2.8 to 3.6 kW/kg, but the rated peak is 0.94 to 1.67 kW/kg. The winding currents are 129 to 141 A, below the 170 A device peak: the ripple limit lowers them more on these low-inductance windings. The 2445 stroke files of the ratings (102 GB) were deleted afterwards.

#### Coil current density of the levers finalists and the 2026-12-08 winner (2026-12-14, read only)

The RMS current density at the rated continuous and rated peak points (base and top speed) is **not saved** for any of these designs. The ratings store torques, hot spots and their locations per speed, but not the stroke currents (the probe JSON of the levers finalists has only a summary; the winner's stored evaluation, case 4cfd2378, has per-speed torques). Getting those numbers needs the rated strokes solved again (each covers the loss torque from its own field solve), so they were skipped. What the saved setups and windings give without a solve:

| Design | Turns / paths | Conductor area mm² (fill 0.5) | Winding current limit A | Peak density at the limit A/mm² | Saved RMS figure |
|---|---|---|---|---|---|
| 5b341c3af754 | 41 / 1 | 3.905 | 141.4 | 36.2 | none |
| b54a7bfcb9a7 | 36 / 1 | 4.920 | 131.6 | 26.7 | none |
| 930669cc2334 | 61 / 2 | 2.170 | 129.4 | 29.8 (per path) | none |
| 22cb25162f06 (2026-12-08 winner) | 46 / 1 | 5.937 | 118.7 | 20.0 | 13.9 A/mm² (82.7 A): worst phase RMS over the EM peak envelope speed grid (`Evaluation.j_rms`), not a rated point |

Conductor area = fill x coil-side area / turns (density mode, one strand); peak density = current limit / (area x paths). The winner's area equals its stored `copper_area` (5.9365 mm²). Its rated hot spot at 3315 r/min sits in coil side `coil_D2-` (continuous) and end winding `end_D2` (peak).

### Reproduction note, 20 December 2026

The 46 turns above belong to the rated record. The earlier search selected
47 turns and the later coupling check selected 60. The winner setup uses Auto.
See the [record comparison](reviews/2026-12-20-recovery-review.md) before reuse.
