# M01-r6 · A local energy fit removes the spike

**Two fresh current-angle pairs and four finer-mesh comparisons passed.**
The corrected patch is limited to one tick and a line between two four-phase currents.
It excludes even a small independent deviation of any phase. Switched replay remains
blocked. The 30 kW shaft, peak and RMS device decisions are open.

[Point errors](points.csv) · [Bounds](bounds.json) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Frozen requests](../../../../../examples/converter/r6/plan.json)

## What changed

[r5](../m01-r5/README.md) exposed a 0.64 J artificial coenergy rise. Use the six r5
fields as calibration, keeping their actual coenergies relative to zero. Interpolate
quintic Hermite current sections at each angle on I1 + f (I2 − I1), then use a
quadratic in angle. Differentiate this one potential for linkage, inductance and torque.

| Tick | f | Band divisions | Predicted / FE torque, N·m | Error × speed, W | Max phase error, mWb·turn |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 35.25 | 0.25 | 1,248 | 9.4116 / 9.4011 | +20.89 | 0.02755 |
| 35.75 | 0.75 | 1,248 | 8.8313 / 8.8526 | −42.28 | 0.01779 |
| 35 | 0 | 2,496 | 9.6936 / 9.6707 | +45.42 | 0.03260 |
| 35.5 | 0 | 2,496 | 9.7462 / 9.7461 | +0.17 | 0.03189 |
| 36 | 0 | 2,496 | 9.7989 / 9.7839 | +29.75 | 0.03202 |
| 35.25 | 0.25 | 2,496 | 9.4116 / 9.4204 | −17.39 | 0.05856 |

## Between samples

The [polynomial bounds](../../../../../examples/converter/r6/model.py) use Bernstein
coefficients of degrees five in f and two in angle. Nonnegative weights sum to one.
On this patch torque stays within 8.485–9.800 N·m and the full minimum exceeds
206 µH, also bounding conducting submatrices. This bounds the model alone.

The basis conversion condition number is 66.4. The bounds use floating point.
Centered differences checked all four linkage gradients, the full tangent and
angular torque inside the segment. Calibration errors reached 116.30 W.
All new comparisons used the frozen 1 mWb·turn, 250 W, 1 µH and 10⁻¹¹ H gates.

## Spatial sensitivity

Scaling mesh lengths by 0.75 and doubling the band increased nodes from 94,231
to 161,436. I1 mean torque from ΔW′/Δθ moved from 9.7462 to 9.7515 N·m.
Simpson integration gave 9.7436 and 9.7398 N·m. The largest paired torque shift
was 0.0404 N·m. These local shifts give no global discretization bound.

At 35.5 the earlier 288.34 N·m estimate became 9.7462 N·m. At tick 36 the
I1 full minimum rose from −60.01 to +290.25 µH. Next test the cost and accuracy
of field-backed coverage beyond this line, especially high current and startup.
No refit of r3, current substitution, switching, retuning or M02 occurred.

## Reproduce

[Registration](https://github.com/yusnimawl/srm-forge/commit/0d5d970d6f9f9abad49ce8417ac8a1d5c2d62693)
preceded all six fields. [One serial worker](receipt.json) used 160.94 of 480 s
and 1,023,688 KiB peak RSS. No retries. Original command
`taskset -c 8-15 python -m examples.converter.r6.run` is spent.

The following checks use saved evidence. 81 focused tests, Ruff and the engine
digest passed locally. These simulations share the same material law and FE workflow.

```bash
python -m examples.converter.r6.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
