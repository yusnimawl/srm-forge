# M01-r34 · The rejected current passes a direct field check

**All nine fields passed.** At the rejected 628.1 µs state, phase
linkage error reached 0.00481 mWb·turn and the torque error times
speed was 103.67 W. The [r33](../m01-r33/README.md) stop remains
in force. A static comparison cannot accept the rejected step.

[Checks](checks.csv) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Predictions](../../../../../examples/converter/r34/plan.json)

## Evidence

Use the rejected 100 ns proposal and currents from the completed
200 ns trace. Solve from zero at each point on the full 1,248-division
mesh. The B peak shares a calibration angle with different current.
The 200 ns timing failure still excludes this trace from ratings.

| Sample | Time, µs | FE torque, N·m | Torque error × speed, W |
| --- | ---: | ---: | ---: |
| Before stop | 627.0 | 9.620 | 95.43 |
| Rejected | 628.1 | 9.537 | 103.67 |
| After stop, coarse trace | 630.6 | 9.300 | 166.58 |
| Coarse torque minimum | 562.8 | −0.701 | 11.61 |
| Coarse torque maximum | 752.6 | 10.229 | 16.14 |

All four phase peak checks were within 0.00206 mWb·turn and 43.43 W
equivalent. Next use only the three turn-on fields for calibration
inside 625.6–632.483 µs. Validate new currents and angles independently.
Keep the 1.27 A guard. Settling and device checks remain open. No M02.

## Verification

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/b3b719fbf410356a138c281f37261b14833515a6)
pinned `taskset -c 8-15 python -m examples.converter.r34.run`.
[48.29 of 115 s](status.json), 50.72 s including startup,
[617,300 KiB peak RSS](receipt.json). Same [r26](../m01-r26/README.md) solver.

137 focused tests, Ruff and engine digest passed. The registration
records the private trace hash and all nine vectors for offline review.

```bash
python -m examples.converter.r34.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```
