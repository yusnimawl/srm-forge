# Bike v1, boost and device peak

Merged 2026-12-11, PR #60. Versions after the merge: srmapp 0.20.0, srmweb and `web/` 0.14.0 (srmcore stays 0.8.0).
Spec: core spec §11 row 2026-12-10 and owner answers 2026-12-11. Plan `docs/superpowers/plans/2026-12-11-boost-and-device-peak.md`. Results `docs/bike-v1-gates-results.md` "Boost and device peak".

## Goal

Rate every bike design on the normal 30 kW peak (now 10 s) and report its boost power: the most shaft power it holds for 10 s at about 355 V within the 170 A device peak. Let coils use the device peak instead of a fixed 20 A/mm². Run the bike study with oil spray.

## What shipped

- `Requirements.boost` (`Boost`: power, bus voltage, duration): an output only. The rating runs a peak-only pass at the boost voltage and duration per rating speed, with its own strokes; binding `heat`, `current` or `voltage`. Any boost failure adds a note and never fails an evaluation.
- `Evaluation.boost_kw_per_kg`, `boost_min_kw`, `boost_meets` (against 40 kW), `boost_binding`; `Rating.boost`, `boost_nominal`, `boost_n_strokes`.
- Density windings carry `phase_current_a` (170 A) when it is set, up to the peak screen (80 A/mm²); the map range covers it. Without a device peak, `J_PEAK` (20 A/mm²) still applies.
- The ripple limit uses the highest of the max bus, bus and boost voltages.
- Bike specs: `peak_duration_s` 10, boost 40 kW / 355 V / 10 s (355 V an estimate), coolings `jacket`, `spray_nozzle`, `spray_shaft` (spray with no jacket; each line carries the spray-only note).
- A bad boost is refused when a study is made (422).
- Web: boost line on the design sheet and gallery card, Boost column in the Thermal tab.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Why the old winner stopped at 118.7 A | 20 A/mm² x 5.94 mm² (fixed density), not 170 A or the ripple | stored evaluation of case 4cfd2378 |
| Boost rating on an 8/6 screening fixture | 1754 s for the whole rating at one speed (boost share not split) | `tests/app/test_app_boost.py` (slow) |
| Bike study comparison | to follow (smoke study 7843623a, then the full study) | web app, LattePanda |

## Decisions

- 2026-12-10, owner: boost 40 kW for 10 s above about 50 % charge; peak checked at 10 s; repeat rule in the controller firmware; 170 A stays; spray placeholders 60 °C, 4 L/min, both cited rigs.
- 2026-12-11, owner: boost is an output, not a requirement; no fixed 20 A/mm²; with spray there is no water jacket.
- 2026-12-11, builder: the map range in density mode with a device peak covers the 80 A/mm² peak screen, as wire mode does.
- 2026-12-11, builder: the boost voltage also enters the ripple limit of the device peak (the 170 A must hold at 355 V too); the bike is not affected, since 420 V is the highest voltage.

## Open after this step

- Bike study results with boost and the three coolings (tracker row "Bike study with oil spray").
- The tool cannot model the owner's oil channels inside the stator (slot oil is water-glycol only, no geometry yet), so spray-only ratings read low against the real design (tracker row "Final cooling").
- Repeated boost cycles are not modelled (tracker row).
- A real case that reproduces binding `current` (only stub tests now).

## Evidence

CI run on 8104c12: all fast parts and the web job green. Per-task reviews (task 2 one fix round), a whole-branch review (I1 ruling, I2 and M1 to M5 fixed). vitest 408 pass; `tests/web` fast suite passed.
