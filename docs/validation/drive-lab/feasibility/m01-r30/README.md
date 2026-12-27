# M01-r30 · A coarse grid misses the first PWM timing limit

**D re-energizes 108.10 ns late with a 200 ns step.** Keep this
grid as a failed timing check. Both finer grids meet 100 ns here.
At 50 ns the worst edge delay is 41.90 ns. This covers 225–275 µs
of startup at zero carrier offset. The settled M01 verdict remains open.

[Comparison](partial.csv) · [Registration](../../../../../examples/converter/r30/plan.json) · [Manifest](manifest.json) · [Receipt](receipt.json)

![D freewheel timing against the 100 ns limit](timing.png)

## What changed

Resume the corresponding [r23](../m01-r23/README.md) endpoint with
its reconstructed C gate state. Require all [nine field checks](../m01-r29/README.md).
The 175 µs controller sample drives this interval. All three grids
request 86.9188% on D at 225 µs for application at 275 µs.

| Step | D freewheel, µs | Peak drift, A | RMS drift, A | Balance, W |
| --- | --- | ---: | ---: | ---: |
| [200 ns](result-200.json) | 247.400–253.600 | 0.00092 | 0.00522 | 0.02798 |
| [100 ns](result-100.json) | 247.400–253.500 | 0.00092 | 0.01036 | 0.01656 |
| [50 ns](result-50.json) | 247.350–253.500 | reference | reference | 0.00211 |

Maximum phase drift is relative to 50 ns over this interval.
Use the triangular carrier crossing with the original duty plus
200 ns fall and 600 ns rise delays. Expected freewheel interval
247.308104–253.491896 µs. The lower switch stays on throughout.

## Work at 50 ns

0.762486 J entered from the link and 0.110093 J returned. Device
drops took 0.006455 J. Terminal work was 0.645938 J. Resistive heat
was 0.009675 J and magnetic energy fell by 0.164479 J. Converted
work was 0.800742 J. These transient values cannot rate shaft power.

The largest deviation from the calibration center was 0.60588 A
or less at 228.35 µs. Next place direct fields beyond 275 µs with
50 ns gate timing and feedback. Check magnetic error at actual
excursions and across later commutations. No M02.

## Verification

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/ab37cc94a8335b6a74516d10fe0a3a8efabc95d5)
pinned `timeout 60 taskset -c 8-15 python -m examples.converter.r30.run`.
2.81 of 60 s, 3.63 s including startup and 205,716 KiB peak RSS.
130 focused tests, Ruff and engine digest passed. Rebuild without a run.

```bash
python -m examples.converter.r30.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
