# M01-r29 · Nine new fields support the partial duty interpolation

**All nine tests passed.** The largest phase linkage error was
0.00676 mWb·turn against 1.00. The largest absolute torque error
times speed was 51.081 W against 250. Both occurred at 229.225 µs,
after A turned on. Settled shaft and device limits remain open.

[Checks](checks.csv) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Frozen predictions](../../../../../examples/converter/r29/plan.json)

## Evidence and limits

Keep the previous coenergy, linkage, incremental matrix and their
angular derivatives at 225 µs. Recenter at the actual endpoint and
attach [nine direct fields](../m01-r28/README.md). The cubic matrix
control points give a 538.86 µH lower bound over this extension.

Each test uses a fresh midpoint angle and perturbed currents.
The first two displacements are about 0.032 A. The next seven are
0.7794 A. Each full mesh solve prescribes currents and starts at zero.
These tests sample local accuracy. They give no global error bound.

| Check | Worst linkage error in mWb·turn | Worst torque error times speed in W |
| --- | ---: | ---: |
| First two gate delays | 0.000031 | 0.056 |
| A on to D freewheel | 0.006760 | 51.081 |
| D freewheel | 0.004058 | 8.345 |
| D re-energized | 0.001616 | 27.537 |

Next integrate to 275 µs under explicit guards at 200, 100 and 50 ns.
Check command quantization, effective edge times, displacement,
device paths and energy closure. No extension past that endpoint
without additional magnetic support. M02 remains excluded.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/d46b0130b06c023e745d1c3e4c0ea9b06cc3fa51)
pinned `taskset -c 8-15 python -m examples.converter.r29.run`.
[49.08 of 125 s](status.json), 51.36 s including startup,
[607,320 KiB peak RSS](receipt.json). Same [r26](../m01-r26/README.md) solver.

128 focused tests, Ruff and engine digest passed. Rebuild the comparison
without the optional solver.

```bash
python -m examples.converter.r29.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
