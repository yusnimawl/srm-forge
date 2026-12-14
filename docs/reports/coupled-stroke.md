# Magnetic design part A: coupled stroke

Merged 2026-12-13, PR #64 (merge commit 229d2e4). Versions after the merge: srmapp 0.21.0 (srmcore stays 0.8.0; `maps.stroke` gains `stroke_values` without a version change, map numbers unchanged).
Spec `docs/superpowers/specs/2026-12-07-generate-programme-design.md` sections 7 to 9. Plan `docs/superpowers/plans/2026-12-13-magnetic-design.md` part A.

## Goal

Measure the error the one-phase map leaves out: the flux each phase puts into its neighbours, which continuous conduction makes larger. Done when the drive can re-check one stroke with every phase solved at once and report the change in torque, current and ripple, so the magnetic design goals (part B) can be built on coupled numbers.

## What shipped

- `srmcore.maps.stroke.stroke_values`: flux linkage of every phase and the torque along a stroke with all phases excited, cached as `strokes/<key>.npz` under its own key; existing keys and `ENGINE_REVISION` unchanged, digest pin updated.
- `srmapp.drive.envelope`: an optional per-angle flux offset through `_run`, `_strokes`, `_stroke_waveforms` and `fixed_stroke(flux_offset=)`; without it the numbers are bit-identical. `capped_map` moved here from `losses`.
- `srmapp.drive.coupled`: `coupled_stroke` runs the uncoupled stroke, solves all phases in FE at its currents, takes each phase's mutual flux, re-runs each phase's voltage equation with it and repeats until the largest RMS change is under 0.5 % (at most 4 passes). Each phase keeps its own current. It returns coupled torque, per-phase RMS currents, ripple and the change against the uncoupled drive.
- `examples/coupling_check.py`: the check on a setup file at base speed (peak torque) and top speed (peak power).

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Base speed, 3000 r/min, 3.20 N·m required | coupled 3.168 N·m against 3.210 uncoupled, -1.30 %, 2 passes | 8/6 screening test machine, cloud container |
| Top speed, 6000 r/min, 1.59 N·m required | coupled 1.555 N·m against 1.599 uncoupled, -2.75 %, 2 passes | same |
| Torque ripple | 1.31 to 1.43 (base), 1.75 to 2.00 (top) | same |
| Phase imbalance | phase RMS currents up to 3 % apart at top speed; mutual flux asymmetry 5.7 % and 7.5 % | same |
| Time | evaluate 1002 s, coupled points 64 s and 53 s (4 workers) | same |

The 8/6 test machine is not a bike design; the bike finalists are checked next on the LattePanda. Accuracy against the owner's 10 to 15 % target: EM stays 15 % (La, psi_max) and 19.2 % (peak torque) off measured motors; coupling moves this machine's torque by 1.3 to 2.8 %, inside that gap but not yet in the budget.

## Decisions

- 2026-12-13, owner: build phase coupling into the magnetic design, not only a finalist check ("Build it in", 12 Dec); approve the four-part plan ("Go ahead", 13 Dec).
- 2026-12-13, builder: the stroke asks for the required torque plus the rated allowance and subtracts the same allowance as loss torque, so the coupled number is a shaft torque.
- 2026-12-13, builder (after review): every phase is re-run with its own mutual flux, since a one-phase re-run copied to the others was wrong by the 5 to 7 % asymmetry; this halved the coupling estimate (-3.41 % to -1.30 % at base).
- 2026-12-14, owner: merge the coupling check fix ("Merge", PR #67).
- 2026-12-14, builder: the lowered ask is in the example script only; the stage-2 goals keep their rule that a stack with no stroke at the required torque x 1.12 is infeasible.

## Open after this step

- Run the check on the levers finalists and the old ratio-15 winner; record in `docs/coupling-results.md` and decide one pass or full iteration for part B (plan part A3). The first run (2026-12-14) gave no numbers: every design reached only about 1.105 to 1.108 x the required torque, below the 1.12 the stroke asks. PR #67 (merged 2026-12-14) makes `examples/coupling_check.py` lower the torque asked in 1 % steps, down to 70 %, until a stroke exists, and prints the share it reached ("ask %"); the rerun is next.
- All phases use phase A's firing angles; a per-phase angle search is not done.
- Stroke pruning in a search also deletes `stroke_values` files.
- Mutual end-winding inductance is not modelled.

## Evidence

Local: drive coupled, envelope, scan equality, layering, import rules, stroke values, engine revision, efficiency map, b waveform, thermal drag, thermal rating core and loss-only tests (not slow) pass. CI on PR #64: fast suite (8 parts, Python 3.12 and 3.14) and web passed on head 4b3b588. Review: one subagent review, finding fixed in commit 35d83b6.
