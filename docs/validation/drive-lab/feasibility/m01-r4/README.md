# M01-r4 · Four static passes. Energized replay remains blocked.

**4 passes, 0 misses, 0 unresolved, 0 unopened.** The frozen model predicted four
reserved current vectors at existing angles within the registered limits.
All references used the calibration FE workflow. This tests interpolation in current
at these specific states. A separate model check exposes a large error between angles.

[CSV](results.csv) · [Manifest](manifest.json) · [Attempt ledger](ledger.json) · [Run status](status.json) · [Angular fixture](angular.json) · [Frozen predictions](../m01-r3/predictions.json)

![Four static errors above and the separate fixed-current torque spike and loss of positive inductance below](comparison.png)

## Static comparisons in dispatch order

Differences are prediction minus FE. The largest absolute phase linkage error must
stay within 1 mWb·turn. Absolute torque error times 18,961.8 × π/30 rad/s must stay
within 250 W (about 0.125902 N·m). The watt values express instantaneous errors.
They give no estimate of mean shaft power.

| State and signed errors | Tick | Conducting | Max abs. Δψ, mWb·turn | Model, N·m | FE, N·m | ΔT, N·m | ΔTω, W |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| [turn_on](turn_on-check.json) | 42 | BCD | 0.001830 | 0.333255 | 0.320562 | +0.012694 | +25.205 |
| [overlap](overlap-check.json) | 35 | ABCD | 0.006166 | 9.598242 | 9.580528 | +0.017714 | +35.175 |
| [extinction](extinction-check.json) | 131 | ABCD | 0.000157 | −8.517932 | −8.526276 | +0.008344 | +16.568 |
| [critical](critical-check.json) | 36 | ABC | 0.000839 | 8.475016 | 8.475053 | −0.000037 | −0.073 |

## Incremental inductance

Each full and conducting minimum had to exceed 1 µH. The maximum symmetry residual
was 2.492 × 10⁻¹⁵ H against 10⁻¹¹ H. The largest absolute entry difference is
descriptive only. All four phases contribute to linkage errors, including zero-current
phases. Phase D at critical carried 0 A with 9.893 mWb·turn induced linkage.

| Raw FE | Model full / conducting, µH | FE full / conducting, µH | Max abs. ΔL, µH |
| --- | ---: | ---: | ---: |
| [turn_on](turn_on.json) | 552.13 / 552.58 | 553.65 / 554.10 | 4.76 |
| [overlap](overlap.json) | 286.79 / 286.79 | 286.64 / 286.64 | 14.24 |
| [extinction](extinction.json) | 313.69 / 313.69 | 313.70 / 313.70 | 3.55 |
| [critical](critical.json) | 210.12 / 303.44 | 210.50 / 304.41 | 5.02 |

## Separate blocker at fixed current

The archived before_stop vector holds A/B/C/D near 30.544284/51.399822/65.175296/0 A.
Only tick 35 has a matching archived field here. Both frozen_neighbor and critical
at tick 36 use different currents. The three rows below come solely from the unchanged
[r3 equations](../../../../../examples/converter/r3/model.py). No extra FE reference was requested.

| Tick | Coenergy, J | Model torque, N·m | Full minimum, µH | ABC minimum, µH |
| ---: | ---: | ---: | ---: | ---: |
| 35 | 4.542876 | 9.670 | 293.14 | 373.50 |
| 35.5 | 4.888115 | 288.340 | 70.72 | 100.49 |
| 36 | 5.231333 | 8.502 | −60.01 | −33.18 |

Coenergy rises 0.688457 J over π/624 rad, implying a 136.745 N·m interval mean
between endpoints below 10 N·m. The endpoint polynomial and centered coenergy
difference agree at 288.340 N·m. This spike is a model artifact. Linkage differences
confirm both negative minima at tick 36 with a maximum Jacobian discrepancy of 2.11 × 10⁻¹³ H or less.

## Proposed investigation for owner review

First check where the adjacent fits at ticks 35 and 36 share current support.
Within that overlap, compare coenergy differences against integrated torque and
check positive incremental inductance at the same current. Distinguish inconsistent
energy references from extrapolation before changing the fit. The cause remains open.

## Scope and provenance

Study H `7a2c586a1c28c54a` retained the [r2 setup](../../../../../examples/converter/r2/run.py),
geometry, winding, signs and materials. Each solve used one mechanical tick on the
1,248-division mesh (208 per pitch), with the full nonlinear incremental matrix.
The 0.25 A phases conduct. The 295 V and 20 kHz settings are metadata only.

[Pre-solve commit](https://github.com/yusnimawl/srm-forge/commit/3cbc1f3946b71d65fc3ff63dc3ba3a63cc5908a6)
pinned the [plan](../../../../../examples/converter/r4/plan.json) on reviewed r3
`126ad75dea196bf245d16f93e5d96000df175f8e`. Prediction file SHA-256
`454ee922524e5754a01d918f699a97a06cab56c75f303ecced06f5be343cbf44`.
The [derivative and all-off checks](../m01-r3/README.md) remain model checks.

## Execution and verification

One worker used 60.737 of 300 s including startup. All four reservations led to
converged solves, without retries. Each comparison was saved before the next dispatch.
The one-time command was `taskset -c 8-15 python -m examples.converter.r4.run`.
Authorization is closed. The four opened states cannot be used as blind tests again.

Run these checks in the project environment. The report script verifies the saved
fields against the original predictions and rebuilds the CSV and plot without FE.
All 53 focused tests, Ruff and the unchanged engine digest passed locally.

```bash
python -m examples.converter.blind_report
python -m pytest -q -m "not slow" tests/app/test_m01_blind_r4.py tests/app/test_m01_saved_r3.py tests/app/test_m01_static_r2.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

## Owner hold

M01 remains open. The [34.858 kW result](../high-speed-phase/README.md) used an ideal
limiter. Switched power, device current limits, SiC selection, boost, continuous duty
and hardware performance remain unverified. No refit, energized replay, frequency
study, M02, merge or deployment took place.
