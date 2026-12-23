# M01-r5 · The torque spike came from the model

**Both controls passed. All four new comparisons missed.** Six nonlinear static
fields converged. At tick 35.5 the frozen fit gave 288.34 and 286.92 N·m.
The fields gave 9.77 and 8.53 N·m. The defect involves both angular energy
consistency and response to current. Keep switched replay blocked.

[Points and phase errors](points.csv) · [Integrals](intervals.csv) · [Mesh](mesh.json) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Frozen plan](../../../../../examples/converter/r5/plan.json)

![Model and field torques use separate scales. Coenergy errors nearly coincide for the two vectors.](matched.png)

## Same current at each angle

I1 is the archived before_stop vector. I2 is the r4 critical vector.
Each row links to the scaled evidence, including every matrix difference.
Signed errors are model minus FE. Limits remain 1 mWb·turn per phase, 250 W
instantaneous torque equivalent, symmetry within 10⁻¹¹ H and minima above 1 µH.

| Vector and tick | Model − FE W′, J | Model torque, N·m | Arkkio, N·m | Virtual, N·m | Max abs. Δψ, mWb·turn | Full minimum model / FE, µH |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [I1 35 control](I1-35-check.json) | −1.426277 | 9.670 | 9.6350 | 9.6350 | 0.00766 | 293.14 / 292.79 |
| [I1 35.5](I1-35.5-check.json) | −1.105506 | 288.340 | 9.7707 | 9.7708 | 0.83487 | 70.72 / 291.45 |
| [I1 36](I1-36-check.json) | −0.786888 | 8.502 | 9.7435 | 9.7436 | 1.77612 | −60.01 / 290.25 |
| [I2 35](I2-35-check.json) | −1.423063 | 8.774 | 8.4309 | 8.4309 | 1.40214 | 270.90 / 211.19 |
| [I2 35.5](I2-35.5-check.json) | −1.102230 | 286.920 | 8.5311 | 8.5312 | 0.63993 | 241.90 / 210.81 |
| [I2 36 control](I2-36-check.json) | −0.781969 | 8.475 | 8.4751 | 8.4751 | 0.00084 | 210.12 / 210.50 |

## Work across π/624 mechanical radians

| Vector | ΔW′ model / FE, J | Mean model / FE, N·m | Arkkio trap / Simpson, N·m | Virtual trap / Simpson, N·m |
| --- | ---: | ---: | ---: | ---: |
| I1 | 0.688457 / 0.049068 | 136.745 / 9.746 | 9.6892 / 9.7436 | 9.6893 / 9.7436 |
| I2 | 0.683927 / 0.042833 | 135.845 / 8.508 | 8.4530 / 8.5051 | 8.4530 / 8.5051 |

The bias changes by 0.639389 and 0.641094 J. Their 1.705 mJ difference exceeds
the identity residual and observed quadrature discrepancies. A large common
component is plausible. Its precise split from spatial and current errors remains
uncertain. The two torque methods use the same field and moving band.

The 2,496 band triangles change connectivity. Minimum angles are 32.50° at
the endpoints and 51.80° halfway. Half-interval FE means are 9.720/9.773 and
8.497/8.519 N·m. Simpson differs from ΔW′/Δθ by up to 0.00266 N·m, versus
0.0570 for endpoint averaging. Three samples do not bound spatial or angular error.

## Why a common shift is insufficient

The calibrated current segments are disjoint. I1 lies 0.124 A off the tick 35
segment despite projecting inside, and 9.231 A from the tick 36 segment. I2
lies on the latter and 7.680 A beyond the former. See the plan for projections
and phase bounds. r3 integrates along different sparse current paths at each angle.

At I1 tick 36, the predicted ABC minimum was −33.18 µH against +370.75 µH.
The largest entry error was 481.05 µH. An angle-only shift leaves these current
derivatives unchanged. Next test a common current path with field coenergy,
independent off-grid points and mesh refinement before considering wider coverage.

## Controls and units

Study H used the [r4 setup](../m01-r4/README.md) unchanged. Reference currents
equal 1.475 times physical phase currents A/B/C/D. Stack ratio is one. Multiply
reference linkage by 1.475 and inductance by 1.475². Add 1.475² × 16.95567 µH
to each diagonal and the corresponding linear linkage to each phase.

Add ½ × 1.475² × L_end × ‖i‖² to each energy. This contributes 0.144287 J
for I1 and 0.169189 J for I2 at all angles, cancelling in each difference.
Physical |W + W′ − iᵀψ| stayed below 4 × 10⁻¹³ J. Both controls repeated within
1.2 × 10⁻¹³ N·m, 1.4 × 10⁻¹⁷ Wb·turn and 6.4 × 10⁻¹⁷ H. Neither is blind.

## Reproduce

[Registration](https://github.com/yusnimawl/srm-forge/commit/9599eebcd7c8e752f13f3aa1fcfb475508571a10)
preceded all fields. [One worker](receipt.json) used 89.13 of 300 s and 702,588 KiB
peak RSS. [Six attempts](status.json) including two controls, no retries or unused states.
The one-shot command was `taskset -c 8-15 python -m examples.converter.r5.run`.

Run the following from the project environment without new fields. 78 focused tests,
Ruff and the unchanged engine digest passed. No energized simulation ran. The
34.858 kW ideal-limiter estimate remains separate from the unresolved switched shaft
and device decision at 295 V, 18,961.8 rpm and 20 kHz.

```bash
python -m examples.converter.r5.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
