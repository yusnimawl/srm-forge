# Bike v1: iron factor re-derivation

Merged 2026-12-04, PR #54 (CI 9 jobs green). Versions after the merge: srmapp 0.17.0 (srmcore 0.8.0, srmweb and `web/` unchanged).
Plan `docs/superpowers/plans/2026-12-03-iron-factor-rederive.md`. Detailed results `docs/r3-loss-results.md` (section "Iron factor without the AC copper double count (2026-12-03)"), record `docs/validation/iron_factor_rederive.json`.

## Goal

Stop the rated check failing every bike finalist on the iron row. The old factor (3.3 to 7.0 single pulse, 10.9 to 13.0 continuous) divided the measured "iron and other" loss by the model iron loss, and that figure also holds AC copper, which the rated heat counts again.

## What shipped

- Corrected ratio per point: (measured iron-and-other + stray add-back - model AC copper, exact proximity) / model iron, for both Kiyota 18/12 yokes and the Materu 6/4 rows (rule R2).
- `K_IRON_HI` ((154.9 Hz, 5.0), (553.6, 1.7), (1500, 1.7), (2780, 3.5)) and `K_IRON_HI_CONTINUOUS` ((1740, 5.3), (2780, 5.3)) in `srmapp.cooling`: a node per machine, no fall inside one machine family.
- `END_WINDING_PEAK_RESIDUAL` 0.007159 to 0.004429 after the V4 re-run.
- Newcastle 12/8 data recorded in `docs/r3-sources.md` as a cross-check only.
- Docs: `docs/r3-loss-results.md`, `docs/r5-thermal-results.md`, `docs/bike-v1-gates-results.md`, `docs/research/iron-loss-factor.md`, `CLAUDE.md`.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Kiyota AC copper share of the measured loss | (b) 2263 of 4400 W, f7 5202 of 6989 W | `docs/validation/kiyota_ac_*.json` |
| Corrected ratio, Kiyota | single pulse 1.4 to 3.4, continuous 3.0 to 5.3 (raw 2.8 to 13.0) | `docs/validation/iron_factor_rederive.json` |
| Corrected ratio, Materu 6/4 | 1.3 to 4.9, highest at 154.9 Hz | `docs/validation/materu_ac.json` |
| Gate V4 | passes: nominal end-lump peak 39.33 K against 39.5 K, band 36.54 to 42.48 K | `docs/validation/r5_v4_kiyota.json` |
| Rated row diagnosis, iron row alone | passes on 24 of 24 windings (failed on 24 of 24) | `runs/rated-row-diagnosis-k17/`, `docs/bike-v1-gates-results.md` |
| Rated row diagnosis, full rated set | passes on 0 of 24: 6/4 hot spot over the limit by 9 to 22 K at 6630 r/min; 8/6 no stroke at the required torque with 48 to 52 K of heat headroom | same |

Against the owner's 10 to 15 % target: EM numbers are about 2 to 3 % against other FE tools (Maxwell, FEMM); against measured machines the budget's measured gap is 15 % (La, psi_max) and 19.2 % (peak torque), at or above the owner's 10 to 15 % target. The thermal rating is a band (nominal to rated) until a prototype measures it. The nominal iron loss is still 1.3 to 5.3 times below the corrected measurement, so iron loss is not predicted within the target; the factor covers it on the safe side.

## Decisions

- 2026-12-03, owner (O2): a node per machine, not one factor for all machines (one factor would give 5.0 at 1500 Hz from Materu at 155 Hz).
- 2026-12-03, owner (O1): continuous factor held at 5.3 below 1740 Hz (default kept).
- 2026-12-03, builder: the same no-fall hold applies to the continuous curve above 1740 Hz (own 3.5, held 5.3) (safe side; only above 1740 Hz, the bike tops at about 1330 Hz).
- 2026-12-03, builder: Newcastle 12/8 not reproduced (noisy, 20 to 266 Hz, gaps); cross-check only.

## Open after this step

- The rated set still fails on the stacked rows at base speed (liner, EM torque, contact about 10 K each on the 6/4); the 8/6 needs more EM margin. Owner question on the stacking rule and the liner and contact specification (tracker).
- Stray loss stays inside the factor; end-turn proximity and circulating current are not in the AC copper; one machine family sets every node above 554 Hz.
- The bike runs mostly continuous conduction below 1740 Hz, so its factor is 5.3, not 1.7.

## Evidence

CI result and suites: to be filled in the merge session (fast suites on 3.12 and 3.14). Reviews: each plan task reviewed clean. Bench runs on the LattePanda: Kiyota and Materu AC copper (4 h 10 min), V4 re-run, rated row diagnosis (312 checks, about 8 h, 0 errors).
