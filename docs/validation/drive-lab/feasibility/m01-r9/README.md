# M01-r9 · Multiple angular snapshots restore local torque

**The 30-mode model passes the four distinct local regressions outside its basis.**
It retains the nonlinear magnetic equations and reciprocal four-phase coupling.
The ten-mode alternative fails all four. Neither is ready for switched replay.
The checks use previously opened fields. They provide no new independent validation.

[Comparison CSV](projection.csv) · [Nodal capture receipt](receipt.json) · [Manifest](manifest.json) · [Plan](../../../../../examples/converter/r9/README.md)

![Errors at four distinct regression states on logarithmic axes](projection.png)

## How the model works

Each snapshot contributes the vector potential and four current sensitivities.
Orthogonalize those vectors and minimize the original nonlinear FE energy minus
coil work within their span. Retain every integration point. The moving band
accounts for rotation. Its virtual-work derivative gives torque.

The ten-mode span uses only the two midpoint fields. The 30-mode span also
uses both currents at both endpoints. Both give zero torque, flux and coenergy
at zero current at tick 35.5. A full-pitch off-state check remains open.

## Separate recovery from prediction

All six [r5](../m01-r5/README.md) fields repeated within control limits.
The critical alias duplicates I2 at tick 36. Count it once as an anchor for
30 modes. The table below excludes anchors. Torque differences use 18,961.8 rpm
only for conversion to an instantaneous equivalent. These are static regressions.

| State | 10-mode error, W | 30-mode error, W | 30-mode max phase error, mWb·turn |
| --- | ---: | ---: | ---: |
| Tick 35.25 | 178,449 | 1.07 | 0.000648 |
| Tick 35.75 | 185,276 | 0.92 | 0.000393 |
| Overlap | 338,281 | 0.03 | 0.000061 |
| Frozen neighbor | 369,018 | 1.72 | 0.005105 |

## Cost changes the decision

One warm step of 0.02 tick and [0.01, −0.02, 0.01, 0] A took 169 ms with
[10 modes](pilot-10.json) and 323 ms with [30 modes](pilot-30.json). Both took
three Newton updates. This single timing includes mesh work and is provisional.

Even 64 pitches × four offsets at 200, 100 and 50 ns need about 4.73 million
steps before extra settling or sensitivities. At 323 ms each, direct evaluation
would take about 1.53 million seconds against the 9,000 s ceiling. Test angular
reach before attempting to accelerate the reduced equations.

## Reproduce

[Pre-solve commit](https://github.com/yusnimawl/srm-forge/commit/0d6dfabb7b2ac531d29863b9748e68a526366c77)
pinned the method. Six controls took 89.19 of 360 s with 715,760 KiB peak RSS.
The [saved-field pilot](pilot-status.json) took 33.52 of 180 s and 623,852 KiB
peak RSS. 87 focused tests, Ruff and the unchanged engine digest passed.

The one-shot commands were `taskset -c 8-15 python -m examples.converter.r9.run`
and `timeout 180 taskset -c 8-15 python -m examples.converter.r9.pilot`.
The first stored private nodal snapshots with hashes in each raw record.
Reproduce the scores from public predictions and FE data without a worker.

```bash
python -m examples.converter.r9.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
