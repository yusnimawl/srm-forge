# Magnetic design: coupled check climbs back to full strength

Merged 2026-12-18, PR #71. Versions after the merge: srmapp 0.26.0 (srmcore, srmweb and `web/` unchanged).
Detailed results `docs/coupling-results.md`, `docs/validation/coupling/overlap-climb/summary.md`, `docs/validation/coupling/polarity/summary.md`.

## Goal

The coupled check (`coupled_on_map`) stopped after one all-phase pass on study F's overlap designs: the full joint model found no valid stroke at the currents that cross-saturation moved to. Done when the check settles on those designs at full coupling strength, or says plainly that it did not settle.

## What shipped

- `srmapp.drive.coupled`: each pass runs at a coupling strength (`CoupledStroke.strength`). It tries full strength first. After a pass at reduced strength it tries strengths part way up to full (`STEP_UP` 0.5, 0.25 of the gap), then the same strength, then strengths part way down to 0.5 (`STEP_DOWN` 0.25, 0.5 of the gap), then the `CONTINUATION` floor (0.5, 0.25).
- A stroke is settled only at strength 1 with the current change under 0.5 % and the flux residual under 1 %; anything else stays unsettled, and an unsettled stack is infeasible (the safe side).
- `examples/coupling_check.py --max-passes`; tests for the climb and the part-way step-down.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Points that settle, study F designs 15aa and 2d89, base and top (grouped poles) | 4 of 4 (6, 9, 5 and 8 passes) | cloud and LattePanda, `docs/validation/coupling/` |
| Coupled output over the need, grouped poles | base 0.535 and 0.485, top 0.644 and 0.504 | same |
| Torque lost to coupling against the uncoupled stroke | 36 to 52 % | same |
| Before the part-way step-down | 15aa top cycled between strengths 1 and 0.5 and did not settle in 12 passes | LattePanda, `overlap-climb/` |

## Decisions

- 2026-12-17, owner: "Look into it" (why the check stops after one pass).
- 2026-12-18, owner: "Merge and run study".
- 2026-12-18, builder: after a failed pass the strength drops only part way, so one failure does not throw the climb back to 0.5.

## Open after this step

- The climb takes 6 to 9 passes, so `GoalSettings.max_passes` must be raised for overlap studies (allowed up to 16 since PR #73).
- The check keeps phase A's firing angles for every phase; it does not search angles under coupling (HANDOFF 6.1b).
- With coupling settled, no design reaches the 1.12 gate (tracker row "Coupled stroke check").

## Evidence

CI on the PR head c87738d: 9 jobs green (fast suite on 3.12 and 3.14 in four parts, web). Runner and cloud runs of both study F designs are in `docs/validation/coupling/overlap-climb/` and `polarity/`.
