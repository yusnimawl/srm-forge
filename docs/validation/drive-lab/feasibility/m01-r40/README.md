# M01-r40 · All three grids cross the original startup failure

**At 1,144.1 µs the 50 ns replay has a positive minimum of 452.70 µH.**
The last 550 µs average 7.439 kW converted and the complete 1,375 µs
startup averages 8.285 kW. Both are transient electromagnetic estimates.
The 30 kW settled shaft and device questions remain open.

[Original stop time](critical.json) · [Grid comparison](grid.csv) · [Whole startup](startup.csv) · [Manifest](manifest.json) · [Receipt](receipt.json) · [Guard](../../../../../examples/converter/r40/plan.json)

![Effective current and field torque snapshots](startup.png)

## Current at the historical stop

The 50 ns currents at the [original failure time](../m01/README.md)
were 17.817, 28.119, 59.073 and 0 A, with torque 9.796 N·m. The
[r37 field](../m01-r37/n1144100.json) is a nearby calibration point.
It is not an independent field check on these exact currents.

## Grid comparison from 825 to 1,375 µs

Reconstruct each [r36 prefix](../m01-r36/README.md) separately.
Use actual feedback and the [r39 chord model](../m01-r39/README.md).
At 50 ns all 44 phase ADC codes matched the coarse field run.
Maximum displacement across grids stayed below 0.814 A against 1.27 A.

| Step | Worst delay, ns | Converted W | Peak drift, A | RMS drift, A | Balance, W |
| --- | ---: | ---: | ---: | ---: | ---: |
| [200 ns](result-200.json) | 187.32 | 7,441.31 | 0.0314 | 0.0441 | −0.00536 |
| [100 ns](result-100.json) | 87.32 | 7,435.90 | 0.0522 | 0.0195 | −0.00185 |
| [50 ns](result-50.json) | 37.32 | 7,439.24 | reference | reference | −0.00021 |

The 200 ns grid fails timing. At 100 ns five readings differ from
50 ns by one count. Whole-startup RMS weights each segment by
duration including off-time. Phase peaks cannot substitute for
device-specific limits. Later offsets and settling are untested.

## Next decision

The 1.375 ms startup spans about 2.61 rotor pitches. Quantify
the cost and angular coverage needed for the required four offsets
and two 32-pitch windows before repeating fields. No M02.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/9cad2d271731c25a97693f464e381da1f66d3e3a)
pinned `timeout 60 taskset -c 8-15 python -m examples.converter.r40.run`.
14.28 of 60 s, 15.16 s including startup, 289,124 KiB peak RSS.
152 focused tests, Ruff and engine digest passed.

```bash
python -m examples.converter.r40.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
