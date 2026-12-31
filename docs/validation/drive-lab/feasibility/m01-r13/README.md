# M01-r13 · Twelve new static startup probes passed

**The zero-centered patch cleared every frozen comparison.** A guarded pilot
may now test the first pulse inside the sampled region. The fields cover
specific current vectors at 12 angles. No phase has yet been energized in
this revision. Switched power, peak currents and settled losses remain open.

[Probe table](startup.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Prediction plan](../../../../../examples/converter/r13/plan.json)

## Worst deviations across the four carrier offsets

| Nominal pulse age | Passes | Largest phase A, B, C or D current, A | Maximum phase error, mWb·turn | Maximum torque error × speed, W |
| --- | ---: | ---: | ---: | ---: |
| 5 µs | 4/4 | 2.504 | 0.00788 | 0.169 |
| 24 µs | 4/4 | 12.619 | 0.18828 | 22.300 |
| 45 µs | 4/4 | 24.070 | 0.48443 | 37.714 |

Use carrier offsets 0, ¼, ½ and ¾. Sample once at the carrier center and
use the archived encoder and firing window. The corresponding first requests
are BCD, BC, BC and CD. Estimate static currents from 293 V times pulse age
and the active tangent, ignoring resistance only for point selection.

The largest error is still below the 1 mWb·turn and 250 W limits. Conducting
and full tangents passed positivity and symmetry. These are fresh nonlinear
checks from the calibration FE workflow. They measure approximation error
on the same mesh. The sampled currents are independent of a bridge trajectory.

## Guard boundary

At ½ offset first actuation occurs at tick 19.957, just before the tick-20
boundary. The first sample here is later at 21.929. Never extrapolate into
the gap. Begin with offset zero and stop within 45 µs after first actuation
or at the first coverage or numerical failure. Do not infer settled behavior.

## Reproduction

[Registration](https://github.com/yusnimawl/srm-forge/commit/9d30685bbf015bd493a3012605ac67058cb46dc5)
preceded all references. One worker used [92.83 of 360 s](status.json) and
[711,644 KiB peak RSS](receipt.json). No retries. The spent command was
`taskset -c 8-15 python -m examples.converter.r13.run`.

The checks below use public files only. 92 focused tests, Ruff and the engine
digest passed locally.

```bash
python -m examples.converter.r13.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
