# Coupled stroke check: results

> **20 December review.** Five study H stacks cleared the 355 V magnetic
> ranking threshold. None of those five had a 30 kW shaft estimate at both
> saved strokes. The [recalculation](reviews/2026-12-20-recovery-review.md)
> also checks the six older voltage traces and the December winding mismatch.
> The [fixed-winding replay](validation/coupling/polarity-iron-loss/summary.md)
> checks both alternating strokes against the cached field data.

Run 2026-12-14 (rerun at 22:14 WIB after PR #67, merge 9580863) on the LattePanda with `examples/coupling_check.py` (srmapp 0.22.0, srmcore 0.8.0, `screening`), own cache `cache-coupling`, `--workers 8`, one design at a time in a `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G). JSON: `docs/validation/coupling/coupling-<design>.json`.

Setups:
- a51649947f0f and d41eff3ddb1a: the check study 7843623a finalists (`bike_search export`, jacket setups; the check runs no heat model, so the cooling does not matter). Requirements of that study: 30 kW peak for 10 s, base 6630 r/min, top 19 890 r/min, 170 A device peak.
- 22cb25162f06: the 2026-12-08 ratio-15 winner (`runs/bike-full/setups/r15-jacket-winner.srm-setup.json`, matched to the design by geometry).

## Results after PR #68 (joint coupled stroke, 2026-12-15)

Rerun 2026-12-15 09:19 to 09:32 WIB on the LattePanda with PR #68's head 49991ca (srmapp 0.23.0; merged as 433cdc0), from a worktree, same setups, cache and memory scope as below. All three runs exited 0 (302, 211 and 254 s). Summary on the LattePanda: `runs/coupling/pr68/summary.md`, with each design's JSON and log.

Every point gives the same coupled torque, ripple and per-phase RMS current as the PR #67 rerun below, to the printed digits: 1 pass, last change NaN, unsettled. The flux residual (`CoupledStroke.flux_residual`, the all-phase FE flux minus the drive model's flux, over the peak flux) is 102 to 162 %:

| Design | Base: change / flux residual | Top: change / flux residual |
|---|---|---|
| 22cb25162f06 | +3.57 % / 133 % | +62.14 % / 162 % |
| a51649947f0f | +11.44 % / 102 % | +28.30 % / 122 % |
| d41eff3ddb1a | +11.97 % / 114 % | +36.95 % / 141 % |

Each coupled solve took 66 to 86 s (with L_inc), against about 2 s before, so new solves ran. Cause of the single pass (read from `srmapp.drive.coupled.coupled_on_map`): `last_change` is NaN only when `joint_stroke` returns `valid` false, which ends the loop at pass 1 with the currents unchanged. So the result is still the first all-phase solve at the drive model's currents, and the joint method is not verified on the real designs (it settled in 2 passes on the 8/6 test motor). Which part of `valid` fails (`converged`, or `beyond` without a single pulse) is under diagnosis (`runs/coupling/diag-joint/` on the LattePanda).

### Which check fails (22cb, 2026-12-15, 10:59 to 11:10 WIB)

A replay of pass 1 (`runs/coupling/diag-joint/` on the LattePanda; it matches the library's own run at 23 and 42 periods) gives:

- The periodic search converges (residual at most 3e-8 against a tolerance of about 4e-7). The stroke is invalid because it goes beyond the table while it is not single-pulse (continuous conduction).
- Beyond first trips at step 0 on phase A, outside its pulse: own flux 0.757 against the table top 0.430 Wb-turns at base speed (limit 155.7 A), 0.440 against 0.408 at top speed (124.1 A).
- The all-phase difference G is 1.23 (base) and 1.33 (top) times the peak flux; the self-inductance scale w falls to 0.19 at base and 0.79 at top.

| Variant | Base | Top |
|---|---|---|
| As built | invalid | invalid |
| G = 0, M = 0 | invalid | valid |
| G = 0 only | invalid | valid |
| M = 0 only | invalid | invalid |
| w = 1 (G, M rebuilt) | not converged (8.4e-2) | not converged (4.9e-4) |
| Map only | valid | valid |

`coupling_diag.py` repeats the 2026-12-14 numbers: phase A alone puts 1 to 7 % of its peak flux into the other phases, but the all-phase solve at the drive currents moves each phase's flux by 66 to 149 % of the peak, and would need 2.6 to 12.9 kV against the 300 V bus.

Reading: the joint model fails on its input, not its own algebra. G, taken from one all-phase solve at the uncoupled currents, is larger than the peak flux, so the own flux it implies leaves the table. At base speed the low w blocks it as well. The fix under design starts from the map-only stroke, brings G and M in by steps and solves the FE again at the currents the model reaches. Next on the LattePanda: the same check on a516 and d41e, then a phase-pair FE check (A alone, A+B, A+C, A+D, B+D, all four) to see whether the large G is one neighbour phase using A's poles as its return path.

### Other two designs and the phase-pair check (2026-12-15, 12:55 to 13:25 WIB)

On a516 and d41e the joint pass 1 does not even converge (residual 0.002 to 0.09 of the peak flux after 50 periods); only the map-only variant is valid at every point. max |G| / peak is 0.94 to 1.11, w min 0.19 to 0.86, and beyond first trips on phase A at steps 0 to 4.

A pair check on 22cb (base, top) and a516 (base) solved 8 stroke angles in FE with only some phases carrying their uncoupled stroke current:

| Phase A's flux (Wb-turns) at 0 deg | A alone | A+B | A+C | A+D | all four |
|---|---|---|---|---|---|
| 22cb base (A 19.4 A, others 155.7, 105.4, 31.0 A) | 0.301 | 0.215 | 0.244 | 0.245 | 0.029 |
| 22cb top | 0.325 | 0.291 | 0.282 | 0.227 | 0.028 |
| a516 base | 0.267 | 0.258 | 0.252 | 0.255 | 0.057 |

With B and D on and A off, A carries at most 3 % of its peak flux, so no neighbour uses A's poles as a return path. One neighbour beside A lowers A's flux by up to 12 to 38 % of its peak (D most); all four together lower it by 63 to 88 %, far more than the pairs add up to, and most where A's current is low and its neighbours' high. This fits cross-saturation of the iron around A, but a solve artefact is not yet ruled out. Next on the LattePanda: the iron flux density and pole and yoke fluxes (A alone against all four), the same point on the full and reference meshes, and the symmetry of the all-phase L_inc.

### The collapse is cross-saturation (2026-12-15, 17:55 to 18:10 WIB)

At 22cb base, 0 deg (phase A aligned), stroke currents [19.4, 155.7, 105.4, 31.0] A, `solve_point` (ngsolve) with A alone and with all four on (`runs/coupling/diag-collapse/` on the LattePanda):

| Region | A alone: mean B, mu_r at p99 | All four: mean B, mu_r at p99 |
|---|---|---|
| A's pole | 1.48 T, 111 | 0.22 T, 19 109 |
| Yoke between B's pole and A's pole | 1.10 T, 180 | 1.62 T, 12 |
| B's pole next to A | 0.06 T | 1.64 T, 9 (H 161 kA/m) |
| Rotor pole under A | 1.50 T, 104 | 0.10 T |

Phase B, deep in saturation, closes its flux through the yoke beside A's poles; A's 19 A then drives little flux (A's pole flux 2.50 to 0.27 mWb). The result does not move with the mesh: phase A's flux with all four on is 0.0290 Wb-turns at screening, full and reference (14x the elements; A alone 0.3014 to 0.3018); a516 gives 0.0573 to 0.0574 (alone 0.267). The all-phase L_inc is symmetric to round-off (largest |L_jk - L_kj| / max |L| 2e-14 to 8e-14 at 0, 30 and 43.88 deg); the incremental mutual A-D is -1.52 mH against A's 2.34 mH (65 %; a516 59 %).

Conclusion: the large all-phase difference G is physical cross-saturation, not a solve fault. It is largest in continuous-conduction strokes, where all four phases carry large current at once. The joint model linearises at the uncoupled drive currents, a state the motor may not reach, so the coupled numbers of the three bike designs are not usable yet. Next on the LattePanda: the overlap of the current strokes, the best single-pulse torque, and whether the coupling settles on a single-pulse stroke.

### Phase overlap and single pulse (2026-12-15, 18:19 to 18:58 WIB)

The three designs at base speed (required peak torque) and top speed (required peak power), six runs of 339 to 434 s each (`runs/coupling/diag-overlap/` on the LattePanda). "Asked" is the EM torque the coupling check asks for, 1.12 x the required shaft torque.

Overlap of the uncoupled stroke: every point is continuous conduction, with flux at turn-on 0.15 to 0.52 Wb-turns. Every phase carries more than 10 % of the current limit for the whole period (all four phases on 22cb and a516, all three on d41e), except a516 at base speed, where only three are on for 29 % of the period.

Best single-pulse torque (it matches the envelope's `torque_single_pulse` at all six points):

| Design | Base speed: single pulse / asked | Top speed: single pulse / asked |
|---|---|---|
| 22cb | 20.0 / 45.5 N·m (44 %) | 2.3 / 15.8 N·m (14 %) |
| a516 | 23.2 / 45.5 N·m (51 %) | 2.7 / 15.8 N·m (17 %) |
| d41e | 15.7 / 45.5 N·m (34 %) | 1.6 / 16.0 N·m (10 %) |

Coupled passes on the best single pulse:

| Design | Point | Passes | Settles | Coupled vs uncoupled torque |
|---|---|---|---|---|
| a516 | base | 3 | yes | -4.9 % |
| d41e | base | 3 | yes | -2.6 % |
| 22cb | top | 2 | yes | -2.2 % |
| d41e | top | 2 | yes | -3.1 % |
| a516 | top | 3 | yes | +46 % (2.7 to 3.9 N·m) |
| 22cb | base | 1 | no: pass 1 not converged, flux residual 0.39 | - |

On the five that settle, every pass is valid and within the current limit; the final current change is under 0.5 % and the flux residual under 0.3 %. The 22cb base single pulse still has two phases above 10 % of the limit for 82 % of the period.

Conclusion: less overlap avoids the breakdown (the coupling is -2 to -5 % and the joint model settles), but single pulses reach only 34 to 51 % of the asked torque at base speed and 10 to 17 % at top speed. These designs meet the requirement only in continuous conduction with full phase overlap, where cross-saturation is strong and the joint model (linearised at the uncoupled currents) is not usable. Owner choice pending: accept less torque, search for designs that meet the torque with little overlap, or build cross-saturation into the continuous-conduction model.

Owner decision, 2026-12-15 20:49 WIB: search for designs that meet the torque with little overlap. Magnetic-only studies take `goals.single_pulse` (srmapp 0.24.0), which makes the winding scan, the envelope and the uncoupled goal strokes single pulses, and the lines report the phase overlap (`phases_on_base`, `phases_on_top`). Plan and checks: `docs/superpowers/plans/2026-12-15-single-pulse-search.md`.

## Results (rerun after PR #67)

The script now lowers the asked torque in 1 % steps, down to 70 % of the required torque, until a stroke exists; "ask %" is the share it reached. Required (need) is the required shaft torque at that point: 43.21 N·m at base speed (30 kW at 6630 r/min) and 14.40 N·m at top speed (30 kW at 19 890 r/min). Torques in N·m: asked = need x ask %; uncoupled = the map's torque at the stroke angles, phases summed; coupled = with every phase excited at once. Ripple is peak-to-peak over mean, uncoupled / coupled. Irms is the phase RMS current, uncoupled / coupled.

| Design (winding) | Point | r/min | Need | Ask % | Asked | Uncoupled | Coupled | Change % | Passes | Settled | Ripple u / c | Irms u / c A | Per-phase Irms A | Asym % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| a51649947f0f (101 turns, 2 paths, 158.3 A) | base | 6630 | 43.21 | 94 | 40.62 | 40.64 | 45.28 | +11.44 | 1 | no | 0.259 / 0.496 | 88.2 / 88.2 | A-D 88.21 each | 43.23 |
| | top | 19 890 | 14.40 | 98 | 14.14 | 14.15 | 18.15 | +28.30 | 1 | no | 0.864 / 0.748 | 78.0 / 78.0 | A-D 77.95 each | 36.05 |
| d41eff3ddb1a (111 turns, 2 paths, 157.8 A) | base | 6630 | 43.21 | 94 | 40.65 | 40.66 | 45.53 | +11.97 | 1 | no | 0.788 / 1.280 | 98.8 / 98.8 | A 98.77, B 98.80, C 98.80 | 49.16 |
| | top | 19 890 | 14.40 | 99 | 14.27 | 14.28 | 19.56 | +36.95 | 1 | no | 2.276 / 2.089 | 105.5 / 105.5 | A 105.48, B 105.48, C 105.51 | 46.13 |
| 22cb25162f06 (60 turns, 1 path, 155.7 A) | base | 6630 | 43.21 | 94 | 40.67 | 40.69 | 42.14 | +3.57 | 1 | no | 0.321 / 1.111 | 90.2 / 90.2 | A-D 90.25 each | 66.75 |
| | top | 19 890 | 14.40 | 98 | 14.12 | 14.12 | 22.89 | +62.14 | 1 | no | 0.983 / 1.309 | 88.5 / 88.5 | A-D 88.51 each | 68.12 |

Times (s): a51649947f0f evaluate 53, total 181; d41eff3ddb1a evaluate 104, total 241; 22cb25162f06 evaluate 146, total 292 (the maps were in the cache from the first run). Each coupled solve took about 2 s.

**No change is under 2 %**: the coupled torque is 3.6 % to 62 % above the uncoupled torque, larger at top speed (28 to 62 %) than at base speed (3.6 to 12 %). Every point printed one pass with a change of 0.00 % and the flag UNSETTLED, and the coupled phase RMS currents equal the uncoupled ones; how the script reaches that flag after one pass was not checked here. The mutual-flux asymmetry is 36 to 68 % of phase A's peak flux. No stroke exists at 100 % of the required torque for any design at either point (ask 94 % at base speed, 98 to 99 % at top speed).

### Diagnostic: uncoupled FE (22cb25162f06, 2026-12-14)

Rerun of the winner with `--uncoupled-fe` (same setup, `cache-coupling`, `--workers 8`, same scope limits; 263 s, evaluate 143 s): phase A is solved alone in FE at the stroke currents and summed over the phases, so map minus uncoupled FE is the map's interpolation error and coupled minus uncoupled FE is what the all-phase solve adds. JSON: `docs/validation/coupling/coupling-22cb25162f06-ufe.json`.

| Point | Drive | Uncoupled (map) | Uncoupled FE | First pass | Coupled | Map vs FE % | Coupled vs uncoupled FE % | Asym % |
|---|---|---|---|---|---|---|---|---|
| base 6630 r/min | 40.67 | 40.69 | 40.41 | 42.14 | 42.14 | +0.7 | +4.3 | 66.75 |
| top 19 890 r/min | 14.12 | 14.12 | 13.29 | 22.89 | 22.89 | +6.2 | +72.2 | 68.12 |

Torques in N·m. The map reads 0.7 % (base) and 6.2 % (top) above phase A alone in FE, so interpolation explains little of the gap; the all-phase FE solve at the same currents gives 4.3 % (base) and 72 % (top) more than phase A alone summed. First pass equals coupled (one pass, unsettled: the re-run of phase A's voltage equation with the mutual flux found no stroke), so the coupled column is the all-phase FE torque at the drive model's own currents. The 8/6 test motor gave 1.3 to 2.8 % and 5.7 to 7.5 % asymmetry; these 4 to 72 % and 67 to 68 % are far outside that and are not checked further here.

### Diagnostic: why the re-run finds no stroke (22cb25162f06, 2026-12-14)

`examples/coupling_diag.py` (on main since PR #68) read the two cached solves of each point back: all phases at the drive model's currents, and phase A alone. JSON: `docs/validation/coupling/diag-22cb25162f06-top.json` and `-base.json` (with the arrays). Fluxes are over phase A's peak flux; voltages are the largest omega dpsi/dtheta + R i over the stroke angles.

| Point | Map vs FE alone, flux | A alone into B, C, D | Mutual, largest per phase | Arkkio / loop, all phases (N·m) | Arkkio / loop, A alone summed (N·m) | Voltage needed, all phases | Voltage needed, A alone | Bus |
|---|---|---|---|---|---|---|---|---|
| base | 0.9 % | 4.6, 2.0, 7.9 % | 67 to 130 % | 47.01 / 46.78 | 45.29 / 45.21 | 2.6 to 4.3 kV | 395 V | 300 V |
| top | 2.0 % | 3.3, 1.4, 5.8 % | 79 to 149 % | 24.59 / 24.46 | 14.98 / 14.96 | 5.6 to 12.9 kV | 637 V | 300 V |

(EM torques, the loss torque not taken off.) Findings:

- The FE solves are consistent: the Arkkio torque equals the energy balance (sum over the phases of the loop of i dpsi over one pole pitch, divided by the pitch) within 0.5 % (all phases) and 0.2 % (alone), and the map's flux equals phase A alone in FE within 2 %.
- The plain mutual flux (phase A alone, linked into the others) is 1.4 to 7.9 %. The mutual flux with every phase on is 67 to 149 %: it is cross-saturation, not linear mutual flux. With all four phases carrying current (continuous conduction, the lowest phase current is about 29 A at top speed), phases at low current are driven to negative flux at positive current (phase C down to -0.14 Wb-turns at 30 A, own-map flux +0.33).
- The all-phase fluxes change between stroke angles by up to 0.03 Wb-turns a table step, against 0.0008 (top) and 0.0025 (base) that the 300 V bus can move: holding the drive model's currents needs 2.6 to 12.9 kV. So these currents cannot exist with the phases coupled, and the "coupled" torques of the earlier tables (all-phase FE at the drive model's currents) are not operating points. Every phase's re-run fails on the current limit at the cap (G(0) > 0, `beyond` at the cap), as expected with such offsets.
- Builder's reading, not checked: in this winding the four poles of one half carry one polarity (`topology.radial._coil_sides`, ++++----), so every phase's return flux crosses the stator yoke at the two group boundaries in the same direction; with all phases on, that yoke saturates and the flux reroutes through the poles of the low-current phases. The 8/6 test motor ran with less overlap.

Next (builder): a coupled answer needs the phase voltage equations solved together on an all-phase flux model, not the single-phase re-run with an offset; the polarity pattern is a candidate design variable.

The first run (before PR #67, every point "no stroke reaches the torque") is kept in `runs/coupling/first-run/` on the LattePanda.

### Single-pulse search: probe and first study (2026-12-15)

Owner decision 2026-12-15: search low-overlap designs. The search rule is pull request #69 (srmapp 0.24.0): with `goals.single_pulse` every stroke the search chooses is a single pulse, and the coupled check stays the gate. Two runs on the LattePanda, records in `runs/coupling/single-pulse-probe/` and `runs/single-pulse-smoke/` there (not committed).

Probe on cached maps (main, nothing solved): 35 ratio-15 design lines from the levers, boost check and smoke studies (97 more had no map in the study cache). Each line was restacked and its windings scanned in density mode with the 170 A device peak, the ripple limit and `j_limit` 2.0e7, keeping the best single-pulse worst ratio (the lower of torque at base over the required peak torque and power at top over the required peak power).

| Result | Value |
|---|---|
| Lines that reach 1.0 / the 1.232 stack target | 0 / 0 |
| Worst ratio over the 35 lines | 0.38 to 0.96, median 0.70 |
| Limiting side | power at top on 23 lines, torque at base on 12 |
| Best | 5b341c3af754, 8/6, aluminium coils, base at half top speed, 8.94 kg, 136 mm, 0.961 |
| Best copper, base at one third of top speed | a51649947f0f, 8/6, 15.05 kg, 152 mm, 0.939 |
| Longer stack (8 best cross-sections, up to the length limit) | -0.06 to +0.06 |

On 22 of the 35 lines the winding with the best single pulse gives the same ratio when continuous conduction is allowed: at 20 A/mm² RMS the cap itself limits torque there, not only the single pulse.

First single-pulse study (branch of #69, cdb63e9, magnetic only, `single_pulse` on, ratio 15, seed 0, 8 candidates, spec settings: copper, base at one third of top speed): 23 min, no errors. 6 designs evaluated, each solved to its length limit without reaching the stack target, so the sweep added no stacks. 0 of 6 feasible; best worst ratio 0.79 (6/4, 25.7 kg); binding "no stroke at base speed" on 4 and bending on 2. No single-pulse stroke reached the required torque at base, so no goal values or coupled strokes exist.

Reading: the rule works mechanically, but random candidates under the spec settings stay far below 1.0, and the best probe designs use aluminium coils and base at half top speed. Whether a single-pulse design can meet the bike requirement is open; the next study is the owner's choice (HANDOFF section 6.1).

### Single-pulse studies A to C (2026-12-16)

Owner, 2026-12-16: aluminium coils, base speed 9 000 to 13 000 r/min is fine, then a study with no length limit. All three: srmapp 0.24.0, magnetic only, `single_pulse` on, `j_limit` 2.0e7 (20 A/mm² RMS), 170 A device peak, ratio 15 (top speed 19 890 r/min), aluminium coils, 12 evaluated designs each. The worst ratio is the lower of torque at base over the required peak torque and power at top over the required peak power; a design needs 1.12 (`RATED_ALLOWANCE`) before the coupled check.

| Study | Setting | Feasible | Best worst ratio | Best design | Binding |
|---|---|---|---|---|---|
| A (241c91f1) | base share 0.5 (9 945 r/min), length limit 0.18 m | 0 of 12 | 1.046 | a9cd9bab73f6, 8/6, 12.64 kg, 152 mm stack | no stroke at base on 7, bending on 5 |
| B | base share 0.65 (12 929 r/min), length limit 0.18 m | 0 of 12 | 1.081 | a9cd9bab73f6; 1f2952929212 at 1.027 | |
| C | base share 0.65, no length limit (stack up to 1.2 x OD) | 0 of 12 | 1.054 | 530b5a1d172c, 190 mm stack, 218 mm total, bending margin 1.17 | 9 of 12 fail bending at the final stack |

In C every stack went to 1.2 x OD (129 to 238 mm; 7 of 12 over 180 mm in total), and the 3 designs that pass bending reach only 0.56 to 0.84. So the 180 mm length limit was not what held A and B back; bending is. Pull request #70 (srmapp 0.25.0) now stops the stack solve and the sweep at the bending limit (`docs/reports/bending-stack-top.md`).

### Single-pulse study D (2026-12-16, 16:18 to 18:50 WIB)

Same settings as B (aluminium, base share 0.65, ratio 15, 180 mm length limit, srmapp 0.24.0, before the bending cut), seeds 1, 2 and 3 with 60 candidates each (180 candidates, 44 stacks evaluated). Summaries in `runs/single-pulse-al/D-seedN-summary.md` on the runner (not committed).

| | Seed 1 (de46923b) | Seed 2 | Seed 3 |
|---|---|---|---|
| Stacks evaluated | 12 | 16 | 16 |
| Reach 1.0 / 1.12 | 1 / 0 | 6 / 0 | 7 / 0 |
| Best worst ratio | 1.022 (580acfcd9dcf, 8/6, 18.7 kg) | 1.083 (79efb9466da0-s4, 8/6, 13.3 kg) | 1.102 (02c569ecdd6e-s3) |
| Final stack fails bending | 4 | 4 | 2 |

Best overall: 02c569ecdd6e-s3, 8/6, 15.9 kg, 140 mm stack, 168 mm total, bending margin 1.80. Torque at base 1.30 to 1.41 on all five stacks (above 1.232 from 115 mm); power at top 1.06 to 1.10 on all five, with no stroke at top speed for the goal check. 79efb9466da0 behaves the same (torque at base 1.16 to 1.41 over 104 to 150 mm, power at top 1.05 to 1.08). None got goal values, so no coupled numbers exist.

Reading: at ratio 15 the single-pulse 8/6 designs are limited by power at top speed (19 890 r/min), not by torque, length or bending; a longer stack does not move it. Next: the same study at ratio 12 (study E, srmapp 0.25.0). Other levers for top-speed power are the bus voltage and the pulse width; they are owner calls.

### Single-pulse study E (2026-12-16, 19:16 to 21:49 WIB)

Same settings as D but ratio 12 (top speed 15 912 r/min, base 10 343 r/min) and srmapp 0.25.0 (stack solve and sweep stop at the bending limit): aluminium, base share 0.65, 180 mm length limit, j_limit 2.0e7, 170 A, seeds 1, 2 and 3 with 60 candidates each (180 candidates, 44 stacks evaluated). Studies 1e3540aa (seed 1), 53cc382a (seed 2), f867b220 (seed 3). Summaries in `runs/single-pulse-al/E-seedN-summary.md` on the runner (not committed).

| | Seed 1 | Seed 2 | Seed 3 |
|---|---|---|---|
| Stacks evaluated | 12 | 16 | 16 |
| Reach 1.0 / 1.12 | 1 / 0 | 5 / 0 | 8 / 0 |
| Best design | c4523d032817-s0, 8/6, 18.7 kg | 27b6c1e1425d-s4, 8/6, 13.3 kg, 150 mm | 41a4f4bf4f88-s1, 8/6, 14.4 kg |
| Torque ratio at base | 1.085 | 1.261 | 1.289 |
| Power ratio at top | 1.068 | 1.087 | 1.085 |
| Binds | power at top | power at top | power at top |
| Final stack fails bending | 0 | 0 | 0 |

None feasible and none got goal values (every goal point had no stroke at base or at top), so no coupled numbers exist. The bending cut works: no final stack fails bending, and no candidate was rejected for bending in seeds 2 and 3. In seed 3 power at top fell as the stack grew (1.085 at 126 mm, 1.067 at 152 mm).

Reading: D and E together put a ceiling of about 1.09 to 1.10 on power at top for single-pulse aluminium 8/6 designs, at ratio 15 and 12 and at every stack length. Lowering the top speed by 20 % did not raise it, so top speed, length and bending are not the limit. The runner's reading (not checked by a run) is that the single pulse cannot build current fast enough at top speed on the 300 V bus. Next levers, all owner calls: a check study at the 355 V boost voltage, allowing some phase overlap (the coupling numbers then become unreliable again), or a higher RMS cap once slot oil cooling is modelled.

### Single-pulse study F (2026-12-16, 21:51 to about 22:20 WIB)

Owner decision 2026-12-16 ("Check at 355 V"): study E repeated with the bus voltage at 355 V instead of 300 V. Nothing else changed: the runner read each stored spec back against E's, and only the name and `bus_voltage_v` differ (max bus 420 V and the boost entry unchanged, so the ripple limit and winding currents are the same as in E). The maps were cached from E, so the three seeds took about 30 min together (64 stacks). Summaries in `runs/single-pulse-al/F-seedN-summary.md` on the runner (not committed).

| Seed | E best (300 V): torque at base / power at top | F best (355 V): torque at base / power at top | Change in power at top | Binds |
|---|---|---|---|---|
| 1 | 1.085 / 1.068 | 1.343 / 1.083 | +0.015 | power at top |
| 2 | 1.261 / 1.087 | 1.427 / 1.097 | +0.011 | power at top |
| 3 | 1.289 / 1.085 | 1.370 / 1.109 | +0.024 | power at top |

None feasible and none got goal values, so no coupled numbers exist. Best overall: seed 3, 15aa172262e9-s0, 8/6, 8.4 kg, 148 mm stack, 53 turns on 2 paths, 117 A, worst ratio 1.109. In seed 3, 29 of 32 stacks reach 1.0 and 27 stop on "no stroke at top". Every final stack passes bending. At 355 V the best designs of seeds 1 and 2 use one path with about 20 turns (seed 1 needed 2 paths at 300 V).

Reading: an 18 % higher bus voltage moves power at top by only 0.01 to 0.02, so the bus voltage is not the limit. D, E and F have tried the length limit, the top speed and the bus voltage; none lifts power at top past about 1.11. The levers left are the shared current caps (170 A device peak with its ripple limit, j_limit 2.0e7 A/m²); not yet tested by a run. Proposed next (owner call): a diagnostic study with both caps lifted (250 A, 30 A/mm²) to see whether they bind, before new cap values are chosen.

### Single-pulse study G (2026-12-16 22:37 to 2026-12-17 about 01:45 WIB)

Owner decision 2026-12-16 ("Run test"): study F repeated with both current caps lifted, device peak 170 A to 250 A and `j_limit` 2.0e7 to 3.0e7 A/m². A diagnostic only, to see whether the caps bind; these are not new design values. 128 stacks over the three seeds. Summaries in `runs/single-pulse-al/G-seedN-summary.md` on the runner (not committed).

| Seed | F best: torque at base / power at top | G best: torque at base / power at top | Change in power at top |
|---|---|---|---|
| 1 | 0cc8c54ebece, 8/6: 1.343 / 1.083 | 24afb3d07056-s4, 6/4, 24.6 kg: 1.899 / 1.128 | +0.045 |
| 2 | 2d891b7895c9-s2, 8/6: 1.427 / 1.097 | 2d891b7895c9-s4, 8/6, 14.0 kg: 1.640 / 1.096 | -0.001 |
| 3 | 15aa172262e9-s0, 8/6: 1.370 / 1.109 | e1cd59cf1913-s0, 12/8, 15.7 kg: 1.198 / 1.121 | +0.012 |

Power at top binds on every best design. On the same designs at stack 0, F's leaders do not gain with more current: 15aa172262e9 falls from 1.109 to 1.070, and 0cc8c54ebece from 1.083 to 1.077 although its winding current rises from 115 A to 181 A. The rises come from designs that were weak in F (12/8 e1cd59cf1913: 0.736 to 1.121).

Two of 128 stacks reach 1.12 before coupling, and both fail after it: 24afb3d07056-s4 (6/4) has coupled power at top 1.142, but its coupling at base did not settle (-0.119); e1cd59cf1913-s0 (12/8) loses 14.8 % at base to coupling, so its coupled torque at base is 1.040.

Neither cap is reached on the best designs: the winding current is 61 to 80 % of 250 A (held by the ripple limit) and the RMS current density 18 to 44 % of 30 A/mm².

Reading: D to G rule out the length limit, the top speed, the bus voltage and the current caps. The ceiling near 1.10 to 1.11 on power at top belongs to the single pulse: at top speed the pulse is too short for the voltage to build more flux (the runner's reading, not tested by a separate run). The next lever is phase overlap at the top-speed point only, which needs a code change (a per-point single-pulse choice in the stack goals) and a coupling check that settles with overlapping phases (the joint stroke, HANDOFF 6.1b). Coupling also takes 12 to 15 % at base from the designs that come close, so a passing design needs that headroom.

### Overlap check on study F's two best designs (2026-12-17, 09:18 to about 09:37 WIB)

Owner decision 2026-12-17 ("Run both"): HANDOFF 6.1 step 1, no code. Study F's setup files for 15aa172262e9-s0 (seed 3) and 2d891b7895c9-s2 (seed 2) were exported from the web app and run through `examples/coupling_check.py`, which evaluates the case with continuous conduction allowed (phase overlap) and runs the coupled stroke at base speed (peak torque) and top speed (peak power). Summaries and JSON in `runs/coupling/overlap-top/` on the runner (not committed).

| Design | Winding | Uncoupled with overlap: torque at base / power at top | F single pulse: power at top | Coupled power at top / required | Coupling change at base / top | Phases on, base / top |
|---|---|---|---|---|---|---|
| 15aa172262e9-s0 (8/6) | 53 turns, 2 paths, 117.0 A | 1.375 / 1.375 | 1.109 | 0.799, not settled | -20.6 % / -20.1 % | 2.40 / 2.47 |
| 2d891b7895c9-s2 (8/6) | 22 turns, 1 path, 117.6 A | 1.450 / 1.450 | 1.097 | 0.779, not settled | -24.9 % / -22.3 % | 2.53 / 2.60 |

- Without coupling, overlap lifts power at top well past 1.12 (1.375 and 1.450). The winding is the one study F chose for each design, so the comparison isolates the effect of overlap.
- With coupling, no point settles on either design. Each point stops after one all-phase FE pass: the joint run's change is not a number (NaN) and the flux residual is 57 to 67 %. That pass alone takes 20 to 25 % of the torque, so the coupled power at top is 0.78 to 0.80 of the requirement.
- Overlap puts 2.4 to 2.6 phases on at once, against about 1 on a single pulse. That is what lifts the uncoupled power, and it is also where the iron cross-saturates (the 2026-12-15 finding).
- The exported setup files carry no `j_limit`, so this check used the default 40 A/mm² RMS screen instead of the study's 20 A/mm². The chosen winding is the same as in F.

Reading: by HANDOFF 6.1 step 1, overlap at top speed cannot go on until the coupled stroke settles with overlapping phases (the joint stroke, HANDOFF 6.1b). The NaN change on pass 1 is worth a look first: it may be a failure of the joint solve itself rather than a large but finite coupling.

### Study H: alternating poles with overlap, stack check and full accuracy (2026-12-18 to 2026-12-19)

Owner decisions 2026-12-18 ("Merge and run study") and 2026-12-19 ("Stack check, then full accuracy"). srmapp 0.27.0 (PRs #71 to #73): study F's spec with alternating coil polarity, single pulse off and 12 coupled passes, seeds 1 to 3 in one study, 14 h 50 min on the LattePanda. Records: `docs/validation/coupling/study-h/summary.md`, `stack-check/summary.md`, `full-accuracy/summary.md`.

- Study H (screening): 53 of 128 stacks feasible at the study's margin of 1.05; 43 of them, in 13 cross-sections, reach 1.12 at both points with coupling counted. The best reach 1.31 to 1.68 at the weaker point. This is the first study with designs above 1.12 after coupling.
- Stack check (1af17833ae68, 6/4, five stacks 58.2 to 80.6 mm): all ten points settle at full strength. The coupling loss at top falls steadily with the stack (14.3, 10.7, 7.9, 6.8, 3.0 %); at base it falls overall with one step back at 75 mm (21.0, 15.1, 8.5, 11.3, 2.7 %). A winding change does not explain it: at 75 and 80.6 mm the ampere-turns and firing angles are equal. The plain all-phase FE costs about 5 % at every stack; the stack dependence comes from the coupled re-run (the runner's reading, not tested). s1 at 16 passes equals s1 at 12.
- Full accuracy (the three lightest feasible stacks and the best one): only 33c2faff1cb9-s4 (8/6, 17.2 kg, 151.9 mm) passes 1.12 at both points, 1.731 at base and 1.895 at top (screening 1.684 / 1.695; its ripple-limited current rises from 130 to 145 A on the full map). The three lightest (8.1 to 8.5 kg) reach 1.057 to 1.105 at base; two were already under 1.12 on screening, because the study gates at 1.05.
- The setup export dropped the study's `j_limit` (cases chose their winding at 40 A/mm²); fixed in PR #74 (srmapp 0.27.1).

- Full accuracy, second batch (2026-12-19, 09:09 to 11:18 WIB; `docs/validation/coupling/full-accuracy-2/summary.md`): the four lightest stacks that clear 1.12 on screening (8/6 9.04 and 10.04 kg, 6/4 10.59 and 10.63 kg) all settle at full strength and all pass 1.12 at both points on the full map (base 1.163 to 1.334, top 1.376 to 1.608). The lightest, 33c2faff1cb9-s0, has the smallest base margin (1.163). 455f815f7702-s2 loses 23.0 % of base torque to coupling and still passes.

Next: a heat rating of these four (started 2026-12-19, results to follow); full accuracy on lighter stacks. A study that should gate at 1.12 has to set `margin` explicitly.
