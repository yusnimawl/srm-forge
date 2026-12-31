# M01-r2 · The low-current fit stopped static validation

**Model coverage missed. Blind validation remains unresolved.** The correction removed
the uncommanded current at zero excitation and passed all three local regressions.
It could not represent the lower turn-on calibration point. Stop here for owner review.
No energized replay, M02, frequency comparison, hardware work, merge or deployment ran.

[Graph](checks.png) · [Errors by phase](checks.csv) · [Calibration](calibration.csv) · [Full matrices and results](result.json) · [Manifest](manifest.json) · [Original failure](../m01/README.md)

![Zero-current check, three local regressions and the failed turn-on fit](checks.png)

## What blocked the model

At 12.115385° mechanical and [0, 0.6, 6, 11] A, the field's smallest incremental
eigenvalue was **+553.44 µH**. The correction separately requires a positive scale
D = iᵀ(ψ − Li). The lower point gave **−0.230318 mJ**. The upper point at
[0, 1, 9, 17] A gave +0.762925 mJ. Both field matrices were positive definite.

Decimal arithmetic on the saved lower sample gives iᵀψ = 0.1207983352 J and
iᵀLi = 0.1210286535 J. D is about −0.191% of the first term. This rules out
rounding in the subtraction as the explanation. The local law assumes decreasing
incremental response along this direction. Field discretization and material response
remain possible contributors to the small difference. D is a fit parameter.

[Registration](registration.json) fixed eight calibration vectors and four blind vectors
before the first solve. The fit raised `nonpositive saturation energy` while preparing
turn-on. A complete prediction set could not be frozen. All four blind FE states
remain unseen. No changes to the law or limits followed the failure.

## Original fault at zero current

The [1,040-row table audit](zero-r1.csv) separates single-phase linkage, offset, angular
speed voltage and the blocked residual in A/B/C/D order. The single-phase zero row is
identically zero. Peak absolute offsets at zero were 13.55, 10.47, 15.91 and
8.70 mWb·turn. An offset from the loaded stroke changed as the rotor moved.

At 10.142 µs, phase D's zero-current linkage slope became −310.65 V. The all-off
path with assumed drops gives −297 V. The residual −297 − dψ(θ,0)/dt became
+13.65 V, driving spurious return current. The first command was at 75 µs.
The first effective gate turned on at 75.6 µs.

| Saved r1 step | First D current | Maximum D before command | Link at peak | Returned before command |
| --- | ---: | ---: | ---: | ---: |
| 100 ns | 10.30 µs | 180.151 mA at 20.20 µs | −180.151 mA | 0.27162 mJ |
| 50 ns | 10.20 µs | 182.072 mA at 20.25 µs | −182.072 mA | 0.27420 mJ |

The public r1 trace sampled 176.940 mA at 20 µs. Both full traces show higher peaks.
The corrected all-off test advanced 527.376 µs at each resolution from zero initial field.
Peak |ψ|, |torque|, |current| and returned energy were zero against limits of 10⁻¹² Wb·turn,
10⁻¹⁰ N·m, 10⁻⁹ A and 10⁻¹⁰ J. The minimum incremental eigenvalue was +409.67 µH.

## Boundary and solver evidence

At 1,144.10 µs in the 50 ns trace, hold angle and phases A/C/D fixed.
Moving B across 56.138418 A by ±1 µA changes its diagonal slope from
417.47 to 400.93 µH. The full minimum crosses from +6.28 to −2.43 µH.
The conducting A/B/C minimum changes from +48.95 to +39.14 µH.

[Reconstructed matrices and pivots](r1-diagnosis.json) cover both traces. At that sample
the A/B/C elimination pivots with resistance were +655.53, +87.32 and +431.60 µH.
D uses an identity constraint. At the last saved 50 ns state the full minimum was
−23.16 µH and the A/B/C minimum was +17.32 µH. The rejected Newton iterate was never logged.

The interpolation jump explains the full-matrix sign change at the sampled state.
The exact rejected pivot remains unknown. At the separate r1 frozen neighbor, the
full local/FE minima were −35.24/+204.23 µH and the A/B/C minima were +3.29/+289.19 µH.
The neighbor holds the last currents at a different angle.

## One correction, tested locally

The [model](../../../../../examples/converter/r2/model.py) constructs a scalar coenergy
around a field sample with current a, incremental matrix L and linkage ψ. Set
v = ψ − La, D = aᵀv and s = iᵀv / D. The base is W = ½ iᵀLi + D F(s).
F(s) = s² − |s|³/3 through |s| = 1, then |s| − 1/3. Its slope saturates smoothly.

