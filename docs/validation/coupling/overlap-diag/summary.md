# Why the coupled stroke stops after one pass with overlap (study F designs), 2026-12-18

Runner diagnostic, no code change. main fb64ff3 (srmapp 0.25.0, srmcore 0.8.0). Designs: study F's two best single-pulse designs, 8/6, 355 V bus, 170 A device peak, ratio 12 (base 10 343 r/min, top 15 912 r/min): `15aa172262e9-s0` (seed 3) and `2d891b7895c9-s2` (seed 2). Setup files as exported from the study page for the overlap check (`runs/coupling/overlap-top/`, 2026-12-17; they carry no `j_limit`, so the evaluation uses the 40 A/mm² screen and picks the same winding as study F).

Method: as on 2026-12-15 for 22cb (`docs/validation/coupling/diag-*.json`). A wrapper captures the exact arguments of `joint_stroke` in pass 1 of a real `coupled_stroke(..., max_passes=1)` call (continuous conduction allowed, ask share 1.0 at both points, as the overlap check) and replays its periodic search for six variants of the corrections (w, G, M). All from the study cache (`cache-bike-studies`): the stroke cache held 168 files before and after, so no FE solve ran. 79 to 138 s a point, one `systemd-run --user --scope` (MemoryHigh 20G, MemoryMax 24G, MemorySwapMax 4G). The as-built replay matches the library trace at all four points, and each `.npz` alone rebuilds the same trace (below).

## Inputs

| Design | Point | r/min | Asked shaft N·m | Winding (turns, paths, A) | Table current limit A | theta_on / theta_off, deg mech (pitch 60) | Bus V | R mOhm |
|---|---|---|---|---|---|---|---|---|
| 15aa172262e9-s0 | base | 10 343 | 27.70 | 53, 2, 117.0 | 98.7 | 23.33 / 51.00 | 355 | 160.35 |
| 15aa172262e9-s0 | top | 15 912 | 18.00 | 53, 2, 117.0 | 87.7 | 18.67 / 49.33 | 355 | 160.35 |
| 2d891b7895c9-s2 | base | 10 343 | 27.70 | 22, 1, 117.6 | 102.9 | 23.00 / 50.33 | 355 | 75.37 |
| 2d891b7895c9-s2 | top | 15 912 | 18.00 | 22, 1, 117.6 | 88.2 | 20.00 / 50.33 | 355 | 75.37 |

## How pass 1 fails (as built)

