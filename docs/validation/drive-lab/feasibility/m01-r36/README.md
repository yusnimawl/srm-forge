# M01-r36 · The corrected replay reaches 825 µs

**The 100 and 50 ns grids pass gate timing here.** At 50 ns all
44 ADC codes match the [coarse field history](../m01-r31/README.md).
The transient converted average was 10.731 kW from 275 to 825 µs.
This is electromagnetic work during startup. Settled shaft power is open.

[Grid comparison](grid.csv) · [Manifest](manifest.json) · [Receipt](receipt.json) · [Guard](../../../../../examples/converter/r36/plan.json)

![Phase currents and torque from the 50 ns replay](startup.png)

## Same command and limits

Require [all original checks](../m01-r32/README.md), the [local replacement](../m01-r35/README.md)
and unchanged neighboring coefficients. Repeat the [stopped replay](../m01-r33/README.md)
from its three 275 µs checkpoints. Maximum distance 1.035 A or less
against 1.27 A. Peak and RMS drift below refer to the 50 ns result.

| Step | Worst gate delay, ns | Converted W | Peak drift, A | RMS drift, A | Balance, W |
| --- | ---: | ---: | ---: | ---: | ---: |
| [200 ns](result-200.json) | 197.46 | 10,733.44 | 0.0454 | 0.0318 | −0.00363 |
| [100 ns](result-100.json) | 70.29 | 10,735.11 | 0.0409 | 0.0307 | −0.00154 |
| [50 ns](result-50.json) | 47.46 | 10,731.20 | reference | reference | −0.00057 |

The 200 ns grid still fails timing. Eight of 44 readings at 100 ns differ
from 50 ns by one ADC count. Both suppress A’s 49.50 ns notch. Only
100 ns also requests a 75.68 ns notch on D, suppressed by the 200 ns
turn-off delay. The delays remain assumptions.

## Next uncertainty

The old magnetic model failed near 1,144.1 µs. Continue with sampled
feedback and direct nonlinear fields across that region. Measure
whether the previous pitch provides usable coverage. Keep losses,
device gates and settled windows open. M02 remains excluded.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/5a77a47d7e4e223a4a2a891f3bcc31295871b95e)
pinned `timeout 60 taskset -c 8-15 python -m examples.converter.r36.run`.
12.83 of 60 s, 13.70 s including startup. Peak RSS 284,888 KiB.
141 focused tests, Ruff and engine digest passed.

```bash
python -m examples.converter.r36.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
