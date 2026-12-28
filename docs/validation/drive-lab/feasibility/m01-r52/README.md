# M01-r52 · Symbolic reuse helps, but saves only 3.8%

[36 static solves](benchmark.csv) preserved every archived Newton
count, flux, tangent, energy and torque check. Reusing pattern data
alone saved 3.8%. Fusing lower-triangle assembly as well saved 12.2%.
Both fall short of the 20% target before campaign overhead.

| Six placement and validation pairs | Total s | Setup s | Tangent s | Residual s |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 39.93 | 6.07 | 23.42 | 8.26 |
| Reused pattern | 38.42 | 4.62 | 23.38 | 8.25 |
| Reused and fused | 35.05 | 4.70 | 19.93 | 8.25 |

## Where reuse works

The baseline already retains symbolic analysis within Newton.
Six hits came from the second system at the same placement. Require
identical connectivity, free indices and node count. Moving band
changes can invalidate the pattern. Always refactor numerical entries.

## Profile

Baseline symbolic analysis took 1.60 s within setup. Numeric
factorization and backsolve took 12.73 and 5.94 s within tangent.
The residual calculation still costs 8.25 s. Times are single-worker
totals, excluding mesh startup. [Receipt](receipt.json) · [Manifest](manifest.json)

## Next controlled comparison

[Register 12 pairs](../../../../../examples/converter/r52/controls.json)
with the same tight tolerances. Six are additional blocks. Alternate
baseline and combined order, keeping all independent solves. Cap the
comparison at 48 static attempts and 600 s, with no trajectory.

Fuse the residual scatter and evaluate the same B-H spline coefficients
and tail. Test knots, small signal and extrapolation law against the
library. The r51 harness now accepts both registered sets. Its original
[benchmark commit](https://github.com/yusnimawl/srm-forge/commit/27c390d0050e8bbc414812caece3cdb31f63991f) remains pinned in the receipt.

## Verify

The r51 batch used 130.42 s including setup, 1,326,052 KiB peak RSS.
Total case charge 38,324.99 s. Five prior checks and the new material
comparison passed. Run static controls only under the guarded permit.

```bash
python -m pytest -q tests/app/test_m01_residual_r52.py
taskset -c 8-15 python -m examples.converter.r52.profile
```