`PERIODIC_TOL` x peak flux is 1.7e-7 Wb-turns at every point; `MAX_PERIODS` 50. Periods: library count (the replay's count plus the final recorded period).

| Design | Point | Converged | Residual / tol | Periods | Beyond | Single pulse | Fails on | First beyond: step (angle), phase, rule, value |
|---|---|---|---|---|---|---|---|---|
| 15aa | base | yes | 5.2e-9 / 1.7e-7 | 18 | yes | no | beyond, not a single pulse | step 0 (0°), A, rule b: own 0.206 vs table top 0.170 Wb-turns |
| 15aa | top | **no** | 1.3e-5 / 1.7e-7 | 51 | yes | no | convergence (and beyond) | step 79 (26.3°), D, rule a: limit mode needs -406 V against -355 V |
| 2d89 | base | **no** | 2.8e-2 / 1.7e-7 | 51 | yes | yes | convergence | step 9 (3.0°), A, rule b: own 0.177 vs 0.170 |
| 2d89 | top | **no** | 5.9e-5 / 1.7e-7 | 51 | yes | no | convergence (and beyond) | step 0 (0°), A, rule b: own 0.297 vs 0.168 |

Beyond rules (`joint._Model.step`): (a) a phase in limit mode that would need less than -V to hold the limit; (b) a phase in voltage mode outside its pulse whose own flux is above its table row's top flux.

Over the final period (180 steps), steps per phase A, B, C, D and the worst value:

| Design | Point | Rule b steps | Worst own / top | Rule a steps | Worst -v_need / V |
|---|---|---|---|---|---|
| 15aa | base | 28, 0, 31, 26 | 1.65, -, 1.66, 1.46 | 1, 2, 0, 3 | 5.0, 22.9, -, 9.7 |
| 15aa | top | 20, 0, 35, 61 | 1.74, -, 1.63, 1.92 | 4, 2, 0, 4 | 8.9, 2.2, -, 4.0 |
| 2d89 | base | 11, 44, 21, 4 | 1.26, 2.10, 1.27, 1.02 | 1, 4, 2, 2 | 11.7, 5.4, 7.4, 2.8 |
| 2d89 | top | 14, 29, 36, 0 | 1.76, 1.22, 1.19, - | 4, 0, 0, 3 | 1.8, -, -, 5.7 |

## Variants

Cell: valid / converged; "sp" = valid only through the single-pulse escape (beyond, but every phase a single pulse).

| Design | Point | as built | G=0, M=0 (w kept) | G=0 (w, M kept) | M=0 (w, G kept) | w=1 (G, M rebuilt) | map only (w=1, G=0, M=0) | max abs G / peak flux | w min |
|---|---|---|---|---|---|---|---|---|---|
| 15aa | base | invalid / conv | valid (sp) / conv | invalid / not conv | valid (sp) / conv | valid (sp) / conv | valid / conv | 0.364 | 0.133 |
| 15aa | top | invalid / not conv | valid (sp) / conv | invalid / not conv | invalid / conv | invalid / not conv | valid / conv | 0.296 | 0.220 |
| 2d89 | base | invalid / not conv | valid (sp) / conv | valid (sp) / conv | valid (sp) / conv | valid (sp) / conv | valid / conv | 0.324 | 0.168 |
| 2d89 | top | invalid / not conv | invalid / conv | invalid / not conv | invalid / not conv | invalid / not conv | valid / conv | 0.386 | 0.240 |

Own current max equals the table limit at every point and variant (98.7, 87.7, 102.9, 88.2 A).

## What it shows

- Three of four points fail on convergence: after 50 periods the periodic residual is 6e-5 to 3e-2 Wb-turns against a tolerance of 1.7e-7. Only 15aa at base converges (17 periods), and it fails on beyond without a single pulse.
- Beyond is mostly rule b: phases switched off (voltage mode outside the pulse) whose own flux stays above the table's top flux, by up to 1.3 to 2.1 x. The own flux is (psi - G - M(i - I)) / w, and w falls to 0.13 to 0.24 (the FE self incremental inductance is 13 to 24 % of the map's at some angles), so a small flux difference becomes a large own-flux excess. Rule a trips on few steps (0 to 4 per phase), but each one asks 2 to 23 x the bus voltage: a jump in total flux within one step. Inferred, not tested: such a jump comes from M when another phase changes mode.
- The map alone (w = 1, G = 0, M = 0) is valid at all four points, never beyond. Every other variant fails at 2d89 top. With G and M removed (w kept), three points become valid, but only through the single-pulse escape. M = 0 alone fixes both base points; G = 0 alone fixes only 2d89 base. At top speed, no single correction removed is enough.
- Unlike 22cb (2026-12-15: |G| 1.23 to 1.33 x the peak flux, G the main cause), |G| here is only 0.30 to 0.39 x the peak flux. The failures come from M and from the low w.

## Files

- `15aa172262e9-s0.srm-setup.json`, `2d891b7895c9-s2.srm-setup.json`: the setups used.
- `<design>-<point>.npz` (four): the pass-1 inputs of `joint_stroke`. Keys: `angles` (60,) rad, the stroke angles; `current` (60, 4) A, the drive model's phase currents; `psi` (60, 4) Wb-turns, the all-phase FE flux; `l_inc` (60, 4, 4) H; the tables `t_theta` (181,) rad, `t_current` (121,) A, `t_psi` (181, 121) Wb-turns, `t_torque` (181, 121) N·m; `theta_on`, `theta_off` (rad on phase A's table), `current_limit` (A, = `t_current[-1]`), `rpm`, `bus_voltage` (V), `resistance` (Ohm); and `design`, `point`, `ask_share`, `asked_nm`, `turns`, `paths`, `winding_current_a`.

Rebuild pass 1 from a file alone (no FE, no map); this gives the same valid, converged, beyond and periods as the live run at all four points:

```python
z = np.load("15aa172262e9-s0-top.npz")
t = srmapp.drive.envelope._Tables(z["t_theta"], z["t_current"], z["t_psi"], z["t_torque"])
tr = srmapp.drive.joint.joint_stroke(t, z["angles"], z["psi"], z["current"], z["l_inc"], rpm=float(z["rpm"]),
        bus_voltage=float(z["bus_voltage"]), resistance=float(z["resistance"]),
        theta_on=float(z["theta_on"]), theta_off=float(z["theta_off"]))
```

The runner's scripts (not committed) are in `runs/coupling/overlap-diag/` on the LattePanda: `diag_joint.py` (the 2026-12-15 script plus the `.npz` save), `check_npz.py` (the rebuild and the split of the beyond rules), with the per-variant JSON and logs.
