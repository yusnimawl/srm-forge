# M01-r8 · The loaded stroke does not cover startup

**Reject both sparse fits.** All 52 omitted linkage predictions stayed within
1 mWb·turn for both methods, yet 24 cubic and 31 quintic torque predictions
exceeded 250 W instantaneous equivalent. Neither recovered a single off-path
control. No switched power or device decision follows.

[All 118 comparisons](coverage.csv) · [Ideal baseline](reference.json) · [Manifest](manifest.json) · [Method](../../../../../examples/converter/r8/audit.py)

## Can the saved fields fill gaps?

Each fit omits one loaded state in turn. Periodic splines interpolate the current
vector u, linkage p, torque T and symmetric tangent H in mechanical radians.
With displacement d = i − u, the trial coenergy is F + pᵀd + dᵀHd/2.
Choose F′ = T + pᵀu′ to preserve torque along the fitted path.

| Degree | Passes on omitted states | Max Δψ, mWb·turn | Max absolute torque error × speed, W | Full-path residual, W |
| --- | ---: | ---: | ---: | ---: |
| 3 | 28/52 | 0.721 | 1,222.36 | −23.33 |
| 5 | 21/52 | 0.622 | 1,015.09 | −22.94 |

Integrating F′ over a pitch must give zero for single-valued periodic coenergy.
Six-point Gauss quadrature integrates these polynomial products on each interval.
Each complete fit exceeds the 5 W closure screen. No offsets were applied.
A full-path residual here measures reconstruction consistency only.

## Separate startup probes

The seven r1/r4 regressions are 99–135 A away from the loaded spline in four-current
Euclidean distance. Both fits missed all seven. The largest phase error exceeded
98 mWb·turn. These extrapolations diagnose missing support. A rotor angle shared
with a torque sample cannot establish coverage of a new current vector.

## Ideal-limiter audit

The six private case hashes and 11 published phase-audit output hashes agree with
[r1](../m01/manifest.json). Adjusted shaft estimates are 34,858.21 W from torque
and 34,873.51 / 34,873.08 W from 360 / 720 interval flux work. Actual terminal
flux preserves the 15.31 W spread, within 50 W. This applies only to ideal limiting.

The field estimate uses 35,172.00 W converted work less 313.79 W for regional
iron, upper cutting adjustment and drag. The field already represents converted
power, so winding heat stays upstream. Next measure how much field computation
a local nonlinear update can save before choosing a wider model.

## Replay

Run in the project environment. Without OUT the audit reconstructs the public
coverage CSV only. Set OUT to the original high-speed phase archive root to
verify the six hashed inputs and recompute the ideal baseline. The [audit](receipt.json)
used 1.26 of 30 seconds and 84,296 KiB peak RSS. No new solver or bridge run.

```bash
python -m examples.converter.r8.audit
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

84 focused tests, Ruff and the unchanged engine digest passed locally.
