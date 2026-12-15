# Magnetic design: joint coupled stroke

Merged 2026-12-15, PR #68 (merge commit 433cdc0). Versions after the merge: srmapp 0.23.0 (srmcore stays 0.8.0; `maps.stroke.stroke_values` gains the incremental inductance matrix on request under its own cache key, `ENGINE_REVISION` unchanged, digest pin updated).
Plan `docs/superpowers/plans/2026-12-15-joint-coupled-stroke.md`. Detailed results `docs/coupling-results.md`.

## Goal

Make the coupled stroke follow cross-saturation. The phase-by-phase re-run against a fixed share of the other phases' flux found no stroke on the bike designs (`docs/coupling-results.md`, "Diagnostic: why the re-run finds no stroke"). Done when the three bike designs have coupled numbers that settle, or a recorded reason that they do not.

## What shipped

- `srmapp.drive.joint.joint_stroke`: all phase voltage equations solved together over one period. Each phase reads its own flux on the envelope table rows, scaled by w = min(1, L_jj FE / L_jj map), plus the all-phase flux difference G and the inductance-matrix difference M from the last FE pass. The periodic state is found by Newton/Broyden. With zero coupling every phase reproduces `fixed_stroke` exactly.
- `srmapp.drive.coupled.coupled_on_map` runs one all-phase FE stroke with L_inc per pass. Pass 1 settles on the current change alone (0.5 %); later passes also need the FE flux within `FLUX_TOL` (1 %) of the previous model. `CoupledStroke.flux_residual` reports it.
- `srmcore.maps.stroke.stroke_values(with_l_inc=True)`.
- `examples/coupling_diag.py`: reads a coupling check's cached solves back and explains a missing stroke.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Zero coupling | equals `fixed_stroke` per phase | `tests/app/test_drive_joint.py` |
| 8/6 test motor | settles in 2 passes | cloud container |
| Three bike designs, base and top speed | no point settles: 1 pass, joint stroke invalid on pass 1; coupled numbers equal the first all-phase solve (+3.6 to +62 %); flux residual 102 to 162 % | LattePanda, 2026-12-15, `runs/coupling/pr68/` |
| Coupled solve time | 66 to 86 s a point (with L_inc) | LattePanda |

Accuracy against the owner's 10 to 15 % target: EM stays 15 % (La, psi_max) and 19.2 % (peak torque) off measured motors. Coupling on the bike designs is still unmeasured.

## Decisions

- 2026-12-15, owner: merge PR #68 ("Just merge for me").

## Open after this step

- The joint stroke does not settle on the bike designs: find which part of `valid` fails and fix it (`docs/HANDOFF.md` step 6.1; tracker row "Mutual coupling check").
- The magnetic-only study waits on it, since an unsettled stack is infeasible in the stage-2 goals.

## Evidence

CI on 49991ca: all 9 jobs passed (web, fast suite 3.12 and 3.14 in four parts). The slow suite passed on main 0fd244e just before (265 passed, 5 h 39 min, LattePanda). Independent review of the joint method before the PR; its findings were fixed in the PR.
