# M01-r35 · Local correction passes eight fresh field checks

**Worst linkage error 0.000414 mWb·turn, worst torque error times
speed 52.84 W or less.** Replace only 625.6–632.483 µs. All eight
new fields pass. The 1.27 A trajectory guard remains unchanged.
The stopped time-step replay still needs to be repeated.

[Checks](checks.csv) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Predictions](../../../../../examples/converter/r35/plan.json)

![Fresh angular and current checks](checks.png)

## What changed

Insert the three [r34 turn-on fields](../m01-r34/README.md). Match the
values and first angular derivatives at both ends. All polynomial
coefficients outside this interval are unchanged. Probe each of the
four new intervals at 35% and 68%, perturbing C and D independently
of the old trajectory by 0.26 and 0.46 A in magnitude.

| Check | Result |
| --- | ---: |
| Lower bound on full incremental eigenvalue | 474.70 µH |
| Worst fixed-current torque derivative error | 5.53e−8 N·m |
| Worst gradient error | 3.51e−12 Wb·turn |
| Worst Jacobian error | 4.95e−14 H |
| Model torque along the four straight chords | 9.138–9.835 N·m |

The report now assigns both probes to the same chord in each
interval and verifies angle membership. This fixes the initial
postprocessing index without changing the field comparisons.
The chords cannot establish a switched shaft verdict. No M02.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/ff0b5c5580e700a4d90ac7540bb2b749c711530f)
pinned `taskset -c 8-15 python -m examples.converter.r35.run`.
[50.61 of 105 s](status.json), 52.96 s including startup,
[608,448 KiB peak RSS](receipt.json). Same [r26](../m01-r26/README.md) solver.

140 focused tests, Ruff and engine digest passed. GitHub CI passed
through r34. Rebuild the checks without a solver.

```bash
python -m examples.converter.r35.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
