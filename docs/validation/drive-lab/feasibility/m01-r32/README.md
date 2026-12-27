# M01-r32 · All 74 displaced midpoint fields pass

**Worst phase linkage error 0.04368 mWb·turn. Worst torque error
times speed 106.24 W.** Both are within the frozen limits. This
supports a guarded time-step replay across the [r31](../m01-r31/README.md)
intervals. No settled shaft or device verdict follows.

[All errors and bounds](checks.csv) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Predictions](../../../../../examples/converter/r32/plan.json)

![Independent current and torque checks on logarithmic scales](checks.png)

## What the fields test

At each new midpoint angle average the two endpoint current vectors,
then perturb the largest phase by alternating signs. Use 0.45 A,
or 0.02 A for intervals under 0.003 rad. Solve the independent
current-driven nonlinear field from zero. The mesh remains shared.

| Check | Worst result | Limit |
| --- | ---: | ---: |
| Linkage at 370 µs | 0.04368 mWb·turn | ≤1 |
| Torque error × speed at 629.0415 µs | 106.24 W | ≤250 |
| Full spline minimum bound | 474.70 µH | >1 |
| Fixed-current torque derivative error | 6.12e−8 N·m | ≤1e−5 |
| Coenergy gradient error | 3.77e−12 Wb·turn | ≤1e−7 |
| Linkage Jacobian error | 6.70e−14 H | ≤1e−7 |

## What the bounds cover

At fixed current differentiate the quadratic coenergy with respect
to angle. Then substitute the line between neighboring currents.
The resulting polynomial lies within its Bernstein coefficient
range. The combined model range is −0.728 to 10.280 N·m.

This excludes a larger model spike on the straight chords only.
It cannot bound the real trajectory, field error between checks or
the settled mean. Next check time grids, effective PWM edges and
ADC codes. Recheck occupied extremes before acceptance. No M02.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/f2adfb9a594098661af22c3ac5be791fd2addc33)
pinned `taskset -c 8-15 python -m examples.converter.r32.run`.
[277.07 of 420 s](status.json), 279.48 s including startup,
[625,424 KiB peak RSS](receipt.json). Cumulative charge 2,437.34 of 9,000 s.

134 focused tests, Ruff and engine digest passed. Rebuild without FE.
Original fields used the optional [r26](../m01-r26/README.md) environment.

```bash
python -m examples.converter.r32.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
