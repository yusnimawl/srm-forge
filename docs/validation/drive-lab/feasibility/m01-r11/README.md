# M01-r11 · Fast interpolation works near one current vector

**The fast patch passed 12 of 14 saved checks.** Its median evaluation took
0.131 ms. Two displaced currents failed. Neither wider nonlinear basis passed
all checks. All comparisons reuse opened fields. No model is eligible for an
energized trajectory yet.

[Scores](scores.csv) · [Mixed derivatives](jets.json) · [Manifest](manifest.json) · [Plan](../../../../../examples/converter/r11/plan.json)

## Three approaches

| Method | Non-anchor passes | Median time | Misses |
| --- | ---: | ---: | --- |
| Angular Hermite | 12/14 | 0.131 ms | Offset, high |
| 15 modes | 12/14 | 551 ms | Tick 37.5, high |
| 20 modes | 12/13 | 607 ms | Tick 37.5 |

All three used ticks 34.5, 36.5 and 39.5 at [34.2, 54.1, 66, 0.1] A.
The last added the high-current snapshot and excluded it from scoring.
Nonlinear timings include cold initialization. The interpolation does not
iterate. None includes bridge inversion, telemetry or device accounting.

## What the cheaper model preserves

Differentiate virtual-work torque using each nodal current sensitivity.
These mixed derivatives give angle slopes of phase linkage. Interpolate
coenergy and linkage with cubic Hermite polynomials and the full current
tangent linearly in angle. Differentiate one local quadratic potential.

The offset probe missed at 1.507 mWb·turn despite a 70.22 W torque error.
The high probe missed at 7.173 mWb·turn and 5,898 W. At tick 37.5 the fast
patch gave 45.54 W error against 424.66 and 406.64 W for the wider bases.
Different training sets limit the comparison of pass counts.

## Limits and next action

The quadratic patch has no support at zero here. Its angular tangent slope
can jump at knots. Using a different current center can also create a
discontinuity. Check a zero-centered model against independent fields near
the first switching window before any energized pilot. M02 stays unstarted.

## Reproduction

[Saved-snapshot study](receipt.json) used 32.12 of 240 s and 574,116 KiB peak
RSS. The original command was `timeout 240 taskset -c 8-15 python -m examples.converter.r11.study`.
Rebuild all scores and the fast predictions from public data. The nonlinear
predictions use the private r10 nodal captures. No new field solve ran.

```bash
python -m examples.converter.r11.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

89 focused tests, Ruff and the unchanged engine digest passed.