At the center, the gradient and Hessian reproduce ψ and L. At zero the gradient vanishes.
For D > 0 the extra Hessian is positive semidefinite. The signed mutual terms remain.
For angular derivatives, multiply W by exp(k(i) sin(6Δθ)/6). At a, k equals torque
divided by W. A second same-angle sample sets the slope of k versus squared projected current.

The all-off test blends 52 periodic loaded models with smooth angular weights. Each
static probe uses the nearer center of its registered pair throughout differentiation.
These local fits do not establish smooth transitions between centers or accurate
torque at unseen angles. A direct substitution into the energized solver would be premature.

The original 52 loaded anchors reproduced linkage within 1.4 × 10⁻¹⁷ Wb·turn by construction.
The minimum loaded eigenvalue was 184.37 µH against a 1 µH floor. Over those anchors and
three regressions, finite differences agreed within 2.44 × 10⁻¹¹ Wb·turn for the gradient,
5.45 × 10⁻¹⁰ H for its Jacobian and 1.27 × 10⁻⁹ N·m for torque. Reciprocity error was below 10⁻¹⁴ H.

## Three earlier failures

| Earlier state | r1 → r2 max error, mWb·turn | r2 torque error, N·m | Absolute error × speed, W | r2 / FE full minimum, µH |
| --- | ---: | ---: | ---: | ---: |
| Near peak | 34.610 → 0.00242 | −0.01360 | 27.00 | 317.12 / 314.63 |
| Before stop | 12.275 → 0.06523 | +0.05677 | 112.72 | 309.72 / 292.79 |
| Frozen neighbor | 18.475 → 0.00439 | +0.01826 | 36.27 | 217.92 / 204.23 |

All three meet 1.00 mWb·turn and 250 W (0.12590 N·m) locally. The worst phase
was A before the stop. Near peak, B carried zero current while its linkage was
5.67984 mWb·turn versus 5.67986 from FE. These instantaneous errors do not
measure a change in mean shaft power.

The fit excluded the three earlier field answers. Calibration used nearby currents
at the same angles. The runner computed those three predictions before the exception.
The [reporter](../../../../../examples/converter/static_report.py) reconstructed that
prefix from saved inputs with the identical law. Their close agreement is local evidence only.

## Scope and reproducibility

Study H `7a2c586a1c28c54a` kept the r1 geometry, winding, materials and control settings.
295 V, 18,961.8 rpm and 20 kHz identify the reference. Only the rotor speed enters
the static torque conversion. The previous 34.858 kW remains ideal-limiter screening.
Switched power, device stress, SiC suitability, 10 s boost and continuous duty remain open.

[Commit a5520e8](https://github.com/yusnimawl/srm-forge/commit/a5520e8df6692dc65f6e66b035de0cb2f5ae7902)
pinned the [code and environment](identity.json), [limits](../../../../../examples/converter/r2/plan.json)
and states before FE. [Eight attempts](ledger.json) used 105.49 of 900 field seconds,
including worker startup. Total process time was 111.11 s wall, peak process RSS 615,756 KiB.
The worker ran serially on CPUs 8–15. No retries or additional states ran.

The original CLI exited with status 1. It left the private in-progress record unresolved.
The published result records the fit miss separately from the missing blind comparison.
The public test reconstructs the stop, matrices, independent arithmetic and the three
predictions without private files. Run from the checkout with the project environment.

```bash
python -m pytest -q tests/app/test_m01_static_r2.py
python tools/engine_digest.py
```

32 focused tests passed, including r1 fixture and guard checks, the phase audit,
layer rules and engine revision. Ruff passed. No engine code changed.
The saved-data report command uses the original private run directory.
The field entry point remains blocked by the review hold.

```bash
python -m examples.converter.static_report --root runs/m01-r2 --dest docs/validation/drive-lab/feasibility/m01-r2
```

## Proposed owner decision

Keep M01 open. Consider one **saved-data-only** revision using a low-current coenergy
expansion that permits either sign of D and tests positive incremental response directly.
Check all eight calibration states, zero, open phases and the three regressions before
considering any blind FE request. This should take minutes with no new field solves.

The main risk is a discontinuity between local regions. Preserve the four unseen
states and existing tolerances. Alternatively, retain the archived ideal screening
and suspend model development. No further work is authorized.
