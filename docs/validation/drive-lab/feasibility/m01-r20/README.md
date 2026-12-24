# M01-r20 · Coupled interpolation passes locally but misses the required range

**All 12 new nonlinear checks passed.** At the last two forecast angles,
however, the currents needed to match the estimated linkage lie outside
the 2 A local radius. Keep the trajectory paused at 180.6 µs. Recenter
the later fields and check new points before switching through this interval.

[Checks](checks.csv) · [Demand](demand.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Predictions](../../../../../examples/converter/r20/plan.json)

![Distance of the estimated operating currents from the local center](demand.png)

## Why the local correction works

Use six [r15](../m01-r15/README.md) and five [r19](../m01-r19/README.md)
coupled fields. At angle θ let u be the interpolated reference currents,
d = i − u, W the reference coenergy, p the linkage and H its current
Jacobian. Evaluate W + pᵀd + dᵀHd/2 and take all derivatives consistently.

For angular Hermite interpolation along this path, W′ includes pᵀu′ and
p′ includes Hu′. Subtract the moving-center terms when differentiating
at fixed current. Keep the same FE energy reference. Exact zero is available
separately. No interpolation between zero and the local neighborhood is allowed.

## What the comparisons support

Ten displaced midpoint checks and two extinction probes passed. Worst
linkage error was 0.00478 mWb·turn or less and worst torque error equivalent
was 124.92 W. At the two extinction probes B error was under 0.00034 mWb·turn.
Cubic matrix control points bound the full minimum above 541.75 µH.

The fresh currents were 0.50–1.37 A from the center. These comparisons do
not certify all directions at 2 A. They check interpolation inside this
one region. There is no new measured or simulated extinction time.

## Does the estimated demand fit?

Hold the r19 endpoint copper drop fixed as before. At each anchor calculate
the C and D linkage residual and solve the local tangent system for the
required current displacement. No field model is evaluated outside its
domain. At 216 and 225 µs the displacements reach 2.98 and 8.03 A.

Next test fresh coupled fields around the shifted centers and measure
remaining budget against full trajectory coverage. Settled power, device
peak and RMS, losses, pack and thermal limits remain unresolved. M02 excluded.

## Reproduce

[Registration](https://github.com/yusnimawl/srm-forge/commit/4c087074c71a0811459446e2175ff4b85c4b2b47)
preceded `taskset -c 8-15 python -m examples.converter.r20.run`.
[117.07 of 270 s](status.json), 119.31 s including startup, [708,396 KiB peak RSS](receipt.json).
106 focused tests, Ruff and engine digest passed. Public replay uses saved fields.

```bash
python -m examples.converter.r20.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
