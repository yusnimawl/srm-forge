# M01-r39 · Following each current chord reduces the largest test errors

**Both models passed 75 of 75 comparisons.** Use the straight current
chords for the next guarded replay. The worst torque error times speed
fell from 189.42 to 103.30 W on the same fields. This is a local
interpolation result. Long-window operation remains unresolved.

[Both predictions and scores](checks.csv) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Registration](../../../../../examples/converter/r39/plan.json)

![Independent checks of the chord model](checks.png)

## Why this choice

The [r37 placements](../m01-r37/README.md) include gate edges.
A smooth current center can round a sharp corner in the trajectory.
Allow separate slopes on each side of a knot. Match the fixed-current
energy, linkage, incremental response and torque at the knot.

| Moving center | Worst linkage error in mWb·turn | Worst torque error × speed in W |
| --- | ---: | ---: |
| Cubic spline | 0.04112 | 189.43 |
| Straight segment | 0.02204 | 103.30 |
| Limit | 1.00 | 250 |

At each midpoint perturb the largest current by 0.45 A, or 0.02 A
in intervals under 0.003 rad. Alternate the sign. Register both
predictions before any solve. Use the same nonlinear reference
for both. These tests leave the 1.27 A trajectory guard in place.

## Bounds and next step

The matrix spline minimum is at least 403.47 µH. Along the current
chords the torque polynomial remains between −1.836 and 10.031 N·m.
These bounds apply to the fitted model. Next test actual closed-loop
currents through 1,375 µs on all three grids. M02 remains excluded.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/6e6e2ae0a024100543bef12b7410a11d348bb8b7)
pinned `taskset -c 8-15 python -m examples.converter.r39.run`.
[282.71 of 420 s](status.json), 285.28 s including startup,
[624,612 KiB peak RSS](receipt.json). Same [r26](../m01-r26/README.md) solver.

147 focused tests, Ruff and engine digest passed. Rebuild without FE.

```bash
python -m examples.converter.r39.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
