# Joint coupled stroke: plan

Goal: replace the phase-by-phase re-run in `srmapp.drive.coupled.coupled_on_map` with a joint solve of all phase
voltage equations, so the coupled check gives the currents and torque a 300 V drive can really reach on the
designs where the present re-run finds no stroke (`docs/coupling-results.md`, "Diagnostic: why the re-run finds no
stroke").

## Why the present re-run fails

- The all-phase solve places the phases right. In code: phase j sits on stator pole (-j mod q) (B on pole 3 of
  the 8/6, aligned at +ε), `aligned_angle` puts phase j at j·ε, `map_values` and `_phase_currents` read phase A's
  table at θ - j·τ/q, and `phase_winding` orders the circuits A, B, C, D. In numbers: the all-phase torque (47.0
  N·m at base) is close to the sum of the phases alone (45.3 N·m); a phase placed a stroke the wrong way would sit
  in its generating region and pull that sum strongly down. The FE itself is energy-consistent (Arkkio equals
  Σ∮ i dψ within 0.5 %).
- The re-run freezes the mutual flux of each phase as a function of angle (all-phase FE flux minus the phase's own
  map flux at the old currents) and asks the phase to follow it with its own voltage. With all four phases on in
  continuous conduction the iron saturates together (cross-saturation), the mutual flux is 67 to 149 % of a phase's
  peak flux and moves up to 0.03 Wb-turns per table step, against 0.0008 to 0.0025 Wb-turns that the 300 V bus can
  move. No phase can follow it, so every phase fails with `beyond` and the result is the first pass, unsettled.
- In a real drive the other phases' currents would not hold their uncoupled shape: each phase's flux is set by its
  own voltage, and the currents follow from the joint flux. The fix solves that joint problem.

## Method

Newton on the whole stroke, one all-phase FE pass per iteration (as now), with the full incremental inductance.

1. Pass k gives, at the stroke angles θ_m (60 over one rotor pole pitch), the phase currents I_k (n_t, q), the FE
   flux ψ_k (n_t, q), the torque and the incremental inductance matrix L_k (n_t, q, q) = ∂ψ/∂i at those currents
   (`post.quantities.incremental_inductance` with the solver's `sensitivity`, which every solver has).
2. Joint drive model, all q phases at once on the fine table grid (n_theta angles per pitch, rotor angle, every
   phase with its own firing angles θ_on + j·τ/q and θ_off + j·τ/q, the same snap as `fixed_stroke`):
   ψ(θ, i) ≈ ψ_k(θ) + L_k(θ)(i - I_k(θ)), ψ_k, I_k and L_k linear between the stroke angles, periodic.
   Each phase per step is in one of three modes, the converter of `envelope._run`:
   - voltage: dψ_j = (v_j - R i_j)/ω dθ, v_j = +V while the pulse is on and -V after;
   - limit: during the pulse, i_j held at the current limit (ideal chopping);
   - zero: after turn-off, i_j held at 0 once it reaches 0 (diode).
   Per step solve the mixed linear system (unknown currents of voltage-mode phases, unknown flux of the others),
   then move phases between modes: voltage to limit when i_j exceeds the limit in the pulse, voltage to zero when
   i_j drops below 0 after turn-off. A limit-mode phase that would need more than +V to hold the limit sets
   `beyond` (as `_run`).
3. Periodic steady state: run whole periods from the end state of the last one until the largest flux change over a
   period is below 1e-6 of the peak flux (at most 50 periods); not converged is invalid.
4. New currents I_{k+1} at the stroke angles from the converged period. Stop when the largest phase RMS change is
   under `COUPLING_TOL` (0.5 %) and the FE flux at I_{k+1} matches the model's within 1 % of the peak flux;
   otherwise the next pass solves FE at I_{k+1}. Damping: if a pass raises the change, take half the step.
   `MAX_PASSES` stays 4; not settled stays `unsettled`, as the goals already treat it.
5. Torque: the FE Arkkio torque of the last pass at its currents, minus the loss torque (as now).

## Changes

- `srmcore.maps.stroke.stroke_values(..., with_l_inc=False)`: with it, `StrokeValues.l_inc` (n_t, q, q) from
  `solve_point(with_l_inc=True)`; own cache key; a point whose L_inc is withheld (not at full load) raises
  `MapFailed`. No map number changes, so `ENGINE_REVISION` stays; update the engine digest pin.
- `srmapp.drive.joint` (new): the joint drive model of step 2 and 3 as a pure function on arrays (no FE), with a
  `JointTrace` (ψ, i per phase on the table grid, modes, valid, beyond).
- `srmapp.drive.coupled`: `PhaseSolve` returns L_inc too; `coupled_on_map` uses `joint` for the re-run; the
  `CoupledStroke` fields stay, plus `flux_residual` (step 4). `fe_solve` scales L_inc as it scales ψ
  (k·s·L_inc + k²·l_end·I for the end winding on the diagonal).
- `examples/coupling_check.py` prints the passes, the change and the flux residual.

## Tests (no FE; analytic motors through the `solve` callable)

- No mutual flux: the joint model gives `fixed_stroke`'s currents for every phase within 0.5 % (single pulse and
  continuous conduction).
- Linear coupled motor (constant mutual inductance): settles in 2 passes; currents match a direct joint
  integration of the exact model within 0.5 %.
- Cross-saturating analytic motor whose frozen-offset re-run fails (the present behaviour, kept as a regression
  case): the joint solve settles and the energy loop equals the model torque within 1 %.
- Mode switching: a phase reaches the limit, chops, turns off, reaches zero; `beyond` when the bus is too low.
- `stroke_values(with_l_inc=True)` on the 8/6 screening test motor (fast test, few angles): L_inc symmetric within
  1 % and its diagonal equal to the map's L_inc at one-phase points.

## Then

Run `examples/coupling_check.py` on the three designs (22cb25162f06, a51649947f0f, d41eff3ddb1a) on the LattePanda,
record in `docs/coupling-results.md`, report `docs/reports/joint-coupled-stroke.md`, then the first magnetic-only
study (ratios 8, 12, 15, 20 A/mm²).
