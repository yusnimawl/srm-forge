# M01-r44 · Two paths leave most later states unsupported

**Stored energy met both magnetic limits at 58 of 152 states.**
Coenergy did so at 44. The new placements cover 21 carrier cycles
from 1,375 to 2,425 µs, with 66.57 A as the largest sampled current.
These are startup samples. Peak device current and settled shaft
power remain unresolved.

[Errors](transfer.csv) · [Fields](placement.csv) · [Controller](commands.csv) · [Manifest](manifest.json) · [Ledger](ledger.json)

![Later currents and errors at the frozen command](placement.png)

## What changed

Restore the [50 ns prefix](../m01-r40/README.md) including PI state,
ADC history and effective gates. Continue with the direct coupled
field solver at gate boundaries and at most 10 µs apart. Neither
[r43 interpolation](../m01-r43/README.md) drives a step.

| Frozen model | Both limits met | Error above limit | Outside current segment projection | Failed internal guard |
| --- | ---: | ---: | ---: | ---: |
| Stored energy | 58 | 34 | 49 | 11 |
| Coenergy | 44 | 58 | 49 | 1 |

At matching rotor angles the median distance to the infinite line
between current centers was 13.66 A, the largest 32.28 A. Project
onto this line only to test eligibility. Score the actual current
against 1 mWb·turn per phase and 250 W torque error times speed.
An omitted comparison gives no support.

## Decision

Keep the original local validity radius. Check whether the earlier
part of this batch helps predict the later part, then price the
remaining coverage. No new commands, settled verdict or M02.

## Reproduce

[Registration](https://github.com/yusnimawl/srm-forge/commit/5423d18984bf12945e419d2b2dfe9d28d14245b2)
pinned `taskset -c 8-15 python -m examples.converter.r44.run` using
the [r26 solver](../m01-r26/README.md). [507.73 of 850 s](status.json),
509.72 s with startup, [546,312 KiB peak RSS](receipt.json).
3,695.61 s charged to the case through this batch.

170 focused tests, Ruff and unchanged engine digest passed. Recheck offline.

```bash
python -m examples.converter.r44.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
