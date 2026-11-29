# Bike v1: refined current grid and conduction-mode iron factor

Merged 2026-11-29, PR #50. Versions after the merge: srmapp 0.14.0 (srmcore 0.8.0 and srmweb 0.12.3 unchanged).
Plan `docs/superpowers/plans/2026-11-29-iron-factor-current-grid.md`. Detailed results `docs/r3-loss-results.md` (section "Refined current-limit grid and conduction-mode iron factor (2026-11-29)").

## Goal

Make the rated iron heat safe at high power. The continuous-conduction points of the Kiyota 18/12 had iron heat above the single-pulse curve, and the current-limit grid moved the RMS by up to 16 %.

## What shipped

- `min_copper_stroke`: a fine current-limit pass (`N_REFINE`) below the lowest feasible coarse level.
- `K_IRON_HI_CONTINUOUS` ((1740 Hz, 10.9), (2780 Hz, 13.0)) in `srmapp.cooling`; the rated set picks the curve per stroke. `K_IRON_HI` is ((1500, 3.3), (2780, 7.0)).
- Gate V4 re-run with the new curve. Docs: `docs/r3-loss-results.md`, `docs/r5-thermal-results.md`, `docs/bike-v1-gates-results.md`, `CLAUDE.md`.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| (b) current variant RMS | 129.8 A and 130.1 A against 130 A (was 136.7 A and 117.4 A) | LattePanda, `full`, yoke 16.3 and 15.5 mm |
| Refined grid against 192 levels | about 1 % (at most 1.1 %) | `docs/validation/kiyota_current_grid.json` |
| Rated iron heat at high-power continuous points | at least 100 % of measured, about +31 % at 59 kW (was 38 to 71 %) | `docs/validation/kiyota_grid_*.json` |
| `K_IRON_HI`(1500) | 3.2 to 3.3: point (a) ratio 3.170 to 3.204 (16.3 mm), 3.082 to 3.098 (15.5 mm), because fine levels now reach it (128.17 A, coarse 128.21, reference 127.98) | same |
| Gate V4 re-run | passes: 39.21 K against 39.5 K (r +0.00725), printed 41 K r +0.0455, band 36.53 to 42.48 K; implied residual 0.007251, constant stays 0.007159 | `docs/validation/r5_v4_kiyota.json` |
| 8/6 screening rating, 2 speeds | 1424.1 s against 1388.0 s (+2.6 %, under the 5 % rule); `RATING_BUDGET_S` unchanged; six-speed run not re-timed | `docs/validation/rating_iron_grid_screening.json` |

Against the 10 to 15 % target: the current-grid RMS error is now about 1 %. The nominal iron loss is still 3 to 13 times below the measured "iron and other", so the iron loss is not predicted within the target; the rated factor covers it on the safe side. The rated power at high speed goes down.

## Decisions

- 2026-11-29, builder: one factor per conduction mode, the largest measured/model ratio over both yokes and both current variants, rounded up to 0.1.
- 2026-11-29, builder: `END_WINDING_PEAK_RESIDUAL` stays (difference under 0.0001).
- 2026-11-29, builder: the rating budget stays (+2.6 % against the 2-speed baseline).

## Open after this step

- Nominal iron loss is 3 to 13 times below the measured value; no cited split of stray and AC copper loss (tracker).
- The continuous factor below 1740 Hz is a held value with no measurement behind it (safe side).
- Mutual coupling under continuous conduction is not modelled; Bike motor v1 part 4 measures it on the winner.

## Evidence

PR #50, CI green (9 of 9 checks). Fast tests run: `tests/app/test_cooling.py`, `tests/app/test_iron_factor_kiyota.py`. Also run, all passed: `tests/app/test_thermal_drag.py`, `tests/app/test_drive_continuous.py`, `tests/app/test_thermal_summary.py`, `tests/thermal/test_thermal_kiyota.py` (the app suite: 575 passed, 1 skipped).
